# Hướng dẫn cơ sở dữ liệu

Tài liệu này mô tả cơ sở dữ liệu (CSDL) SQL Server của phần mềm: có những bảng nào, chúng liên kết ra sao, mỗi
thao tác của người dùng đi qua hàm Python và thủ tục (stored procedure) nào, và cách thêm bảng/thủ tục cho nghiệp
vụ mới. Người đọc cần biết Python và SQL cơ bản.

Nội dung được đối chiếu với các tệp trong [`docs/database/`](database/README.md) và mã nguồn trong
[`src/services/`](../src/services/database_service.py). Khi tài liệu và mã khác nhau, hãy tin mã. Cách mở và chạy
từng tệp bằng SSMS nằm ở [README của thư mục database](database/README.md); tài liệu này không lặp lại phần đó.

## Mục lục

1. [Tổng quan](#1-tổng-quan)
2. [Sơ đồ quan hệ thực thể](#2-sơ-đồ-quan-hệ-thực-thể)
3. [Từ điển dữ liệu](#3-từ-điển-dữ-liệu)
4. [Biểu đồ luồng xử lý](#4-biểu-đồ-luồng-xử-lý)
5. [Bản đồ thủ tục](#5-bản-đồ-thủ-tục)
6. [Bảng mã lỗi](#6-bảng-mã-lỗi)
7. [Phân quyền SQL](#7-phân-quyền-sql)
8. [Giao tác, khóa và an toàn dữ liệu](#8-giao-tác-khóa-và-an-toàn-dữ-liệu)
9. [Thêm bảng và thủ tục cho nghiệp vụ mới](#9-thêm-bảng-và-thủ-tục-cho-nghiệp-vụ-mới)
10. [Kiểm tra nhanh và lỗi thường gặp](#10-kiểm-tra-nhanh-và-lỗi-thường-gặp)

---

## 1. Tổng quan

### 1.1. Các nhóm đối tượng

CSDL mặc định tên `DucQuanApp`. CSDL gốc (tệp `00_` đến `25_`) gồm 7 bảng và 16 thủ tục; phần Chatbot tùy chọn
(`40_`, `41_`) thêm 1 bảng, 1 thủ tục và 1 vai trò (role).

```mermaid
flowchart LR
    subgraph APP["Phần mềm Python"]
        UI["Giao diện: đăng nhập, trang quản lý tài khoản"]
        AD["auth_adapter.py: DatabaseAuthAdapter"]
        DB["database_service.py: MyDatabase"]
        UI --> AD
        UI --> DB
        AD --> DB
    end
    subgraph SQL["CSDL DucQuanApp"]
        SP["15 thủ tục usp_User_*"]
        ACC["Tài khoản: Users, UserProfiles, UserExternalLogin"]
        SES["Phiên và OTP: AuthSessions, AuthSessionActivity, UserOTP"]
        NTF["Thông báo: UserNotifications"]
        CB["usp_Chatbot_ResolveSession"]
        SP --> ACC
        CB --> SES
        CB --> ACC
    end
    BOT["Máy chủ Chatbot"]
    DB -->|"_call: EXEC dbo.usp_..."| SP
    DB -->|"SQL có tham số"| SES
    DB -->|"SQL có tham số"| NTF
    DB -->|"SQL có tham số: khóa dòng, đổi quyền"| ACC
    BOT --> CB
```

| Nhóm | Đối tượng | Vai trò |
| --- | --- | --- |
| Tài khoản | `Users`, `UserProfiles` | Thông tin đăng nhập và hồ sơ cá nhân |
| Đăng nhập ngoài | `UserExternalLogin` | Liên kết tài khoản nội bộ với Google/Facebook |
| Phiên | `AuthSessions`, `AuthSessionActivity` | Phiên đăng nhập, chỉ lưu mã băm của token; lần hoạt động gần nhất của từng phiên |
| Mã xác minh | `UserOTP` | Mã OTP đặt lại mật khẩu, chỉ lưu mã băm có khóa |
| Thông báo | `UserNotifications` | Thông báo của chuông theo từng tài khoản, giữ tối đa 30 ngày (bảng tùy chọn) |
| Hạ tầng | `AppSchemaMigrations` | Nhật ký các script bổ sung đã chạy |
| Thủ tục người dùng | 15 thủ tục `usp_User_*` | Đọc và ghi tài khoản, có kiểm tra nghiệp vụ |
| Thủ tục cũ | `usp_UpdateLastLoginAt` | Còn trong CSDL nhưng **không** có trong `PROCEDURES`; phần mềm hiện không gọi |
| Chatbot | `usp_Chatbot_ResolveSession`, role `role_chatbot_auth` | Cho máy chủ Chatbot tra phiên mà không đọc được bảng |

Ba khái niệm cần nắm trước khi đọc tiếp:

- **`UserId`**: chuỗi 16 ký tự HEX, do SQL Server sinh bằng `CRYPT_GEN_RANDOM(8)`. Mọi bảng con trỏ về cột này.
- **`AuthVersion`**: số phiên bản xác thực của tài khoản, bắt đầu từ 1. Mỗi lần đổi điều gì liên quan tới xác thực
  thì số này tăng 1. Phiên và OTP lưu lại phiên bản lúc được tạo; khác với phiên bản hiện tại là hết hiệu lực.
- **Giờ UTC**: mọi cột thời gian do script và mã của mẫu ghi đều dùng `SYSUTCDATETIME()`. Khi xem bằng SSMS, cộng
  7 giờ để ra giờ Việt Nam.

### 1.2. Thứ tự chạy script

```mermaid
flowchart LR
    A["00: tạo CSDL"] --> B["01: Users"]
    B --> C["02 đến 05, 07, 08: bảng con"]
    C --> D["06: tài khoản Admin đầu tiên, tùy chọn"]
    D --> E["10 đến 25: thủ tục"]
    E --> F["30: login và user cho phần mềm"]
    F --> G["31, 32: chỉnh và xem quyền, khi cần"]
    E --> H["40, 41: Chatbot, tùy chọn"]
    E --> I["assets/sql/migrations: nghiệp vụ mới"]
```

`01_` phải chạy trước `02_`–`05_` vì các bảng này có khóa ngoại tới `Users`; `07_` chạy sau `03_` vì có khóa ngoại tới
`AuthSessions`; `08_` chỉ cần `01_`. [`99_run_all.sql`](database/99_run_all.sql)
chạy một lần từ `00_` đến `25_` (cần SQLCMD Mode), **không** gồm `30_`, `31_`, `32_`, `40_`, `41_`.

### 1.3. Tệp SQL tạo ra gì

| Tệp | Tạo ra |
| --- | --- |
| [`00_create_database.sql`](database/00_create_database.sql) | CSDL rỗng `DucQuanApp` |
| [`01_table_users.sql`](database/01_table_users.sql) | Bảng `Users`; dọn chỉ mục thừa `UX_Users_Email` của bản cũ |
| [`02_table_user_profiles.sql`](database/02_table_user_profiles.sql) | Bảng `UserProfiles` |
| [`03_table_auth_sessions.sql`](database/03_table_auth_sessions.sql) | Bảng `AuthSessions` và 3 chỉ mục `IX_AuthSession_*` |
| [`04_table_user_otp.sql`](database/04_table_user_otp.sql) | Bảng `UserOTP` |
| [`05_table_user_external_login.sql`](database/05_table_user_external_login.sql) | Bảng `UserExternalLogin`; dọn chỉ mục thừa của bản cũ |
| [`06_seed_admin_user.sql`](database/06_seed_admin_user.sql) | Một tài khoản đã kích hoạt trong `Users` + `UserProfiles` |
| [`07_table_auth_session_activity.sql`](database/07_table_auth_session_activity.sql) | Bảng `AuthSessionActivity`. CSDL đã cài từ trước chỉ cần chạy riêng tệp này một lần |
| [`08_table_user_notifications.sql`](database/08_table_user_notifications.sql) | Bảng `UserNotifications` và chỉ mục `IX_UserNotifications_CreatedAt`. CSDL đã cài từ trước chỉ cần chạy riêng tệp này một lần |
| [`10_`](database/10_proc_user_get.sql) – [`25_`](database/25_proc_update_last_login_at.sql) | 16 thủ tục, mỗi tệp một thủ tục (xem [mục 5](#5-bản-đồ-thủ-tục)) |
| [`30_create_login_and_user.sql`](database/30_create_login_and_user.sql) | LOGIN, USER, vai trò và quyền `EXECUTE` cho phần mềm |
| [`31_permissions_grant_deny_revoke.sql`](database/31_permissions_grant_deny_revoke.sql) | Không tạo đối tượng; công cụ cấp/chặn/thu hồi quyền |
| [`32_query_permissions.sql`](database/32_query_permissions.sql) | Không tạo gì; chỉ xem quyền |
| [`40_table_app_schema_migrations.sql`](database/40_table_app_schema_migrations.sql) | Bảng `AppSchemaMigrations` |
| [`41_proc_chatbot_resolve_session.sql`](database/41_proc_chatbot_resolve_session.sql) | `usp_Chatbot_ResolveSession`, role `role_chatbot_auth` |
| [`99_run_all.sql`](database/99_run_all.sql) | Gọi lần lượt các tệp `00_`–`25_` |

> **Kiểm tra `06_seed_admin_user.sql` trước khi chạy `99_run_all.sql`.** Tệp chỉ tự bỏ qua khi `@Email`,
> `@PasswordHash` hoặc `@PasswordSalt` còn dạng giữ chỗ `<...>`. Bản hiện có trong dự án đã điền sẵn giá trị cụ
> thể, nên chạy vào CSDL mới sẽ tạo ngay một tài khoản `Admin`. Hãy thay cả ba giá trị bằng của bạn, và không đưa
> hash thật lên git.

### 1.4. Phần mềm kết nối tới CSDL như thế nào

[`db_config.py`](../src/services/db_config.py) gom thông số vào `DatabaseSettings`, rồi
`MyDatabase.from_settings()` dựng chuỗi kết nối ODBC. Giá trị mặc định: máy chủ `localhost`, CSDL `DucQuanApp`, chờ
kết nối 5 giây, chờ truy vấn 15 giây, tối đa 4 kết nối đồng thời, chờ tới lượt 10 giây.

Thứ tự nạp, nguồn sau ghi đè nguồn trước: tệp mặc định đi kèm → cấu hình nhúng trong exe → tệp chung của máy →
tệp của người dùng → biến môi trường/`.env` (`DB_SERVER`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`...). Nếu quản trị viên
khóa cấu hình thì hai nguồn cuối bị bỏ qua. Mật khẩu không có trong mã nguồn.

---

## 2. Sơ đồ quan hệ thực thể

Kiểu dữ liệu viết liền theo cú pháp Mermaid: `nvarchar_320` là `NVARCHAR(320)`, `datetime2_7` là `DATETIME2(7)`.
Ký hiệu: `PK` khóa chính, `FK` khóa ngoại, `UK` duy nhất.

```mermaid
erDiagram
    Users ||--o| UserProfiles : "có hồ sơ"
    Users ||--o{ AuthSessions : "có phiên"
    Users ||--o{ UserOTP : "có mã theo mục đích"
    Users ||--o{ UserExternalLogin : "liên kết ngoài"
    AuthSessions ||--o| AuthSessionActivity : "ghi nhịp hoạt động"
    Users ||--o{ UserNotifications : "có thông báo"

    Users {
        varchar_16 UserId PK "16 ký tự HEX"
        nvarchar_200 UserName
        nvarchar_320 Email UK "UQ_Users_Email"
        nvarchar_500 PasswordHash "NULL nếu chưa đặt mật khẩu"
        nvarchar_500 PasswordSalt "NULL"
        bit IsActivate "mặc định 0"
        datetime2_7 ActivatedAt "NULL"
        nvarchar_50 Privilege "mặc định User"
        nvarchar_50 Status "NULL, thông tin phụ"
        datetime2_7 CreatedAt
        datetime2_7 UpdatedAt
        datetime2_7 LastLoginAt "NULL"
        int AuthVersion "mặc định 1"
    }
    UserProfiles {
        varchar_16 UserId PK, FK
        nvarchar_200 FullName "NULL"
        nvarchar_30 PhoneNumber "NULL"
        date DateOfBirth "NULL"
        nvarchar_500 Address "NULL"
        nvarchar_2048 AvatarUrl "NULL"
        datetime2_7 CreatedAt
        datetime2_7 UpdatedAt
    }
    AuthSessions {
        bigint SessionId PK "tự tăng"
        varchar_16 UserId FK
        nvarchar_256 UserEmail
        int AuthVersion "từ 1 trở lên"
        binary_32 TokenHash UK "SHA-256 của token"
        nvarchar_256 DeviceInfo "NULL"
        datetime2_7 CreatedAt
        datetime2_7 ExpiresAt "sau CreatedAt"
        datetime2_7 RevokedAt "NULL khi chưa thu hồi"
    }
    AuthSessionActivity {
        bigint SessionId PK, FK
        datetime2_7 LastSeenAt "lần gần nhất phần mềm báo đang chạy"
    }
    UserOTP {
        varchar_16 UserId PK, FK
        nvarchar_100 Purpose PK
        varchar_32 ChallengeId
        binary_32 CodeHash "HMAC-SHA256"
        int AuthVersion "từ 1 trở lên"
        int Attempts "từ 0 đến 5"
        datetime2_7 CreatedAt
        datetime2_7 ExpiresAt "sau CreatedAt"
        datetime2_7 ConsumedAt "NULL khi chưa dùng"
    }
    UserExternalLogin {
        varchar_16 UserId FK
        nvarchar_320 UserEmail
        nvarchar_50 Provider PK
        nvarchar_255 ProviderUserId PK "so khớp nhị phân"
        nvarchar_320 ProviderEmail "NULL"
        datetime2_7 CreatedAt
        datetime2_7 UpdatedAt
    }
    UserNotifications {
        bigint NotificationId PK "tự tăng"
        varchar_16 UserId FK "người nhận"
        nvarchar_32 Source "local, server..."
        nvarchar_128 SourceId "mã trong nguồn"
        nvarchar_200 Title
        nvarchar_2000 Body "mặc định rỗng"
        nvarchar_16 Severity "mặc định info"
        nvarchar_64 Kind "mặc định rỗng"
        datetime2_7 CreatedAt "quá 30 ngày thì bị xóa"
        datetime2_7 ReadAt "NULL khi chưa đọc"
    }
    AppSchemaMigrations {
        nvarchar_200 MigrationId PK
        datetime2_7 AppliedAt
        nvarchar_128 AppliedBy
    }
```

Cách đọc:

- `Users` là bảng gốc. Năm bảng con đều có khóa ngoại `UserId` → `Users.UserId` với `ON DELETE CASCADE`: xóa một
  dòng `Users` là xóa luôn hồ sơ, phiên, OTP, liên kết ngoài và thông báo của người đó.
- `UserProfiles` dùng chính `UserId` làm khóa chính nên mỗi người có tối đa một hồ sơ.
- `AuthSessionActivity` là bảng con của `AuthSessions` (không phải của `Users`): khóa chính `SessionId` cũng là khóa
  ngoại, nên mỗi phiên có tối đa một dòng, và xóa phiên là xóa luôn dòng đó.
- `UserOTP` có khóa chính ghép (`UserId`, `Purpose`): mỗi mục đích chỉ có một mã.
- `UserExternalLogin` có khóa chính (`Provider`, `ProviderUserId`): một tài khoản Google chỉ thuộc một `UserId`.
  Bảng không cấm một `UserId` có hai tài khoản cùng nhà cung cấp; quy tắc đó do `usp_User_LinkExternal` giữ.
- `UserNotifications` có ràng buộc duy nhất (`UserId`, `Source`, `SourceId`): một sự việc chỉ thành một dòng cho mỗi
  người nhận. Sơ đồ không ghi `UK` ở từng cột vì ràng buộc này ghép ba cột.
- `AppSchemaMigrations` đứng riêng, không liên kết với bảng nào.

---

## 3. Từ điển dữ liệu

Cột "NULL?" ghi *Có* nghĩa là được phép để trống. Dấu `—` nghĩa là không có.

### 3.1. `dbo.Users` — tài khoản

Nguồn: [`01_table_users.sql`](database/01_table_users.sql).

| Cột | Kiểu | NULL? | Mặc định | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- | --- | --- |
| `UserId` | `VARCHAR(16)` | Không | — | `PK_Users` | Mã tài khoản, 16 ký tự HEX |
| `UserName` | `NVARCHAR(200)` | Không | — | — | Tên hiển thị |
| `Email` | `NVARCHAR(320)` | Không | — | `UQ_Users_Email` | Email đăng nhập; thủ tục lưu dạng chữ thường, bỏ khoảng trắng |
| `PasswordHash` | `NVARCHAR(500)` | Có | — | — | Mã băm scrypt dạng HEX; `NULL` khi chỉ đăng nhập Google/Facebook |
| `PasswordSalt` | `NVARCHAR(500)` | Có | — | — | Salt ngẫu nhiên 16 byte dạng HEX |
| `IsActivate` | `BIT` | Không | `0` (`DF_Users_IsActive`) | — | `1` là được đăng nhập, `0` là chờ duyệt hoặc bị khóa |
| `ActivatedAt` | `DATETIME2(7)` | Có | — | — | Lần kích hoạt **đầu tiên**; khóa rồi mở lại không đổi |
| `Privilege` | `NVARCHAR(50)` | Không | `N'User'` (`DF_Users_Privilege`) | — | Quyền trong phần mềm: `Admin`, `User`, `Guest` |
| `Status` | `NVARCHAR(50)` | Có | — | — | Ghi chú phụ, ví dụ "Khách VIP"; **không** liên quan tới khóa/mở |
| `CreatedAt` | `DATETIME2(7)` | Không | `SYSUTCDATETIME()` (`DF_Users_CreatedAt`) | — | Thời điểm tạo |
| `UpdatedAt` | `DATETIME2(7)` | Không | `SYSUTCDATETIME()` (`DF_Users_UpdatedAt`) | — | Lần sửa gần nhất |
| `LastLoginAt` | `DATETIME2(7)` | Có | — | — | Lần đăng nhập gần nhất |
| `AuthVersion` | `INT` | Không | `1` (`DF_Users_AuthVersion`) | — | Phiên bản xác thực |

- **Khóa ngoại**: không có. **CHECK**: không có. SQL không kiểm tra `Privilege`; danh sách hợp lệ là
  `LIST_PERMISSION` trong [`constants.py`](../src/utils/constants.py) và được `change_role_user()` kiểm tra.
- **Chỉ mục**: chỉ có hai chỉ mục tự sinh của `PK_Users` và `UQ_Users_Email`. Bảng tạo từ bản cũ quên ràng buộc
  email sẽ được `01_` thêm ràng buộc tên `UQ_Email`.
- Các thủ tục tìm email bằng biểu thức `LOWER(LTRIM(RTRIM(Email)))`, nên SQL Server phải duyệt chỉ mục/bảng thay
  vì nhảy thẳng tới dòng cần tìm. Với vài nghìn tài khoản điều này không đáng kể; khi có `UserId` thì nên truyền
  `UserId`.

Thao tác làm tăng `AuthVersion`, và vì vậy làm các phiên cũ cùng OTP đang chờ hết hiệu lực:

| Thao tác | Nơi thực hiện |
| --- | --- |
| Kích hoạt (chỉ khi đang `0`) | `usp_User_Activate` |
| Vô hiệu hóa (chỉ khi đang `1`) | `usp_User_Deactivate` |
| Đổi email | `usp_User_ChangeEmail` |
| Đặt/đổi mật khẩu | `usp_User_SetPassword` |
| Thêm liên kết ngoài mới | `usp_User_LinkExternal` (kết quả `LINKED`) |
| Gỡ liên kết ngoài | `usp_User_UnlinkExternal` (kết quả `UNLINKED`) |
| Đổi quyền | `MyDatabase.change_role_user()` |
| Thu hồi mọi phiên | `MyDatabase.revoke_all_sessions_by_email()` |

### 3.2. `dbo.UserProfiles` — hồ sơ

Nguồn: [`02_table_user_profiles.sql`](database/02_table_user_profiles.sql).

| Cột | Kiểu | NULL? | Mặc định | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- | --- | --- |
| `UserId` | `VARCHAR(16)` | Không | — | `PK_UserProfiles`, `FK_UserProfiles_Users` | Chủ hồ sơ |
| `FullName` | `NVARCHAR(200)` | Có | — | — | Họ tên |
| `PhoneNumber` | `NVARCHAR(30)` | Có | — | — | Số điện thoại |
| `DateOfBirth` | `DATE` | Có | — | — | Ngày sinh; thủ tục chặn ngày tương lai |
| `Address` | `NVARCHAR(500)` | Có | — | — | Địa chỉ |
| `AvatarUrl` | `NVARCHAR(2048)` | Có | — | — | Đường dẫn ảnh đại diện |
| `CreatedAt` | `DATETIME2(7)` | Không | `SYSUTCDATETIME()` (`DF_UserProfiles_CreatedAt`) | — | Thời điểm tạo |
| `UpdatedAt` | `DATETIME2(7)` | Không | `SYSUTCDATETIME()` (`DF_UserProfiles_UpdatedAt`) | — | Lần sửa gần nhất |

- **Khi xóa**: `FK_UserProfiles_Users` → `Users(UserId)`, `ON DELETE CASCADE`.
- **UNIQUE, CHECK, chỉ mục phụ**: không có.

### 3.3. `dbo.AuthSessions` — phiên đăng nhập

Nguồn: [`03_table_auth_sessions.sql`](database/03_table_auth_sessions.sql).

| Cột | Kiểu | NULL? | Mặc định | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- | --- | --- |
| `SessionId` | `BIGINT IDENTITY(1,1)` | Không | tự tăng | `PK_AuthSessions` | Mã phiên |
| `UserId` | `VARCHAR(16)` | Không | — | `FK_AuthSessions_Users` | Chủ phiên |
| `UserEmail` | `NVARCHAR(256)` | Không | — | — | Email lúc tạo phiên (ngắn hơn `Users.Email`) |
| `AuthVersion` | `INT` | Không | — | `CK_AuthSessions_AuthVersion`: `>= 1` | Phiên bản xác thực lúc tạo |
| `TokenHash` | `BINARY(32)` | Không | — | `UQ_AuthSessions_TokenHash` | SHA-256 của token; token gốc không lưu trong CSDL |
| `DeviceInfo` | `NVARCHAR(256)` | Có | — | — | Mô tả thiết bị, năm phần cách nhau bằng ` \| `: tên máy, người dùng Windows, hệ điều hành, ứng dụng (cách đăng nhập, kiểu phiên), địa chỉ IP. Phiên do bản phần mềm cũ tạo chỉ có một phần, ví dụ `Quan Desktop (local, Remember)` |
| `CreatedAt` | `DATETIME2(7)` | Không | `SYSUTCDATETIME()` (`DF_AuthSessions_CreatedAt`) | — | Thời điểm tạo |
| `ExpiresAt` | `DATETIME2(7)` | Không | — | `CK_AuthSessions_Expires`: `> CreatedAt` | Hạn dùng |
| `RevokedAt` | `DATETIME2(7)` | Có | — | — | Thời điểm thu hồi; `NULL` là chưa thu hồi |

- **Khi xóa**: `FK_AuthSessions_Users` → `Users(UserId)`, `ON DELETE CASCADE`.

| Chỉ mục | Cột | Điều kiện | Mục đích |
| --- | --- | --- | --- |
| `IX_AuthSession_UserActive` | `UserEmail`, `SessionId DESC`; kèm `ExpiresAt`, `CreatedAt`, `DeviceInfo` | `RevokedAt IS NULL` | Tìm phiên còn mở theo email |
| `IX_AuthSession_Expiry` | `ExpiresAt` | — | Dọn phiên hết hạn |
| `IX_AuthSession_Revoked` | `RevokedAt` | `RevokedAt IS NOT NULL` | Dọn phiên đã thu hồi |

Các truy vấn hiện tại trong `database_service.py` lọc phiên theo `UserId` hoặc `TokenHash`, không theo `UserEmail`.

Ví dụ một giá trị `DeviceInfo`: `PHONG-KETOAN-03 | CONGTY\an.nguyen | Windows 11 | DucQuan (local, Remember) | 192.168.1.57`.
Bốn phần đầu do phần mềm gửi lên ([`device_info.py`](../src/utils/device_info.py)); địa chỉ IP do chính SQL Server
nối thêm bằng `CONNECTIONPROPERTY('client_net_address')`, nên là địa chỉ máy chủ thật sự nhìn thấy.

#### Bảng đi kèm: `dbo.AuthSessionActivity` — nhịp hoạt động của phiên

Nguồn: [`07_table_auth_session_activity.sql`](database/07_table_auth_session_activity.sql).

| Cột | Kiểu | NULL? | Mặc định | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- | --- | --- |
| `SessionId` | `BIGINT` | Không | — | `PK_AuthSessionActivity`, `FK_AuthSessionActivity_AuthSessions` | Phiên được ghi nhịp |
| `LastSeenAt` | `DATETIME2(7)` | Không | `SYSUTCDATETIME()` (`DF_AuthSessionActivity_LastSeenAt`) | — | Lần gần nhất phần mềm của phiên này báo "tôi đang chạy" (giờ UTC của máy chủ) |

- **Khi xóa**: `FK_AuthSessionActivity_AuthSessions` → `AuthSessions(SessionId)`, `ON DELETE CASCADE`.
- **Vì sao là bảng riêng**: quy tắc của dự án là không sửa bảng gốc. CSDL đã cài từ trước chỉ cần chạy thêm một tệp
  tạo bảng, không phải `ALTER` bảng `AuthSessions` đang có dữ liệu.
- **Bảng này là tùy chọn**: chưa chạy `07_` thì đăng nhập, đăng xuất từ xa và danh sách phiên vẫn hoạt động. Trang chủ
  chỉ không phân biệt được phiên đang mở phần mềm với phiên đã tắt phần mềm nhưng còn ghi nhớ đăng nhập.

### 3.4. `dbo.UserOTP` — mã xác minh

Nguồn: [`04_table_user_otp.sql`](database/04_table_user_otp.sql).

| Cột | Kiểu | NULL? | Mặc định | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- | --- | --- |
| `UserId` | `VARCHAR(16)` | Không | — | `PK_UserOTP`, `FK_UserOTP_Users` | Chủ mã |
| `Purpose` | `NVARCHAR(100)` | Không | — | `PK_UserOTP` | Mục đích; mặc định phía Python là `reset_password` |
| `ChallengeId` | `VARCHAR(32)` | Không | — | — | Mã ngẫu nhiên của lần phát hành |
| `CodeHash` | `BINARY(32)` | Không | — | — | HMAC-SHA256 của `UserId`, `Purpose`, `ChallengeId`, mã OTP |
| `AuthVersion` | `INT` | Không | — | `CK_UserOTP_AuthVersion`: `>= 1` | Phiên bản xác thực lúc phát hành |
| `Attempts` | `INT` | Không | `0` (`DF_UserOTP_Attempts`) | `CK_UserOTP_Attempts`: 0 đến 5 | Số lần đã nhập, tính cả lần đúng |
| `CreatedAt` | `DATETIME2(7)` | Không | `SYSUTCDATETIME()` (`DF_UserOTP_CreatedAt`) | — | Thời điểm phát hành |
| `ExpiresAt` | `DATETIME2(7)` | Không | — | `CK_UserOTP_Expires`: `> CreatedAt` | Hạn dùng |
| `ConsumedAt` | `DATETIME2(7)` | Có | — | — | Thời điểm dùng thành công |

- **Khi xóa**: `FK_UserOTP_Users` → `Users(UserId)`, `ON DELETE CASCADE`.
- **UNIQUE, chỉ mục phụ**: không có; khóa chính đã đủ cho mọi truy vấn.
- Chú thích đầu tệp SQL ghi "SHA-256 của mã"; mã Python thực tế dùng HMAC-SHA256 với khóa `OTP_HMAC_KEY`.

### 3.5. `dbo.UserExternalLogin` — liên kết Google/Facebook

Nguồn: [`05_table_user_external_login.sql`](database/05_table_user_external_login.sql).

| Cột | Kiểu | NULL? | Mặc định | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- | --- | --- |
| `UserId` | `VARCHAR(16)` | Không | — | `FK_UserExternalLogin_Users` | Tài khoản nội bộ sở hữu |
| `UserEmail` | `NVARCHAR(320)` | Không | — | — | Email nội bộ; được cập nhật khi đổi email |
| `Provider` | `NVARCHAR(50)` | Không | — | `PK_UserExternalLogin` | `google` hoặc `facebook` (thủ tục kiểm tra) |
| `ProviderUserId` | `NVARCHAR(255)` collation `Latin1_General_100_BIN2` | Không | — | `PK_UserExternalLogin` | Định danh do nhà cung cấp cấp; phân biệt hoa/thường |
| `ProviderEmail` | `NVARCHAR(320)` | Có | — | — | Email phía nhà cung cấp |
| `CreatedAt` | `DATETIME2(7)` | Không | — | — | Thời điểm liên kết; thủ tục phải tự ghi |
| `UpdatedAt` | `DATETIME2(7)` | Không | — | — | Lần cập nhật gần nhất; thủ tục phải tự ghi |

- **Khi xóa**: `FK_UserExternalLogin_Users` → `Users(UserId)`, `ON DELETE CASCADE`.
- **UNIQUE, CHECK, chỉ mục phụ**: không có. Khóa chính đã là chỉ mục duy nhất trên (`Provider`, `ProviderUserId`).

### 3.6. `dbo.AppSchemaMigrations` — nhật ký script bổ sung

Nguồn: [`40_table_app_schema_migrations.sql`](database/40_table_app_schema_migrations.sql).

| Cột | Kiểu | NULL? | Mặc định | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- | --- | --- |
| `MigrationId` | `NVARCHAR(200)` | Không | — | `PK_AppSchemaMigrations` | Tên script, ví dụ `010_chatbot_resolve_session` |
| `AppliedAt` | `DATETIME2(7)` | Không | `SYSUTCDATETIME()` (`DF_AppSchemaMigrations_AppliedAt`) | — | Thời điểm chạy |
| `AppliedBy` | `NVARCHAR(128)` | Không | `SUSER_SNAME()` (`DF_AppSchemaMigrations_AppliedBy`) | — | Login đã chạy |

Không có khóa ngoại, UNIQUE, CHECK hay chỉ mục phụ. Các tệp gốc `00_`–`25_` không ghi vào bảng này.

### 3.7. `dbo.UserNotifications` — thông báo của chuông

Nguồn: [`08_table_user_notifications.sql`](database/08_table_user_notifications.sql).

| Cột | Kiểu | NULL? | Mặc định | Ràng buộc | Ý nghĩa |
| --- | --- | --- | --- | --- | --- |
| `NotificationId` | `BIGINT IDENTITY(1,1)` | Không | Tự tăng | `PK_UserNotifications` | Mã dòng; tăng dần nên phần mềm biết dòng nào là mới |
| `UserId` | `VARCHAR(16)` | Không | — | `FK_UserNotifications_Users`, `UQ_UserNotifications_Source` | Người nhận |
| `Source` | `NVARCHAR(32)` | Không | — | `UQ_UserNotifications_Source` | Nguồn: `local` (phần mềm tạo), `server` (Notification Server), hoặc tên nguồn tự viết |
| `SourceId` | `NVARCHAR(128)` | Không | — | `UQ_UserNotifications_Source` | Mã của thông báo trong nguồn đó |
| `Title` | `NVARCHAR(200)` | Không | — | — | Tiêu đề |
| `Body` | `NVARCHAR(2000)` | Không | `N''` (`DF_UserNotifications_Body`) | — | Nội dung |
| `Severity` | `NVARCHAR(16)` | Không | `N'info'` (`DF_UserNotifications_Severity`) | `CK_UserNotifications_Severity` | `info`, `success`, `warning`, `error` hoặc `critical` |
| `Kind` | `NVARCHAR(64)` | Không | `N''` (`DF_UserNotifications_Kind`) | — | Nhãn phân loại: `update`, `account`, `security`, `scheduler`... |
| `CreatedAt` | `DATETIME2(7)` | Không | `SYSUTCDATETIME()` (`DF_UserNotifications_CreatedAt`) | — | Thời điểm tạo (giờ UTC) |
| `ReadAt` | `DATETIME2(7)` | Có | — | — | Thời điểm đánh dấu đã đọc; `NULL` = chưa đọc |

- **Khi xóa**: `FK_UserNotifications_Users` → `Users(UserId)`, `ON DELETE CASCADE`.
- **UNIQUE**: `UQ_UserNotifications_Source` trên (`UserId`, `Source`, `SourceId`). Ghi lại cùng bộ ba này là cập nhật dòng
  cũ, không thêm dòng mới. Chỉ mục của ràng buộc cũng phục vụ việc đọc theo từng tài khoản.
- **Chỉ mục phụ**: `IX_UserNotifications_CreatedAt` trên `CreatedAt`, phục vụ việc xóa dòng quá hạn.
- **Hạn giữ**: 30 ngày (`NOTIFICATION_KEEP_DAYS` trong `src/utils/constants.py`). Phần mềm tự xóa dòng cũ hơn lúc đăng
  nhập và mỗi ngày một lần; CSDL không có job hay trigger nào cho việc này.
- **Bảng này là tùy chọn**: chưa chạy `08_` thì chuông vẫn chạy với thông báo trong bộ nhớ (thoát phần mềm là mất) và
  không gửi được thông báo cho tài khoản khác.
- **Mỗi người nhận một dòng**: thông báo gửi cho 5 quản trị viên là 5 dòng, mỗi dòng có `ReadAt` riêng.

Luồng ghi, đọc và các quy tắc: [HUONG_DAN_THONG_BAO.md, mục 4](HUONG_DAN_THONG_BAO.md#4-thông-báo-được-lưu-ở-đâu-và-trong-bao-lâu).

---

## 4. Biểu đồ luồng xử lý

Quy ước trong các biểu đồ: **PY** là bước do Python làm (ghi tên hàm), **SP** là bước do thủ tục SQL làm, **SQL** là
câu lệnh SQL có tham số viết thẳng trong `database_service.py`. Các hàm có gạch dưới đầu như `_remember()` nằm trong
[`auth_adapter.py`](../src/services/auth_adapter.py) nếu không ghi khác.

### 4.1. Đăng ký tài khoản và kích hoạt

```mermaid
sequenceDiagram
    actor U as Người dùng
    participant G as Giao diện
    participant D as MyDatabase
    participant S as SQL Server
    actor A as Quản trị viên

    U->>G: Nhập email, tên, mật khẩu
    G->>D: PY get_username(email)
    D->>S: SP usp_User_Get
    S-->>D: Lỗi 51100 nếu email chưa có tài khoản
    G->>D: PY create_new_user()
    D->>D: PY kiểm tra dữ liệu, Hash.scrypt tạo salt và hash
    D->>S: SP usp_User_RegisterLocal
    Note over S: Lấy khóa UserManagement.Write<br/>Kiểm tra email, tên, ngày sinh<br/>Sinh UserId<br/>Ghi Users và UserProfiles
    S-->>D: Hồ sơ mới, IsActivate = 0
    D-->>G: success = True
    Note over U,G: Tài khoản chưa đăng nhập được
    A->>G: Chọn tài khoản, bấm kích hoạt
    G->>D: PY activate_user(activate=True)
    D->>S: SP usp_User_Activate
    Note over S: IsActivate = 1<br/>ActivatedAt giữ lần đầu<br/>AuthVersion + 1
    S-->>D: Hồ sơ sau kích hoạt
```

- `create_new_user()` từ chối mọi quyền khác `User`; thủ tục cũng luôn ghi `N'User'`.
- Mật khẩu gốc không rời khỏi Python. SQL chỉ nhận hash và salt.
- Quản trị viên tạo tài khoản ở trang quản lý thì phần mềm gọi lần lượt `create_new_user()`, `activate_user()` và
  `change_role_user()`. Đây là ba giao tác riêng: bước sau lỗi thì tài khoản vẫn đã được tạo.

### 4.2. Đăng nhập bằng mật khẩu

```mermaid
sequenceDiagram
    participant G as Màn hình đăng nhập
    participant A as DatabaseAuthAdapter
    participant D as MyDatabase
    participant S as SQL Server

    G->>A: PY password_login(email, password, remember)
    A->>D: PY get_password_salt_password_privilege_user()
    D->>S: SP usp_User_GetLocalCredentials
    S-->>D: Hash, salt, IsActivate, AuthVersion hoặc 0 dòng
    alt Có tài khoản
        D->>S: SP usp_User_Get
        S-->>D: Quyền và ActivatedAt
    end
    D-->>A: Dữ liệu xác thực
    A->>A: PY Hash.verify so sánh thời gian hằng định
    alt Không có tài khoản, sai mật khẩu hoặc IsActivate = 0
        A-->>G: InvalidCredentials, một thông báo chung
    else Hợp lệ
        A->>D: PY record_local_login(UserId, AuthVersion)
        D->>S: SP usp_User_RecordLocalLogin
        Note over S: Kiểm tra IsActivate và AuthVersion<br/>Ghi LastLoginAt
        A->>D: PY _remember gọi create_session_by_email()
        D->>S: SQL khóa tài khoản, thêm dòng AuthSessions
        S-->>D: SessionId, ExpiresAt
        A-->>G: AuthSession kèm token
    end
```

- **Không có cơ chế đếm số lần nhập sai mật khẩu hay khóa tạm.** Không bảng nào lưu số lần sai. Giới hạn 5 lần chỉ
  áp dụng cho OTP.
- `password_login()` không xét kết quả của `record_local_login()`: ghi `LastLoginAt` lỗi thì vẫn đăng nhập tiếp. Nếu
  tạo phiên thất bại, người dùng vẫn vào được phần mềm kèm cảnh báo và không có token.
- `MyDatabase.login_local()` là cách kiểm tra gọn trong một hàm (đọc thông tin, so mật khẩu, ghi nhận đăng nhập);
  màn hình đăng nhập hiện không dùng hàm này.

### 4.3. Đăng nhập bằng Google/Facebook

```mermaid
flowchart TD
    A["PY oauth_login: kiểm tra định danh, email, email_verified của Google"] --> B["PY resolve_or_register_external_user"]
    B --> C["SP usp_User_LoginExternal: lấy khóa UserManagement.Write"]
    C --> D{"Provider và ProviderUserId đã liên kết?"}
    D -->|"Có"| E{"Users.IsActivate = 1?"}
    E -->|"Không"| F["result_code = ACCOUNT_INACTIVE"]
    E -->|"Có"| H["Cập nhật ProviderEmail và LastLoginAt"]
    H --> I["result_code = LOGIN_ALLOWED"]
    D -->|"Chưa"| J{"ProviderEmail trùng Users.Email?"}
    J -->|"Có"| K["result_code = LINK_REQUIRED, không tự liên kết"]
    J -->|"Không"| L["Tạo Users, UserProfiles, UserExternalLogin với IsActivate = 0"]
    L --> M["result_code = CREATED_PENDING"]
    F --> N["PY ném AccountInactive"]
    K --> O["PY ném AccountLinkRequired"]
    M --> P["PY ném AccountPendingApproval"]
    I --> Q["PY đối chiếu provider, định danh, IsActivate"]
    Q --> R["PY _remember: tạo phiên"]
```

- `result_code` là **cột** trong kết quả, không phải lỗi `THROW`. Lời gọi vẫn có `success = True`; mã gọi phải tự
  đọc cột này.
- Trùng email không tự liên kết, để người có email giống không chiếm được tài khoản nội bộ.
- Tham số `@AccountEmail` của thủ tục đã ngừng dùng, chỉ còn khai báo cho exe bản cũ. Python không truyền.
- Với `LOGIN_ALLOWED`, thủ tục ghép hồ sơ với **mọi** liên kết của tài khoản, nên trả nhiều dòng nếu tài khoản liên
  kết cả Google lẫn Facebook. `oauth_login()` chỉ chấp nhận đúng một dòng. Xem [mục 10.2](#102-lỗi-thường-gặp).

### 4.4. Liên kết và gỡ liên kết tài khoản ngoài

```mermaid
flowchart TD
    subgraph LK["Liên kết: PY link_external_account, SP usp_User_LinkExternal"]
        A1{"Tài khoản tồn tại?"} -->|"Không"| R1["USER_NOT_FOUND"]
        A1 -->|"Có"| A2{"IsActivate = 1?"}
        A2 -->|"Không"| R2["USER_INACTIVE"]
        A2 -->|"Có"| A3{"Định danh ngoài thuộc ai?"}
        A3 -->|"Người khác"| R3["EXTERNAL_ACCOUNT_IN_USE"]
        A3 -->|"Chính mình"| R4["ALREADY_LINKED"]
        A3 -->|"Chưa ai"| A4{"Đã có liên kết khác cùng provider?"}
        A4 -->|"Có"| R5["PROVIDER_ALREADY_LINKED"]
        A4 -->|"Không"| R6["LINKED, AuthVersion + 1"]
    end
```

```mermaid
flowchart TD
    subgraph UL["Gỡ: PY unlink_external_account, SP usp_User_UnlinkExternal"]
        B1{"Tài khoản tồn tại?"} -->|"Không"| S1["USER_NOT_FOUND"]
        B1 -->|"Có"| B2{"IsActivate = 1?"}
        B2 -->|"Không"| S2["USER_INACTIVE"]
        B2 -->|"Có"| B3{"Liên kết thuộc tài khoản này?"}
        B3 -->|"Không"| S3["NOT_LINKED"]
        B3 -->|"Có"| B4{"Còn mật khẩu hoặc liên kết khác?"}
        B4 -->|"Không"| S4["LAST_LOGIN_METHOD"]
        B4 -->|"Có"| S5["UNLINKED, xóa dòng, AuthVersion + 1"]
    end
```

- Các mã trên cũng là cột `result_code`, không phải lỗi `THROW`.
- Trang quản lý tài khoản hiện chỉ có nút liên kết Google, qua `link_google_account()` (tìm `UserId` theo email rồi
  gọi `link_external_account()`). Hàm gỡ liên kết đã có nhưng chưa màn hình nào gọi.

### 4.5. Phiên đăng nhập

Phần này **không có thủ tục riêng**: `MyDatabase` chạy SQL có tham số trực tiếp trên `AuthSessions`,
`AuthSessionActivity` và `Users`.

```mermaid
sequenceDiagram
    participant A as DatabaseAuthAdapter
    participant D as MyDatabase
    participant S as SQL Server

    rect rgba(120, 160, 220, 0.15)
        Note over A,S: Tạo phiên sau khi đăng nhập đúng
        A->>D: PY create_session_by_email(days, expected_auth_version)
        D->>D: PY secrets.token_urlsafe(32), băm SHA-256
        D->>S: SQL _lock_user lấy khóa, đọc IsActivate và AuthVersion
        alt Bị khóa hoặc AuthVersion đã đổi
            D-->>A: AUTH_CHANGED, token = None
        else Còn khớp
            D->>S: SQL INSERT AuthSessions
            D-->>A: token gốc, session_id, expires_at
        end
        A->>D: PY _restore đọc lại phiên vừa tạo
    end
    rect rgba(120, 200, 140, 0.15)
        Note over A,S: Kiểm tra phiên khi mở lại phần mềm
        A->>D: PY restore gọi get_user_by_session(token)
        D->>S: SQL SELECT AuthSessions nối Users theo TokenHash
        S-->>D: 1 dòng hoặc rỗng
        D-->>A: user hoặc INVALID_SESSION
    end
    rect rgba(220, 150, 120, 0.15)
        Note over A,S: Đăng xuất
        A->>D: PY revoke gọi revoke_session(token)
        D->>S: SQL UPDATE RevokedAt theo TokenHash
    end
```

Trong lúc phần mềm đang mở, một luồng nền ([`session_watcher.py`](../src/services/session_watcher.py)) hỏi lại CSDL theo
chu kỳ. Nhờ đó phiên bị thu hồi từ máy khác có tác dụng sau vài giây, không phải chờ tới lần mở phần mềm kế tiếp:

```mermaid
sequenceDiagram
    participant W as SessionWatcher (luồng nền)
    participant D as MyDatabase
    participant S as SQL Server
    participant U as App (luồng giao diện)

    loop mỗi 5 giây (SESSION_CHECK_SECONDS)
        W->>D: PY check_session(token)
        D->>S: SQL SELECT trạng thái theo TokenHash
        alt Không hỏi được (mất mạng)
            D-->>W: success = False
            Note over W: KHÔNG đăng xuất, thử lại sau 30, 60, 120... tối đa 300 giây
        else ACTIVE
            D-->>W: state = ACTIVE
            opt đã quá 30 giây từ lần ghi nhịp trước
                W->>D: PY touch_session(token)
                D->>S: SQL MERGE AuthSessionActivity
            end
        else REVOKED, LOCKED, CHANGED, EXPIRED, MISSING
            D-->>W: state
            W->>U: về màn hình đăng nhập, báo lý do
        end
    end
```

Một phiên hợp lệ khi đủ năm điều kiện: đúng `TokenHash`, `RevokedAt IS NULL`, `ExpiresAt` ở tương lai,
`Users.IsActivate = 1` và `AuthSessions.AuthVersion = Users.AuthVersion`. `usp_Chatbot_ResolveSession` kiểm tra đúng
năm điều kiện này.

| Loại phiên | Hạn | Token lưu ở đâu |
| --- | --- | --- |
| Có chọn ghi nhớ | 30 ngày (`REMEMBER_DAYS`) | Tệp trên máy, đã mã hóa |
| Không chọn ghi nhớ | 1 ngày (`SESSION_DAYS`) | Chỉ trong bộ nhớ; thoát phần mềm thì thu hồi |

```mermaid
stateDiagram-v2
    state "Còn hiệu lực" as HL
    state "Đã thu hồi" as TH
    state "Hết hạn" as HH
    state "Lệch AuthVersion hoặc tài khoản bị khóa" as LV
    [*] --> HL: create_session_by_email
    HL --> TH: revoke_session hoặc revoke_session_by_id
    HL --> TH: revoke_all_sessions_by_email
    HL --> HH: qua ExpiresAt
    HL --> LV: đổi mật khẩu, email, quyền, khóa tài khoản
    LV --> HH: qua ExpiresAt
    TH --> [*]: cleanup_expired_sessions sau 30 ngày
    HH --> [*]: cleanup_expired_sessions sau 30 ngày
```

| Muốn | Hàm | Thay đổi trong CSDL |
| --- | --- | --- |
| Thu hồi phiên đang dùng | `revoke_session(token)` | `RevokedAt` của đúng phiên đó |
| Thu hồi một phiên theo mã | `revoke_session_by_id(session_id, email)` | `RevokedAt`, chỉ khi phiên thuộc đúng người; không tăng `AuthVersion` |
| Thu hồi mọi phiên | `revoke_all_sessions_by_email(email)` | Tăng `AuthVersion`, đặt `RevokedAt` cho mọi phiên còn mở |
| Xem phiên còn hiệu lực của một người | `list_sessions_by_email(email)` | Chỉ đọc |
| Xem phiên của mọi người, kèm lịch sử | `list_login_sessions(user_id, include_ended, limit, current_token)` | Chỉ đọc; lấy thêm `LastSeenAt` nếu có bảng `AuthSessionActivity` |
| Hỏi một phiên còn dùng được không | `check_session(token)` | Chỉ đọc; trả `state` nói rõ lý do |
| Ghi nhịp "đang mở phần mềm" | `touch_session(token)` | Thêm hoặc cập nhật một dòng `AuthSessionActivity`, chỉ khi phiên còn hiệu lực |
| Dọn phiên cũ | `cleanup_expired_sessions()` | Xóa tối đa 1.000 dòng mỗi lần, đã hết hạn hoặc thu hồi quá 30 ngày |

Trang chủ dùng "thu hồi mọi phiên" (nút "Đăng xuất mọi thiết bị"), `list_login_sessions()` (bảng "Phiên đăng nhập") và
`revoke_session_by_id()` (nút "Đăng xuất thiết bị đã chọn"); phần mềm đang mở dùng `check_session()` và
`touch_session()`; tác vụ lập lịch trong [`builtin_tasks.py`](../src/schedule_work/builtin_tasks.py) dùng hàm dọn phiên.
`list_sessions_by_email()` đã có nhưng chưa màn hình nào gọi. `revoke_session()` và `revoke_session_by_id()` trả thành
công cả khi không có phiên nào khớp.

Lịch sử đăng nhập không có bảng riêng: đó chính là các dòng `AuthSessions` đã thu hồi hoặc hết hạn, nên chỉ dài tới
khi tác vụ dọn phiên xóa chúng (30 ngày sau khi phiên kết thúc). Cách dùng cho người quản trị:
[HUONG_DAN_PHIEN_DANG_NHAP.md](HUONG_DAN_PHIEN_DANG_NHAP.md).

### 4.6. OTP quên mật khẩu

Phần OTP cũng dùng SQL trực tiếp; chỉ bước đặt mật khẩu mới là gọi thủ tục.

```mermaid
sequenceDiagram
    actor U as Người dùng
    participant G as Màn hình đăng nhập
    participant D as MyDatabase
    participant S as SQL Server

    U->>G: Nhập email, bấm lấy OTP
    G->>G: PY sinh OTP, hạn 10 phút
    G->>D: PY update_otp_and_time_expired()
    D->>S: SQL _lock_user, rồi kiểm tra hạn không quá 15 phút
    D->>S: SQL xóa mã cũ cùng Purpose, thêm mã mới
    Note over D,S: Lưu HMAC-SHA256, không lưu mã gốc
    G->>U: Gửi OTP qua email
    U->>G: Nhập OTP và mật khẩu mới
    G->>D: PY verify_and_consume_otp()
    D->>S: SQL _lock_user, đọc mã chưa dùng, còn hạn, Attempts dưới 5
    D->>D: PY tính lại HMAC, so sánh thời gian hằng định
    D->>S: SQL Attempts + 1, đúng thì ghi ConsumedAt
    alt Sai, hết hạn, đã dùng hoặc quá 5 lần
        D-->>G: INVALID_OTP
    else Đúng
        D-->>G: user_id, auth_version
        G->>D: PY update_password_user() với auth_version vừa nhận
        D->>S: SP usp_User_SetPassword
        Note over S: Kiểm tra IsActivate và AuthVersion<br/>Ghi hash mới, AuthVersion + 1
    end
```

```mermaid
stateDiagram-v2
    state "Chờ nhập, Attempts từ 0 đến 4" as CN
    state "Đã dùng, có ConsumedAt" as DD
    state "Hết lượt, Attempts = 5" as HL
    state "Hết hạn" as HH
    state "Lệch AuthVersion" as LV
    [*] --> CN: update_otp_and_time_expired
    CN --> CN: nhập sai, Attempts + 1
    CN --> DD: nhập đúng
    CN --> HL: nhập sai lần thứ 5
    CN --> HH: qua ExpiresAt
    CN --> LV: AuthVersion của tài khoản đổi
    CN --> CN: xin mã mới, thay dòng cũ
    HL --> CN: xin mã mới
    HH --> CN: xin mã mới
    DD --> CN: xin mã mới
    LV --> CN: xin mã mới
```

- Mọi trường hợp từ chối đều trả cùng mã `INVALID_OTP`, để không lộ lý do.
- Xin mã mới thì bộ đếm về 0. CSDL không giới hạn số lần xin mã; giao diện chỉ khóa nút trong 30 giây.
- OTP đã dùng thì không phục hồi được. Nếu đặt mật khẩu lỗi sau bước này, người dùng phải xin mã mới.
- Khóa `OTP_HMAC_KEY` phải giống nhau trên mọi máy dùng chung CSDL. Xem
  [hướng dẫn khóa bí mật, mục 6](HUONG_DAN_KHOA_BI_MAT.md#6-các-khóa-có-sẵn-khác-otp-và-máy-chủ-thông-báo).

### 4.7. Vòng đời trạng thái tài khoản

```mermaid
stateDiagram-v2
    state "Chờ kích hoạt: IsActivate = 0, ActivatedAt NULL" as CK
    state "Đang hoạt động: IsActivate = 1" as HD
    state "Bị vô hiệu hóa: IsActivate = 0, ActivatedAt có giá trị" as VH
    [*] --> CK: usp_User_RegisterLocal
    [*] --> CK: usp_User_LoginExternal, CREATED_PENDING
    [*] --> HD: 06_seed_admin_user.sql
    CK --> HD: usp_User_Activate
    HD --> VH: usp_User_Deactivate
    VH --> HD: usp_User_Activate
    CK --> [*]: usp_User_Delete
    HD --> [*]: usp_User_Delete
    VH --> [*]: usp_User_Delete
```

Python gọi các bước này qua `activate_user(activate=True/False)` và `delete_account()`. Cột `Status` **không** tham
gia vòng đời; `set_user_status()` chỉ sửa ghi chú. Thủ tục không phân biệt "chờ kích hoạt" với "bị vô hiệu hóa":
khi đăng nhập, cả hai đều bị từ chối như nhau.

---

## 5. Bản đồ thủ tục

### 5.1. Lời gọi đi qua `_call()` như thế nào

```mermaid
flowchart LR
    A["Hàm công khai: kiểm tra và chuẩn hóa đầu vào"] --> B["_call: tra khóa trong PROCEDURES"]
    B --> C["EXEC dbo.usp_... với tham số dạng dấu hỏi, autocommit"]
    C --> D{"SQL Server báo lỗi?"}
    D -->|"Không"| E["_read_sets rồi _success"]
    D -->|"Có"| F["_failure: lấy số lỗi, tra ERRORS"]
    E --> G["dict kết quả chuẩn"]
    F --> G
```

Dict chuẩn: `{'success', 'code', 'message', 'data', 'columns', 'records', 'result_sets'}`. `data` là danh sách tuple,
`records` là danh sách dict, cả hai lấy từ tập kết quả **đầu tiên**; thủ tục trả nhiều tập thì đọc `result_sets`. Lỗi
có thêm `error_id` để tra trong log. Đầu vào sai kiểu thì hàm Python ném `ValueError` trước khi gọi CSDL.

### 5.2. Bảng tra

*Hồ sơ đầy đủ* là một dòng 19 cột: `UserId, UserName, Email, FullName, PhoneNumber, DateOfBirth, Address, AvatarUrl,
IsActivate, ActivatedAt, Privilege, Status, CreatedAt, UpdatedAt, LastLoginAt, ProfileCreatedAt, ProfileUpdatedAt,
AuthVersion, HasLocalPassword`.

Mã `51102` và `51103` có ở mọi thủ tục **ghi** nên được viết tắt là **G**.

| Khóa | Thủ tục | Tham số Python truyền | Kết quả trả về | Mã lỗi | Hàm Python gọi |
| --- | --- | --- | --- | --- | --- |
| `get` | [`usp_User_Get`](database/10_proc_user_get.sql) | `UserId, Email` | Tập 1: hồ sơ đầy đủ. Tập 2: các liên kết ngoài | 51100, 51117 | `get_user`, và gián tiếp `get_username`, `list_sessions_by_email`... |
| `list` | [`usp_User_List`](database/11_proc_user_list.sql) | `UserId, Email, PageNumber, PageSize` | Tập 1: `TotalRows`. Tập 2: hồ sơ của trang | 51101, 51117 | `list_users_page`, và gián tiếp `list_users`, `get_information_all_user` |
| `register` | [`usp_User_RegisterLocal`](database/12_proc_user_register_local.sql) | `Email, UserName, PasswordHash, PasswordSalt, FullName, PhoneNumber, DateOfBirth, Address, AvatarUrl` | Hồ sơ đầy đủ | G, 51105, 51106, 51107, 51108 | `create_new_user` |
| `external` | [`usp_User_LoginExternal`](database/13_proc_user_login_external.sql) | `Provider, ProviderUserId, ProviderEmail, UserName, FullName, PhoneNumber, DateOfBirth, Address, AvatarUrl` | `result_code, UserId, UserName, Email, FullName, Privilege, IsActivate, Provider, ProviderUserId, AuthVersion` | G, 51100, 51105, 51108, 51109 | `resolve_or_register_external_user` |
| `profile` | [`usp_User_UpdateProfile`](database/14_proc_user_update_profile.sql) | `UserId, Email, UserName`, rồi từng cặp giá trị và cờ `Set...` cho `FullName, PhoneNumber, DateOfBirth, Address, AvatarUrl` | Hồ sơ đầy đủ | G, 51100, 51108, 51110, 51117 | `update_user_profile` |
| `delete` | [`usp_User_Delete`](database/15_proc_user_delete.sql) | `UserId, Email` | `UserId, Email, UserName, Deleted` | G, 51100, 51117 | `delete_account` |
| `link` | [`usp_User_LinkExternal`](database/16_proc_user_link_external.sql) | `UserId, Provider, ProviderUserId, ProviderEmail` | `result_code, UserId, Provider, ProviderUserId, ProviderEmail, AuthVersion` | G, 51109 | `link_external_account`, `link_google_account` |
| `unlink` | [`usp_User_UnlinkExternal`](database/17_proc_user_unlink_external.sql) | `UserId, Provider, ProviderUserId` | `result_code` + hồ sơ đầy đủ (các cột hồ sơ `NULL` nếu bị từ chối) | G, 51109, 51118 | `unlink_external_account` |
| `activate` | [`usp_User_Activate`](database/18_proc_user_activate.sql) | `UserId, Email` | Hồ sơ đầy đủ | G, 51100, 51117 | `activate_user(activate=True)` |
| `deactivate` | [`usp_User_Deactivate`](database/24_proc_user_deactivate.sql) | `UserId, Email` | Hồ sơ đầy đủ | G, 51100, 51117 | `activate_user(activate=False)` |
| `status` | [`usp_User_SetStatus`](database/19_proc_user_set_status.sql) | `Status, UserId, Email` | Hồ sơ đầy đủ | G, 51100, 51117 | `set_user_status` |
| `email` | [`usp_User_ChangeEmail`](database/20_proc_user_change_email.sql) | `NewEmail, UserId, Email` | Hồ sơ đầy đủ | G, 51100, 51104, 51105, 51106, 51117 | `change_email_user` |
| `credentials` | [`usp_User_GetLocalCredentials`](database/21_proc_user_get_local_credentials.sql) | `Email` | `UserId, Email, PasswordHash, PasswordSalt, IsActivate, AuthVersion`, hoặc 0 dòng | 51117 | `get_local_credentials`, và gián tiếp `login_local`, `get_password_salt_password_privilege_user` |
| `login` | [`usp_User_RecordLocalLogin`](database/22_proc_user_record_local_login.sql) | `UserId, ExpectedAuthVersion` | Hồ sơ đầy đủ | G, 51100, 51104, 51115 | `record_local_login`, và gián tiếp `login_local`, `update_last_login_at` |
| `password` | [`usp_User_SetPassword`](database/23_proc_user_set_password.sql) | `UserId, PasswordHash, ExpectedAuthVersion, PasswordSalt` | Hồ sơ đầy đủ | G, 51100, 51104, 51115, 51116 | `update_password_user` |

Quy tắc chung của các thủ tục nhận cả `UserId` và `Email`: có `UserId` thì dùng `UserId` và bỏ qua email; `UserId`
không tồn tại thì báo `51100`, không chuyển sang tìm theo email. `usp_User_RecordLocalLogin` và `usp_User_SetPassword`
có viết nhánh `51117` nhưng không nhận tham số email nên nhánh này không xảy ra.

Hai thủ tục không nằm trong `PROCEDURES`:

| Thủ tục | Tham số | Kết quả | Mã lỗi | Ai gọi |
| --- | --- | --- | --- | --- |
| [`usp_UpdateLastLoginAt`](database/25_proc_update_last_login_at.sql) | `Email` | Không trả dòng nào | — | Không ai trong mã hiện tại |
| [`usp_Chatbot_ResolveSession`](database/41_proc_chatbot_resolve_session.sql) | `TokenHash` | `UserId, Email, UserName, Privilege, ExpiresAt` | 52000, 52001 | Máy chủ Chatbot |

### 5.3. Các hàm chạy SQL trực tiếp

| Hàm trong `MyDatabase` | Bảng | Thao tác |
| --- | --- | --- |
| `_lock_user` (dùng nội bộ) | `Users` | Khóa và đọc một tài khoản |
| `change_role_user` | `Users` | Đổi `Privilege`, tăng `AuthVersion` |
| `create_session_by_email` | `Users`, `AuthSessions` | Đọc, thêm phiên |
| `get_user_by_session`, `list_sessions_by_email`, `check_session` | `AuthSessions`, `Users` | Đọc |
| `list_login_sessions` | `AuthSessions`, `Users`, `AuthSessionActivity` (nếu có) | Đọc |
| `touch_session` | `AuthSessions`, `Users`, `AuthSessionActivity` | Đọc, thêm hoặc cập nhật nhịp |
| `revoke_session`, `revoke_session_by_id` | `AuthSessions` | Cập nhật |
| `revoke_all_sessions_by_email` | `Users`, `AuthSessions` | Cập nhật |
| `cleanup_expired_sessions` | `AuthSessions` | Xóa |
| `list_own_login_devices` | `AuthSessions` | Đọc lịch sử đăng nhập của chính tài khoản đang giữ phiên |
| `save_notification` | `Users`, `UserNotifications` | Đọc, thêm hoặc cập nhật một thông báo (`MERGE`) |
| `list_notifications` | `Users`, `UserNotifications` | Đọc |
| `mark_notifications_read`, `resolve_notifications` | `Users`, `UserNotifications` | Cập nhật `ReadAt` |
| `send_notification` | `Users`, `UserNotifications` | Đọc, thêm một dòng cho mỗi người nhận |
| `purge_notifications` | `UserNotifications` | Xóa dòng quá hạn giữ |
| `update_otp_and_time_expired` | `Users`, `UserOTP` | Đọc, xóa, thêm |
| `verify_and_consume_otp` | `Users`, `UserOTP` | Đọc, cập nhật |

---

## 6. Bảng mã lỗi

### 6.1. Mã `THROW` của phần mềm

Người dùng thấy thông báo ở cột cuối (từ dict `ERRORS`), **không** thấy câu chữ viết trong `THROW`. Giao diện có thể
thêm chữ trước hoặc sau.

| Số | `code` trong Python | Ý nghĩa, nơi phát sinh | Thông báo người dùng thấy |
| --- | --- | --- | --- |
| 51100 | `NOT_FOUND` | Không có tài khoản, hoặc thiếu cả `UserId` lẫn email | Không tìm thấy tài khoản. |
| 51101 | `INVALID_PAGE` | `usp_User_List`: trang < 1 hoặc cỡ trang ngoài 1–200 | Thông tin phân trang không hợp lệ. |
| 51102 | `TRANSACTION_MODE` | Thủ tục ghi bị gọi khi đang có giao tác bao ngoài | Cấu hình transaction chưa phù hợp. |
| 51103 | `BUSY` | Chờ quá 10 giây mà không lấy được khóa `UserManagement.Write` | Hệ thống đang bận; vui lòng thử lại. |
| 51104 | `ACCOUNT_INACTIVE` | Đổi email, ghi nhận đăng nhập hoặc đặt mật khẩu khi `IsActivate = 0` | Tài khoản chưa kích hoạt hoặc đã bị vô hiệu hóa. |
| 51105 | `INVALID_EMAIL` | Đăng ký, đăng nhập ngoài, đổi email | Email không hợp lệ. |
| 51106 | `EMAIL_EXISTS` | Đăng ký, đổi email | Email đã có tài khoản. |
| 51107 | `MISSING_DATA` | Đăng ký thiếu tên hiển thị, họ tên hoặc hash | Thiếu thông tin đăng ký bắt buộc. |
| 51108 | `INVALID_DOB` | Đăng ký, đăng nhập ngoài, sửa hồ sơ | Ngày sinh không được ở tương lai. |
| 51109 | `INVALID_PROVIDER` | Đăng nhập ngoài, liên kết, gỡ liên kết | Thông tin tài khoản bên ngoài không hợp lệ. |
| 51110 | `INVALID_NAME` | Sửa hồ sơ với tên rỗng | Tên hiển thị không được rỗng. |
| 51111 | `EXTERNAL_IN_USE` | Có trong `ERRORS`, không thủ tục nào ném | Tài khoản bên ngoài đã thuộc người khác. |
| 51112 | `LINK_NOT_FOUND` | Như trên | Không tìm thấy liên kết. |
| 51113 | `LAST_LOGIN_METHOD` | Như trên | Không thể xóa phương thức đăng nhập cuối cùng. |
| 51115 | `AUTH_CHANGED` | `AuthVersion` đã đổi từ lúc Python đọc | Thông tin xác thực đã thay đổi; hãy xác thực lại. |
| 51116 | `INVALID_HASH` | Đặt mật khẩu với hash rỗng | Hash mật khẩu không hợp lệ. |
| 51117 | `AMBIGUOUS_EMAIL` | Một email khớp nhiều dòng `Users` | Email khớp nhiều tài khoản; cần kiểm tra dữ liệu. |
| 51118 | `UNEXPECTED_ROWS` | `usp_User_UnlinkExternal`: số dòng bị sửa không như dự kiến | Dữ liệu vừa bị thay đổi ở nơi khác; hãy tải lại rồi thử lại. |
| 51300 | `INVALID_OTP_EXPIRY` | SQL trong `update_otp_and_time_expired()` | Hạn OTP phải ở tương lai và không quá 15 phút. |
| 52000 | `SESSION_INVALID` | `usp_Chatbot_ResolveSession`: phiên không hợp lệ | Phiên đăng nhập không hợp lệ hoặc đã hết hạn. |
| 52001 | `TOKEN_HASH_REQUIRED` | `usp_Chatbot_ResolveSession`: thiếu mã băm | Thiếu mã phiên đăng nhập. |
| 59001 | `MIGRATION_ORDER` | Chạy migration sai thứ tự | CSDL chưa cài đủ script; liên hệ quản trị viên. |
| 59002 | `MIGRATION_CONFLICT` | Migration gặp đối tượng trùng tên | CSDL có đối tượng trùng tên; liên hệ quản trị viên. |

### 6.2. Mã có sẵn của SQL Server được dịch

| Số | `code` | Thông báo | Nguyên nhân |
| --- | --- | --- | --- |
| 208 | `MISSING_SCHEMA` | Thiếu bảng; kiểm tra script cài đặt. | Bảng chưa được tạo |
| 229 | `PERMISSION_DENIED` | Tài khoản kết nối CSDL chưa được cấp quyền cho thao tác này. | Tài khoản SQL của phần mềm thiếu quyền trên bảng hoặc thủ tục |
| 547 | `RELATED_DATA` | Dữ liệu liên quan không cho phép thao tác này. | Vi phạm khóa ngoại hoặc CHECK |
| 1205 | `BUSY` | Giao dịch bị xung đột; vui lòng thử lại. | Deadlock |
| 2601, 2627 | `DUPLICATE` | Dữ liệu đã tồn tại. | Trùng chỉ mục duy nhất, UNIQUE hoặc khóa chính |
| 2812 | `MISSING_PROCEDURE` | Chưa cài đủ procedure cần thiết. | Thủ tục chưa được tạo |

Lỗi không có trong `ERRORS` (kể cả sai mật khẩu kết nối, hết thời gian chờ) trả `DATABASE_ERROR` với thông báo
"Không thể xử lý cơ sở dữ liệu.".

### 6.3. Mã do riêng Python sinh

`INVALID_CREDENTIALS`, `HASH_VERIFY_ERROR` (trong `login_local`), `INVALID_SESSION`, `INVALID_OTP`, `AUTH_CHANGED`
(khi tạo phiên), `CAPACITY_TIMEOUT` (chờ lượt kết nối quá lâu), `REENTRANT_CALL` (mở kết nối lồng nhau trong cùng
luồng). Các mã này không có số lỗi SQL.

### 6.4. Các dải mã đã dành riêng

| Dải | Dành cho |
| --- | --- |
| 50001–50004 | `usp_BackupDatabase` trong `master`, xem [`sql_agent_jobs.py`](../src/services/sql_agent_jobs.py) |
| 50000–51999 | Toàn bộ dải này thuộc mẫu; đang dùng 51100–51118 (trừ 51114) và 51300 |
| 52000–52099 | Module Chatbot |
| **52100 trở đi** | **Nghiệp vụ mới, mỗi module một khối 100 mã** |
| 59001, 59002 | Dùng chung cho mọi migration |

Module mới được dùng lại ba mã chung `51101`, `51102`, `51103` với đúng ý nghĩa cũ.

---

## 7. Phân quyền SQL

### 7.1. Tài khoản của phần mềm

[`30_create_login_and_user.sql`](database/30_create_login_and_user.sql) tạo LOGIN (vào được máy chủ) và USER (vào được
CSDL), cùng tên mặc định `ducquanapp_login`. Tệp từ chối chạy nếu chưa đổi mật khẩu giữ chỗ.

```mermaid
flowchart LR
    L["LOGIN ducquanapp_login"] --> U["USER ducquanapp_login trong DucQuanApp"]
    U -->|"GRANT EXECUTE ON SCHEMA::dbo"| P["Mọi thủ tục dbo"]
    U -->|"db_datareader, db_datawriter"| T["Đọc và ghi mọi bảng"]
    P -->|"Cùng chủ sở hữu dbo"| T2["Bảng được thủ tục dùng tới"]
    CL["Login của Chatbot"] --> R["role_chatbot_auth"]
    R -->|"GRANT EXECUTE"| C["Chỉ usp_Chatbot_ResolveSession"]
```

| Tham số trong `30_` | Mặc định | Tác dụng |
| --- | --- | --- |
| `@GrantExecute` | `1` | `GRANT EXECUTE ON SCHEMA::dbo`: gọi được mọi thủ tục, kể cả thủ tục tạo sau này |
| `@AddDataReader` | `1` | Vai trò `db_datareader`: đọc mọi bảng |
| `@AddDataWriter` | `1` | Vai trò `db_datawriter`: ghi mọi bảng |
| `@AddDbOwner` | `0` | Vai trò `db_owner`: toàn quyền, **không nên bật** |

[`31_`](database/31_permissions_grant_deny_revoke.sql) là công cụ chạy một lệnh `GRANT`, `DENY`, `REVOKE` hoặc thêm/bớt
vai trò; mặc định `@DryRun = 1` nên chỉ in câu lệnh. [`32_`](database/32_query_permissions.sql) xem kết quả. Trong bộ
script gốc **không có lệnh `DENY` nào được áp dụng sẵn**.

### 7.2. Vì sao chỉ gọi thủ tục trong danh sách cho phép

`_call()` chỉ nhận khóa có trong `PROCEDURES`. Tên thủ tục và tên tham số vì vậy luôn là hằng số trong mã; giá trị
người dùng nhập đi qua dấu `?` của ODBC. Không có đường nào để chuỗi nhập vào trở thành câu lệnh SQL.

Thủ tục và bảng cùng chủ sở hữu `dbo`, nên người chỉ có quyền `EXECUTE` vẫn chạy được thủ tục mà không cần quyền trên
bảng. `role_chatbot_auth` tận dụng đúng điều này.

Hai giới hạn cần biết:

- **Thủ tục không biết ai đang bấm nút.** Không thủ tục `usp_User_*` nào kiểm tra người gọi có phải `Admin`; việc đó
  do giao diện Python làm. Ai có mật khẩu của tài khoản SQL này đều gọi được `usp_User_Delete`. Vì vậy phải bảo vệ
  mật khẩu kết nối như một khóa quản trị.
- **Tài khoản chỉ có `EXECUTE` hiện chưa đủ để phần mềm chạy trọn vẹn.** Tạo/kiểm tra phiên, OTP và đổi quyền dùng
  SQL trực tiếp ([mục 5.3](#53-các-hàm-chạy-sql-trực-tiếp)), nên cần thêm quyền trên bảng.

### 7.3. Quyền hẹp hơn mặc định

Thay cho `db_datareader` + `db_datawriter` trên mọi bảng, có thể chỉ cấp đúng quyền mà mục 5.3 dùng tới. Hãy thử trên
CSDL thử nghiệm trước:

```sql
-- Chạy trong CSDL của phần mềm, bằng tài khoản quản trị
GRANT EXECUTE ON SCHEMA::dbo TO [<user_ung_dung>];
GRANT SELECT, UPDATE ON dbo.Users TO [<user_ung_dung>];
GRANT SELECT, INSERT, UPDATE, DELETE ON dbo.AuthSessions TO [<user_ung_dung>];
GRANT SELECT, INSERT, UPDATE ON dbo.AuthSessionActivity TO [<user_ung_dung>];   -- nếu đã chạy 07_
GRANT SELECT, INSERT, UPDATE, DELETE ON dbo.UserOTP TO [<user_ung_dung>];
GRANT SELECT, INSERT, UPDATE, DELETE ON dbo.UserNotifications TO [<user_ung_dung>];   -- nếu đã chạy 08_
```

Sau đó gỡ user khỏi hai vai trò bằng `31_` với `@Action = N'DROP_ROLE'`. Đừng `DENY SELECT` trên `Users`: `DENY` thắng
`GRANT` và làm hỏng bước khóa tài khoản khi tạo phiên.

Cách tạo tài khoản quyền tối thiểu và cách đưa mật khẩu kết nối tới máy người dùng (Windows Authentication, nhúng vào
exe, cấp từng máy) nằm ở [HUONG_DAN_KHOA_BI_MAT.md, mục 4](HUONG_DAN_KHOA_BI_MAT.md#4-mật-khẩu-sql-server); ví dụ ở
mục 4.1 của tài liệu đó cấp các quyền như trên.

---

## 8. Giao tác, khóa và an toàn dữ liệu

### 8.1. Khung chung của một thủ tục ghi

12 thủ tục ghi, từ `12_` đến `20_` và `22_` đến `24_`, dùng cùng một khung:

```mermaid
flowchart TD
    A["SET XACT_ABORT ON"] --> B{"@@TRANCOUNT = 0?"}
    B -->|"Không"| E1["THROW 51102"]
    B -->|"Có"| C["BEGIN TRY, BEGIN TRANSACTION"]
    C --> D{"sp_getapplock UserManagement.Write, chờ tối đa 10 giây"}
    D -->|"Kết quả âm"| E2["THROW 51103"]
    D -->|"Lấy được"| F["Kiểm tra dữ liệu, ghi bảng, chụp kết quả"]
    F -->|"Lỗi"| G["CATCH: ROLLBACK rồi THROW lại lỗi gốc"]
    E2 --> G
    F -->|"Xong"| H["COMMIT, khóa tự nhả"]
    H --> I["SELECT kết quả"]
```

| Cơ chế | Dùng ở đâu | Tác dụng |
| --- | --- | --- |
| `SET XACT_ABORT ON` | 12 thủ tục ghi; giao tác do Python mở; `06_` | Lỗi thực thi thì hủy cả giao tác |
| `TRY/CATCH` + `XACT_STATE()` | 12 thủ tục ghi | Rollback rồi `THROW` lại, giữ nguyên số lỗi để Python tra `ERRORS` |
| `sp_getapplock` `UserManagement.Write` | 12 thủ tục ghi; `_lock_user()` | Mỗi lúc chỉ một thao tác ghi tài khoản; chờ tối đa 10 giây |
| Kiểm tra `@@TRANCOUNT` | 12 thủ tục ghi | Buộc gọi bằng autocommit |
| Chụp kết quả trước `COMMIT` | Các thủ tục ghi trả hồ sơ | `AuthVersion` trả về đúng là của lần ghi này |
| `UPDLOCK, HOLDLOCK` | `_lock_user()`, `verify_and_consume_otp()` | Giữ dòng đã đọc tới hết giao tác |
| `ExpectedAuthVersion` | `22_`, `23_`, `create_session_by_email()` | Phát hiện thông tin xác thực bị đổi giữa lúc đọc và lúc ghi |
| `PK`, `UNIQUE` | Bảng | Lớp chặn cuối nếu hai lệnh cùng ghi một giá trị |

**Mức cô lập**: không script hay mã nào đặt `SET TRANSACTION ISOLATION LEVEL`, nên áp dụng mức mặc định của SQL Server
là `READ COMMITTED`. Việc chống tranh chấp dựa vào applock và hai gợi ý khóa ở bảng trên.

**Thủ tục không theo khung này**: `10_`, `11_`, `21_`, `41_` chỉ đọc; `25_` là một câu `UPDATE` đơn, không lấy applock.

### 8.2. Hai cách Python dùng giao tác

- **Gọi thủ tục**: `_call()` luôn đặt `transactional=False` (autocommit). Đừng bọc `_call()` trong `_transaction()`:
  mở kết nối lồng nhau trong cùng luồng bị chặn bằng `REENTRANT_CALL`, còn tự chạy `EXEC` trong giao tác thì gặp
  `51102`.
- **SQL trực tiếp nhiều bước**: `with self._transaction() as cursor:` bật `XACT_ABORT`, mở giao tác, tự `commit` khi
  ra khỏi khối và `rollback` khi có ngoại lệ. Bước đầu tiên thường là `_lock_user()`, lấy cùng tên khóa với thủ tục.

### 8.3. Giới hạn số kết nối

[`db_concurrency.py`](../src/utils/db_concurrency.py) dùng semaphore giới hạn số kết nối đồng thời **của một đối tượng
`MyDatabase`** (mặc định 4). Vì vậy cả phần mềm phải dùng chung một đối tượng; tạo thêm đối tượng là nhân thêm giới
hạn.

### 8.4. Ví dụ: đổi mật khẩu trong lúc đang đăng nhập

1. Máy A đọc hash và `AuthVersion = 5`, so mật khẩu cũ thấy đúng.
2. Máy B đổi mật khẩu: `usp_User_SetPassword` đưa `AuthVersion` lên 6.
3. Máy A gọi `create_session_by_email(expected_auth_version=5)`. Bước này thấy 5 khác 6, trả `AUTH_CHANGED` và không
   cấp token.

---

## 9. Thêm bảng và thủ tục cho nghiệp vụ mới

Quy ước đầy đủ nằm ở
[`references/database.md`](../.claude/skills/python-windows-app-template/references/database.md). Phần này tóm tắt và
đưa một ví dụ chạy được.

> - **Không `ALTER`/`DROP` đối tượng gốc** (6 bảng, các thủ tục `usp_User_*`...). Cần thêm thông tin cho người dùng thì
>   tạo bảng mới có cột `UserId VARCHAR(16)`.
> - **Không để phần mềm hay công cụ tự chạy migration lên CSDL thật.** Người quản trị xem lại, sao lưu, chạy thử trên
>   CSDL thử nghiệm rồi mới chạy tay.

### 9.1. Quy tắc đặt tên

| Đối tượng | Quy tắc | Ví dụ với module `Kho` |
| --- | --- | --- |
| Module | PascalCase, không dùng `User`, `Auth`, `App` | `Kho` |
| Bảng | `dbo.<Module><Thực thể>` | `dbo.KhoMatHang` |
| Thủ tục | `dbo.usp_<Module>_<Hành động>` | `dbo.usp_Kho_DatSoLuong` |
| Ràng buộc | `PK_<Bảng>`, `UQ_<Bảng>_<Cột>`, `DF_<Bảng>_<Cột>`, `CK_<Bảng>_<Quy tắc>`, `FK_<Bảng>_<Bảng tham chiếu>` | `CK_KhoMatHang_SoLuong` |
| Chỉ mục | `IX_<Bảng>_<Cột>`; không tạo trùng cột với `PK_`/`UQ_` | `IX_KhoMatHang_TenHang` |
| Mã lỗi | Khối 100 mã, bắt đầu từ 52100; module thứ hai dùng 52200 | `52100`, `52101` |
| Applock | `N'<Module>.Write'` | `N'Kho.Write'` |
| Tệp | `assets/sql/migrations/NNN_<module>_<mô tả>.sql` | `010_kho_tables.sql` |

Cột chuẩn: khóa chính `BIGINT IDENTITY`; `CreatedAt`, `UpdatedAt` là `DATETIME2(7)` giờ UTC; `CreatedBy`, `UpdatedBy` là
`VARCHAR(16) NULL` lưu `UserId` và **không** đặt khóa ngoại, để xóa tài khoản không bị chặn. Chữ tiếng Việt dùng
`NVARCHAR`; tiền dùng `DECIMAL(18,2)`.

### 9.2. Quy trình

```mermaid
flowchart TD
    A["Viết tệp trong assets/sql/migrations"] --> B["Chạy check_sql_conflicts.py"]
    B --> C{"Kết quả OK?"}
    C -->|"Không"| A2["Đổi tên hoặc mã lỗi"] --> B
    C -->|"Có"| D["Khai báo PROCEDURES và ERRORS"]
    D --> E["Viết hàm Python và test"]
    E --> F["Chạy migration trên CSDL thử nghiệm"]
    F --> G["check_sql_conflicts.py --live-check, chạy câu SQL in ra trên CSDL đích"]
    G --> H["Sao lưu, rồi người quản trị chạy migration theo số thứ tự"]
```

Thư mục `assets/sql/migrations/` chưa có sẵn trong mẫu; tạo khi viết tệp đầu tiên. Lưu tệp dạng UTF-8 có BOM. Tệp đã
chạy ở môi trường thật thì không sửa nữa: muốn đổi cấu trúc, thêm tệp mới với số lớn hơn.

### 9.3. Ví dụ hoàn chỉnh: module `Kho`

**Bước 1 — `000_app_schema_migrations.sql`**: tạo một lần cho mỗi phần mềm. Chép khối
`IF OBJECT_ID(N'dbo.AppSchemaMigrations', N'U') IS NULL ... END` trong
[`40_table_app_schema_migrations.sql`](database/40_table_app_schema_migrations.sql). CSDL đã chạy `40_` thì tệp này tự
bỏ qua.

**Bước 2 — `010_kho_tables.sql`**: tệp tạo bảng viết thành một batch, không có `GO`, để `RETURN` dừng được cả tệp.

```sql
-- 010_kho_tables.sql: bảng của module Kho. Chạy lại nhiều lần không sao.
SET NOCOUNT ON;
SET XACT_ABORT ON;
IF OBJECT_ID(N'dbo.AppSchemaMigrations', N'U') IS NULL
    THROW 59001, N'Chưa chạy 000_app_schema_migrations.sql.', 1;
IF EXISTS (SELECT 1 FROM dbo.AppSchemaMigrations WHERE MigrationId = N'010_kho_tables')
BEGIN
    PRINT N'010_kho_tables đã chạy trước đó - bỏ qua.';
    RETURN;
END;
IF OBJECT_ID(N'dbo.KhoMatHang') IS NOT NULL
    THROW 59002, N'Xung đột: dbo.KhoMatHang đã tồn tại.', 1;

BEGIN TRANSACTION;
CREATE TABLE dbo.KhoMatHang
(
    MatHangId BIGINT IDENTITY(1,1) NOT NULL,
    MaHang VARCHAR(50) NOT NULL,
    TenHang NVARCHAR(200) NOT NULL,
    SoLuong INT NOT NULL CONSTRAINT DF_KhoMatHang_SoLuong DEFAULT (0),
    CreatedAt DATETIME2(7) NOT NULL CONSTRAINT DF_KhoMatHang_CreatedAt DEFAULT SYSUTCDATETIME(),
    UpdatedAt DATETIME2(7) NOT NULL CONSTRAINT DF_KhoMatHang_UpdatedAt DEFAULT SYSUTCDATETIME(),
    CreatedBy VARCHAR(16) NULL,     -- UserId, không đặt khóa ngoại
    UpdatedBy VARCHAR(16) NULL,
    CONSTRAINT PK_KhoMatHang PRIMARY KEY (MatHangId),
    CONSTRAINT UQ_KhoMatHang_MaHang UNIQUE (MaHang),
    CONSTRAINT CK_KhoMatHang_SoLuong CHECK (SoLuong >= 0)
);
CREATE INDEX IX_KhoMatHang_TenHang ON dbo.KhoMatHang (TenHang);
INSERT dbo.AppSchemaMigrations (MigrationId) VALUES (N'010_kho_tables');
COMMIT;
```

**Bước 3 — `011_kho_procedures.sql`**:

```sql
-- 011_kho_procedures.sql: thủ tục của module Kho.
IF OBJECT_ID(N'dbo.KhoMatHang', N'U') IS NULL
    THROW 59001, N'Chạy 010_kho_tables.sql trước.', 1;
GO
SET ANSI_NULLS ON;
GO
SET QUOTED_IDENTIFIER ON;
GO
CREATE OR ALTER PROCEDURE dbo.usp_Kho_DatSoLuong
    @MaHang VARCHAR(50), @SoLuong INT, @UpdatedBy VARCHAR(16)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF @@TRANCOUNT<>0 THROW 51102, N'Procedure cần kết nối không có transaction bao ngoài.', 1;
    IF @SoLuong IS NULL OR @SoLuong < 0 THROW 52101, N'Số lượng không hợp lệ.', 1;
    SET @MaHang = LTRIM(RTRIM(@MaHang));
    BEGIN TRY
        BEGIN TRANSACTION;
        DECLARE @Lock INT;
        EXEC @Lock = sys.sp_getapplock @Resource=N'Kho.Write', @LockMode=N'Exclusive',
             @LockOwner=N'Transaction', @LockTimeout=10000;
        IF @Lock < 0 THROW 51103, N'Không lấy được khóa cập nhật; thử lại.', 1;
        UPDATE dbo.KhoMatHang
           SET SoLuong=@SoLuong, UpdatedAt=SYSUTCDATETIME(), UpdatedBy=@UpdatedBy
         WHERE MaHang=@MaHang;
        IF @@ROWCOUNT = 0 THROW 52100, N'Không tìm thấy mặt hàng.', 1;
        COMMIT;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK;
        THROW;  -- giữ mã lỗi gốc để Python tra ERRORS
    END CATCH;
    SELECT MatHangId, MaHang, TenHang, SoLuong, UpdatedAt
      FROM dbo.KhoMatHang WHERE MaHang=@MaHang;
END;
GO
IF NOT EXISTS (SELECT 1 FROM dbo.AppSchemaMigrations WHERE MigrationId = N'011_kho_procedures')
    INSERT dbo.AppSchemaMigrations (MigrationId) VALUES (N'011_kho_procedures');
GO
```

`GRANT EXECUTE ON SCHEMA::dbo` đã bao gồm thủ tục mới. Nếu bạn cấp quyền theo từng thủ tục thì thêm
`GRANT EXECUTE ON dbo.usp_Kho_DatSoLuong TO [<user_ung_dung>];`.

**Bước 4 — khai báo trong `database_service.py`**: thêm dòng vào hai dict đã có.

```python
# Thêm vào PROCEDURES (thứ tự tên = thứ tự giá trị truyền cho _call)
    'kho_dat_so_luong': ('usp_Kho_DatSoLuong', ('MaHang', 'SoLuong', 'UpdatedBy')),

# Thêm vào ERRORS
    52100: ('KHO_ITEM_NOT_FOUND', 'Không tìm thấy mặt hàng.'),
    52101: ('KHO_INVALID_QUANTITY', 'Số lượng không hợp lệ.'),
```

**Bước 5 — hàm trong lớp `MyDatabase`**: kiểm tra đầu vào rồi trả nguyên dict của `_call()`.

```python
    def kho_dat_so_luong(self, ma_hang, so_luong, user_id):
        """
        Đặt số lượng tồn của một mặt hàng.
        Trả dict chuẩn: success, code, message, data, columns, records, result_sets.
        """
        ma_hang = _text(ma_hang, 'Mã hàng', 50)
        if type(so_luong) is not int or so_luong < 0:
            raise ValueError('Số lượng phải là số nguyên >= 0')
        return self._call('kho_dat_so_luong', ma_hang, so_luong, _user_id(user_id))
```

Đừng dùng `_require_changed()` cho module mới vì thông báo của nó nói về tài khoản. Khi module có nhiều hàm, tách ra
`src/services/<module>_service.py` với lớp nhận `MyDatabase` dùng chung.

**Bước 6 — test với CSDL giả lập**, `tests/test_kho.py`:

```python
"""Kiểm thử module Kho: đúng thủ tục, đúng tham số (không cần SQL Server)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position,protected-access
from services.database_service import MyDatabase


class KhoTests(unittest.TestCase):
    def test_goi_dung_thu_tuc(self):
        db = object.__new__(MyDatabase)     # bỏ qua __init__: không kết nối thật
        calls = []

        def fake_execute(query, params=None, **_kwargs):
            calls.append((query, tuple(params or ())))
            columns, row = ["MaHang", "SoLuong"], ("A01", 5)
            return MyDatabase._success([{"columns": columns, "data": [row],
                                         "records": [dict(zip(columns, row))]}])

        db._execute_query = fake_execute
        result = db.kho_dat_so_luong(" A01 ", 5, "U001")

        self.assertTrue(result["success"])
        self.assertEqual(result["records"][0]["SoLuong"], 5)
        self.assertEqual(calls, [
            ("EXEC dbo.usp_Kho_DatSoLuong @MaHang=?, @SoLuong=?, @UpdatedBy=?", ("A01", 5, "U001"))])


if __name__ == "__main__":
    unittest.main()
```

Khi test **giao diện**, thêm phương thức cùng tên vào lớp `FakeDatabase` của
[`tests/test_gui_smoke.py`](../tests/test_gui_smoke.py), ghi lời gọi vào `self.calls` và trả `self._ok([...])`.

**Bước 7 — kiểm tra và chạy**, ở thư mục gốc dự án:

```bat
python .claude/skills/python-windows-app-template/scripts/check_sql_conflicts.py
python -m unittest tests.test_kho -v
python .claude/skills/python-windows-app-template/scripts/check_sql_conflicts.py --live-check > live_check.sql
```

Lệnh đầu phải kết thúc bằng `KẾT QUẢ: OK - không xung đột`. Lệnh cuối chỉ **in ra** câu SQL kiểm tra; mở
`live_check.sql` trong SSMS, chạy trên CSDL đích, không có dòng `XUNG ĐỘT` mới chạy migration. Chạy bằng dòng lệnh thì
thêm `-b` để dừng ngay khi lỗi:

```bat
sqlcmd -S <may_chu> -d <ten_csdl>_Test -E -b -i assets\sql\migrations\000_app_schema_migrations.sql
sqlcmd -S <may_chu> -d <ten_csdl>_Test -E -b -i assets\sql\migrations\010_kho_tables.sql
sqlcmd -S <may_chu> -d <ten_csdl>_Test -E -b -i assets\sql\migrations\011_kho_procedures.sql
```

Trong SSMS, `THROW` ở batch đầu không ngăn các batch sau `GO` chạy tiếp, nên hãy đọc tab **Messages** sau mỗi tệp.

---

## 10. Kiểm tra nhanh và lỗi thường gặp

### 10.1. Câu truy vấn kiểm tra (chỉ `SELECT`)

Chọn đúng CSDL trong SSMS rồi chạy từng câu.

```sql
-- 1. Đủ bảng và thủ tục chưa? Bản gốc: 7 bảng, 16 thủ tục (có Chatbot: 8 và 17)
SELECT type_desc, name, modify_date
FROM sys.objects
WHERE is_ms_shipped = 0 AND type IN ('U', 'P')
ORDER BY type_desc, name;

-- 2. Khóa ngoại và quy tắc khi xóa
SELECT name, OBJECT_NAME(parent_object_id) AS BangCon,
       OBJECT_NAME(referenced_object_id) AS BangCha, delete_referential_action_desc
FROM sys.foreign_keys
ORDER BY BangCon;

-- 3. Tài khoản đang chờ kích hoạt
SELECT UserId, UserName, Email, CreatedAt
FROM dbo.Users
WHERE IsActivate = 0 AND ActivatedAt IS NULL
ORDER BY CreatedAt DESC;

-- 4. Quyền không nằm trong danh sách phần mềm hiểu
SELECT UserId, Email, Privilege
FROM dbo.Users
WHERE Privilege NOT IN (N'Admin', N'User', N'Guest');

-- 5. Số phiên còn hiệu lực của từng người
SELECT u.Email, COUNT(*) AS SoPhien, MAX(s.ExpiresAt) AS HanXaNhat
FROM dbo.AuthSessions AS s
JOIN dbo.Users AS u ON u.UserId = s.UserId
WHERE s.RevokedAt IS NULL AND s.ExpiresAt > SYSUTCDATETIME()
  AND u.IsActivate = 1 AND s.AuthVersion = u.AuthVersion
GROUP BY u.Email
ORDER BY SoPhien DESC;

-- 6. Tình trạng OTP gần đây (không có mã gốc để xem)
SELECT u.Email, o.Purpose, o.Attempts, o.ExpiresAt, o.ConsumedAt,
       CASE WHEN o.ConsumedAt IS NOT NULL THEN N'đã dùng'
            WHEN o.ExpiresAt <= SYSUTCDATETIME() THEN N'hết hạn'
            WHEN o.Attempts >= 5 THEN N'hết lượt'
            WHEN o.AuthVersion <> u.AuthVersion THEN N'lệch AuthVersion'
            ELSE N'còn dùng được' END AS TinhTrang
FROM dbo.UserOTP AS o
JOIN dbo.Users AS u ON u.UserId = o.UserId
ORDER BY o.CreatedAt DESC;

-- 7. Tài khoản có nhiều liên kết ngoài
SELECT UserId, COUNT(*) AS SoLienKet
FROM dbo.UserExternalLogin
GROUP BY UserId
HAVING COUNT(*) > 1;

-- 8. Migration đã chạy (chỉ khi có bảng này)
SELECT MigrationId, AppliedAt, AppliedBy
FROM dbo.AppSchemaMigrations
ORDER BY AppliedAt;
```

### 10.2. Lỗi thường gặp

| Hiện tượng | Nguyên nhân | Cách xử lý |
| --- | --- | --- |
| "Đang ở CSDL [master], hãy chọn đúng CSDL..." | Chưa chọn CSDL trong SSMS | Chọn ở ô *Available Databases* rồi F5 lại |
| SSMS báo lỗi cú pháp ở `:setvar` | Chưa bật SQLCMD Mode | *Query > SQLCMD Mode* |
| Tiếng Việt trong thông báo của thủ tục bị vỡ | Tệp `.sql` mất BOM khi lưu | Lưu lại dạng UTF-8 có BOM rồi chạy lại tệp |
| "Thiếu bảng; kiểm tra script cài đặt." | Chưa chạy đủ `01_`–`05_`, hoặc kết nối nhầm CSDL | Chạy truy vấn 1; kiểm tra tên CSDL trong cấu hình |
| "Chưa cài đủ procedure cần thiết." | Thiếu thủ tục `10_`–`24_` | Chạy tệp còn thiếu |
| "Không thể xử lý cơ sở dữ liệu." | Lỗi không có trong `ERRORS`: mất kết nối, hết thời gian chờ | Tìm trong log theo `error_id` |
| "Tài khoản kết nối CSDL chưa được cấp quyền cho thao tác này." | Tài khoản SQL của phần mềm thiếu quyền trên một bảng hoặc thủ tục (lỗi 229) | Kiểm tra quyền bằng `32_`; cấp như [mục 7.3](#73-quyền-hẹp-hơn-mặc-định) |
| Bảng "Phiên đăng nhập" ở trang chủ ghi "CSDL chưa chạy docs/database/07_table_auth_session_activity.sql" | CSDL cài từ trước chưa có bảng `AuthSessionActivity`, hoặc tài khoản SQL chưa có quyền trên bảng đó | Chạy `07_` một lần; phần mềm tự nhận trong vòng 10 phút, không cần mở lại |
| Thông báo ở chuông mất sau khi thoát phần mềm; log có dòng "CSDL chưa dùng được bảng dbo.UserNotifications" | CSDL cài từ trước chưa có bảng `UserNotifications`, hoặc tài khoản SQL chưa có quyền trên bảng đó | Chạy `08_` một lần; phần mềm tự nhận trong vòng 10 phút, không cần mở lại |
| Đăng nhập được nhưng báo "chưa tạo được phiên làm việc" hoặc "chưa thể ghi nhớ" | Thường là tài khoản SQL chỉ có `EXECUTE`, không ghi được `AuthSessions`; hoặc tài khoản vừa bị đổi | Cấp quyền như [mục 7.3](#73-quyền-hẹp-hơn-mặc-định); đăng nhập lại |
| Đăng ký xong nhưng không đăng nhập được | `IsActivate = 0`, đang chờ duyệt | Quản trị viên kích hoạt |
| "Hệ thống đang bận; vui lòng thử lại." | Khóa `UserManagement.Write` bị giữ quá 10 giây, hoặc deadlock | Thử lại; nếu lặp lại, tìm cửa sổ SSMS còn giao tác chưa `COMMIT` |
| "Cấu hình transaction chưa phù hợp." | Gọi thủ tục ghi trong giao tác khác | Gọi qua `_call()`, không tự bọc giao tác |
| "Thông tin xác thực đã thay đổi; hãy xác thực lại." | `AuthVersion` đã tăng, ví dụ người khác vừa đổi quyền | Nạp lại danh sách hoặc đăng nhập lại |
| Mọi thiết bị bị đăng xuất sau khi sửa tài khoản | Thao tác đó tăng `AuthVersion` | Đúng thiết kế, xem [mục 3.1](#31-dbousers--tài-khoản) |
| OTP đúng nhưng báo không hợp lệ | Hết 10 phút, nhập sai 5 lần, đã xin mã mới, hoặc các máy có `OTP_HMAC_KEY` khác nhau | Xin mã mới; đồng nhất khóa giữa các máy |
| Người liên kết cả Google lẫn Facebook không đăng nhập ngoài được: "Database trả kết quả đăng nhập không đúng cấu trúc" | `usp_User_LoginExternal` trả một dòng cho mỗi liên kết, `oauth_login()` chỉ nhận một dòng | Tạm thời đăng nhập bằng mật khẩu; tìm tài khoản bị ảnh hưởng bằng truy vấn 7 |
| Lỗi 15063 khi chạy `30_` | Login đã có user tên khác trong CSDL | Làm theo chú thích đầu tệp `30_` để đổi tên user |
| `59001` hoặc `59002` khi chạy migration | Sai thứ tự, hoặc trùng tên đối tượng | Chạy tệp số nhỏ trước; không xóa đối tượng đang có dữ liệu |

### 10.3. Tài liệu liên quan

- [README của `docs/database`](database/README.md): cách chạy từng tệp, giải thích `GRANT`/`DENY`/`REVOKE`.
- [HUONG_DAN_KHOA_BI_MAT.md](HUONG_DAN_KHOA_BI_MAT.md): mật khẩu kết nối, `OTP_HMAC_KEY`, cấp cấu hình cho máy người dùng.
- [HUONG_DAN_CHATBOT.md](HUONG_DAN_CHATBOT.md): cài `40_`, `41_` và nối Chatbot với CSDL của phần mềm.
- [HUONG_DAN_THONG_BAO.md](HUONG_DAN_THONG_BAO.md): bảng `UserNotifications` được dùng thế nào, gửi thông báo cho tài khoản khác.
