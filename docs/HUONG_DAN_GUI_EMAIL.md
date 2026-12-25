# Gửi email mà không để lộ mật khẩu

Phần mềm gửi email cho người dùng: mã OTP quên mật khẩu, thông báo tạo/kích hoạt tài khoản, cảnh báo...
Tài liệu này giúp bạn chọn cách cấp thông tin gửi mail cho máy người dùng **mà không dùng tệp `.env`**,
và không để lộ mật khẩu email.

> Cấu hình cơ bản (các biến `EMAIL_*`, `SMTP_*`, lệnh gửi thư thử) xem [README mục 9](../README.md#9-gửi-email).

## 0. Vì sao email khó hơn tài khoản CSDL

Nếu máy người dùng tự đăng nhập máy chủ mail bằng mật khẩu, thì mật khẩu đó **phải có mặt trên máy người dùng**.
Dù đã mã hóa, người rành kỹ thuật vẫn lấy ra được. Với CSDL điều này tạm chấp nhận được, vì tài khoản SQL của
phần mềm chỉ có quyền EXECUTE các procedure cần dùng. Còn mật khẩu email bị lộ thì người khác **gửi được thư
mạo danh công ty**, tới bất kỳ ai.

Vì vậy, cách tốt nhất là **không để mật khẩu email trên máy người dùng**.

| Cách | Mật khẩu email nằm ở đâu | Máy người dùng phải làm gì | Mức an toàn |
|---|---|---|---|
| **1. Máy chủ mail nội bộ không cần mật khẩu** | Không có mật khẩu | Không làm gì | Cao nhất |
| **2. SQL Server gửi mail (Database Mail)** | Chỉ trên máy chủ SQL | Không làm gì | Cao |
| 3. Cấp sẵn cho từng máy (`%APPDATA%\...\email.json`) | Trên từng máy, mã hóa DPAPI | Chép tệp một lần mỗi máy | Trung bình |
| **4. Nhúng vào exe** | Trong exe, chỉ làm rối | Không làm gì | Thấp |

Thứ tự nên chọn: **1** nếu công ty có máy chủ chuyển tiếp mail nội bộ, nếu không thì **2** nếu máy chủ SQL
không phải bản Express. Cách **4** chỉ dùng khi không còn cách nào khác.

---

## 1. Máy chủ mail nội bộ không cần mật khẩu (SMTP relay)

### Là gì

Nhiều công ty có một máy chủ chuyển tiếp mail (SMTP relay): nó **nhận thư từ các máy trong mạng nội bộ mà
không hỏi mật khẩu**, chỉ dựa vào địa chỉ IP của máy gửi. Máy chủ Exchange, Postfix nội bộ, *Google Workspace
SMTP relay* (`smtp-relay.gmail.com`) hay *Microsoft 365 connector* đều làm được việc này.

Khi đó phần mềm không cần mật khẩu, và cả tệp cấu hình có thể đóng gói thẳng vào exe vì không có gì bí mật.

### Cần hỏi bộ phận IT

- Địa chỉ máy chủ relay và cổng (thường là `25`, đôi khi `587`).
- Dải IP nào được phép gửi qua relay (máy người dùng phải nằm trong dải đó).
- Địa chỉ gửi được phép dùng, ví dụ `no-reply@congty.com`.
- Máy chủ có STARTTLS không, và chứng chỉ có phải tự ký không.

### Cấu hình

1. Tạo tệp `data/email.json` (tệp đi kèm chương trình, **không có trường `password`**):

    ```json
    {
        "service": "internal",
        "sender": "no-reply@congty.com",
        "sender_name": "Phần mềm DucQuan",
        "host": "mail.congty.local",
        "port": 25,
        "security": "auto",
        "verify_tls": true
    }
    ```

    - `service: internal` + không có mật khẩu → phần mềm **không đăng nhập**, chỉ gửi.
    - `security: auto`: dùng STARTTLS nếu máy chủ hỗ trợ, nếu không thì gửi không mã hóa (an toàn vì không có
      mật khẩu nào được gửi đi).
    - Máy chủ nội bộ dùng chứng chỉ tự ký thì đặt `"verify_tls": false`.

2. Đóng gói tệp này vào exe: thêm vào [`assets/pyinstaller/exe_config.json`](../assets/pyinstaller/exe_config.json)
   một mục `datas` cạnh mục `update_information.json`:

    ```json
    {
     "optionDest": "datas",
     "value": "D:/Project/Window_App_Template/data/email.json;data/"
    }
    ```

3. Thử trên máy lập trình (máy phải nằm trong dải IP được phép):

    ```powershell
    cd src
    python -m services.email_service --to ban@congty.com
    ```

### Lưu ý

- Ai ở trong mạng nội bộ cũng gửi được thư qua relay này, nên IT thường giới hạn địa chỉ gửi và số thư.
  Đây là trách nhiệm của máy chủ mail, không phải của phần mềm.
- Nếu một máy đã có `%APPDATA%\DucQuan\data\email.json` hoặc biến `EMAIL_*` trong `.env`, các giá trị đó
  **ghi đè** tệp đi kèm. Xóa chúng nếu muốn mọi máy dùng chung cấu hình relay.

---

## 2. Để SQL Server gửi mail (Database Mail)

### SQL Server Database Mail là gì

**Database Mail** là tính năng có sẵn trong SQL Server: chính **máy chủ SQL** đăng nhập máy chủ mail (SMTP)
và gửi thư. Phần mềm chỉ cần gọi một procedure, giống như gọi các procedure khác.

```
 Máy người dùng                     Máy chủ SQL Server                         Máy chủ mail
┌──────────────┐  EXEC dbo.     ┌──────────────────────────────────┐  SMTP   ┌──────────────┐
│ DucQuan.exe  │ usp_Mail_Send  │ usp_Mail_Send                    │ ──────▶ │ Gmail / O365 │
│ (không có    │ ─────────────▶ │  └▶ msdb.dbo.sp_send_dbmail      │         │ / nội bộ     │
│  mật khẩu    │                │       └▶ hàng đợi ─▶ DatabaseMail│         └──────────────┘
│  email)      │                │  Mật khẩu SMTP lưu trong msdb    │
└──────────────┘                └──────────────────────────────────┘
```

- **Tài khoản (account)**: thông tin máy chủ SMTP (địa chỉ, cổng, tên đăng nhập, mật khẩu, địa chỉ gửi).
  Mật khẩu được lưu mã hóa trong CSDL hệ thống `msdb`, người dùng thường không đọc lại được.
- **Hồ sơ (profile)**: tên gọi gom một hay nhiều tài khoản (tài khoản 2 dùng khi tài khoản 1 lỗi).
  Phần mềm gửi thư theo tên hồ sơ.
- **`msdb.dbo.sp_send_dbmail`**: procedure gửi thư. Thư được **xếp vào hàng đợi** rồi tiến trình
  `DatabaseMail.exe` của SQL Server gửi đi ở nền, nên lệnh gọi trả về ngay.
- **Nhật ký**: `msdb.dbo.sysmail_allitems` (từng thư và trạng thái `sent`/`failed`/`unsent`),
  `msdb.dbo.sysmail_event_log` (lý do lỗi).

**Lợi ích:**
- Mật khẩu email chỉ nằm trên máy chủ SQL, không có trong exe hay trên máy người dùng.
- Đổi mật khẩu email: sửa một lần trên máy chủ, **không phải phát hành lại phần mềm**.
- Mọi thư đều có nhật ký tập trung trên máy chủ.

**Hạn chế:**
- **SQL Server Express không hỗ trợ Database Mail** (vẫn thấy các procedure trong `msdb` nhưng thư không
  bao giờ được gửi). Cần bản Standard, Enterprise hoặc Developer.
- Database Mail chỉ hỗ trợ **STARTTLS** (cổng 587 hoặc 25), không hỗ trợ SSL ngầm ở cổng 465.
- Máy chủ SQL phải ra được Internet tới máy chủ mail (hoặc tới relay nội bộ).
- Tài khoản SQL của phần mềm gửi được thư **tới bất kỳ ai** qua hồ sơ này (nhưng không đọc được mật khẩu).
  Nếu lo bị lạm dụng, hãy để chính procedure tự dựng nội dung thư (ví dụ procedure tạo OTP rồi tự gửi),
  thay vì cho phần mềm truyền nội dung tùy ý.

### Bước 1: Bật Database Mail và tạo hồ sơ (chạy một lần, tài khoản sysadmin)

Mở SSMS bằng tài khoản quản trị, sửa các giá trị ở đầu script rồi nhấn F5.
(Cũng làm được bằng giao diện: SSMS > *Management* > *Database Mail* > *Configure Database Mail*.)

```sql
-- ===== THAM SỐ (sửa ở đây) =====================================================
DECLARE @ProfileName  sysname       = N'DucQuan_Mail';           -- Tên hồ sơ, phần mềm gửi theo tên này
DECLARE @AccountName  sysname       = N'DucQuan_NoReply';
DECLARE @Sender       NVARCHAR(320) = N'no-reply@congty.com';    -- Địa chỉ gửi
DECLARE @DisplayName  NVARCHAR(128) = N'Phần mềm DucQuan';       -- Tên hiển thị của người gửi
DECLARE @SmtpServer   sysname       = N'smtp.gmail.com';         -- Gmail / smtp.office365.com / máy chủ nội bộ
DECLARE @SmtpPort     INT           = 587;                       -- STARTTLS: 587 (không dùng 465)
DECLARE @SmtpUser     NVARCHAR(128) = N'no-reply@congty.com';    -- NULL nếu relay không cần đăng nhập
DECLARE @SmtpPassword NVARCHAR(128) = N'<MAT_KHAU_UNG_DUNG>';    -- Gmail: Mật khẩu ứng dụng 16 ký tự
DECLARE @EnableSsl    BIT           = 1;                         -- 1 = STARTTLS
DECLARE @AppLogin     sysname       = N'ducquanapp_login';       -- Login SQL mà phần mềm dùng
-- ===============================================================================
SET NOCOUNT ON;

-- 1. Bật tính năng
EXEC sp_configure 'show advanced options', 1; RECONFIGURE;
EXEC sp_configure 'Database Mail XPs', 1;     RECONFIGURE;

-- 2. Tài khoản SMTP (chạy lại không tạo trùng)
IF NOT EXISTS (SELECT 1 FROM msdb.dbo.sysmail_account WHERE name = @AccountName)
    EXEC msdb.dbo.sysmail_add_account_sp
        @account_name = @AccountName, @email_address = @Sender, @display_name = @DisplayName,
        @mailserver_name = @SmtpServer, @port = @SmtpPort,
        @username = @SmtpUser, @password = @SmtpPassword, @enable_ssl = @EnableSsl;

-- 3. Hồ sơ và gắn tài khoản vào hồ sơ
IF NOT EXISTS (SELECT 1 FROM msdb.dbo.sysmail_profile WHERE name = @ProfileName)
    EXEC msdb.dbo.sysmail_add_profile_sp @profile_name = @ProfileName,
         @description = N'Thư tự động của phần mềm';
IF NOT EXISTS (SELECT 1 FROM msdb.dbo.sysmail_profileaccount AS pa
               JOIN msdb.dbo.sysmail_profile AS p ON p.profile_id = pa.profile_id
               JOIN msdb.dbo.sysmail_account AS a ON a.account_id = pa.account_id
               WHERE p.name = @ProfileName AND a.name = @AccountName)
    EXEC msdb.dbo.sysmail_add_profileaccount_sp
         @profile_name = @ProfileName, @account_name = @AccountName, @sequence_number = 1;

-- 4. Cho login của phần mềm dùng Database Mail: tạo user trong msdb + vai trò DatabaseMailUserRole
DECLARE @sql NVARCHAR(MAX) =
      N'IF DATABASE_PRINCIPAL_ID(' + QUOTENAME(@AppLogin, '''') + N') IS NULL '
    + N'CREATE USER ' + QUOTENAME(@AppLogin) + N' FOR LOGIN ' + QUOTENAME(@AppLogin) + N'; '
    + N'ALTER ROLE DatabaseMailUserRole ADD MEMBER ' + QUOTENAME(@AppLogin) + N';';
EXEC msdb.sys.sp_executesql @sql;

-- 5. Cho user đó dùng hồ sơ (hồ sơ riêng tư, chỉ người được cấp mới dùng được)
IF NOT EXISTS (SELECT 1 FROM msdb.dbo.sysmail_principalprofile AS pp
               JOIN msdb.dbo.sysmail_profile AS p ON p.profile_id = pp.profile_id
               JOIN msdb.sys.database_principals AS dp ON dp.sid = pp.principal_sid
               WHERE p.name = @ProfileName AND dp.name = @AppLogin)
    EXEC msdb.dbo.sysmail_add_principalprofile_sp
         @profile_name = @ProfileName, @principal_name = @AppLogin, @is_default = 0;
PRINT N'Đã cấu hình Database Mail.';
```

Gửi thử ngay trên máy chủ (bôi đen rồi F5), sau đó xem nhật ký:

```sql
EXEC msdb.dbo.sp_send_dbmail @profile_name = N'DucQuan_Mail',
     @recipients = N'ban@congty.com', @subject = N'Thư thử Database Mail',
     @body = N'<p>Database Mail hoạt động.</p>', @body_format = 'HTML';

-- sent_status: sent = đã gửi, unsent = đang chờ, failed = lỗi
SELECT TOP (10) mailitem_id, recipients, subject, sent_status, sent_date
FROM msdb.dbo.sysmail_allitems ORDER BY mailitem_id DESC;
-- Lý do lỗi (sai mật khẩu, không kết nối được máy chủ mail...)
SELECT TOP (10) log_date, event_type, description
FROM msdb.dbo.sysmail_event_log ORDER BY log_id DESC;
```

Đổi mật khẩu email sau này:

```sql
EXEC msdb.dbo.sysmail_update_account_sp @account_name = N'DucQuan_NoReply', @password = N'<MAT_KHAU_MOI>';
```

### Bước 2: Procedure của phần mềm (chạy trong CSDL của phần mềm)

Phần mềm không gọi thẳng `msdb.dbo.sp_send_dbmail` mà đi qua một procedure riêng, để tên hồ sơ nằm trên
máy chủ và giữ đúng quy tắc chỉ gọi procedure đã khai báo (`PROCEDURES` trong `database_service.py`).

```sql
CREATE OR ALTER PROCEDURE dbo.usp_Mail_Send
    @To       NVARCHAR(MAX),           -- Nhiều địa chỉ ngăn cách bằng dấu ;
    @Subject  NVARCHAR(255),
    @BodyHtml NVARCHAR(MAX),
    @Cc       NVARCHAR(MAX) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF NULLIF(LTRIM(RTRIM(@To)), N'') IS NULL
    BEGIN
        RAISERROR(N'Chưa có địa chỉ người nhận.', 16, 1);
        RETURN;
    END;

    DECLARE @MailItemId INT;
    -- Thư được xếp vào hàng đợi của Database Mail; lệnh trả về ngay, không chờ gửi xong
    EXEC msdb.dbo.sp_send_dbmail
        @profile_name    = N'DucQuan_Mail',
        @recipients      = @To,
        @copy_recipients = @Cc,
        @subject         = @Subject,
        @body            = @BodyHtml,
        @body_format     = 'HTML',
        @mailitem_id     = @MailItemId OUTPUT;

    SELECT @MailItemId AS MailItemId;
END;
GO
GRANT EXECUTE ON dbo.usp_Mail_Send TO [ducquanapp_login];
```

> Với app tạo từ mẫu, đặt script này vào `assets/sql/migrations/NNN_mail_send.sql` theo quy tắc migration
> (xem skill `references/database.md`), rồi chạy `check_sql_conflicts.py`.

### Bước 3: Gọi từ phần mềm

Trong [`src/services/database_service.py`](../src/services/database_service.py):

```python
# 1. Khai báo procedure trong PROCEDURES (danh sách được phép gọi)
PROCEDURES = {
    ...
    'mail_send': ('usp_Mail_Send', ('To', 'Subject', 'BodyHtml', 'Cc')),
}

# 2. Thêm hàm vào class MyDatabase
    def send_mail_via_database(self, to, subject, body_html, cc=None):
        """
        Nhờ SQL Server (Database Mail) gửi thư. Trả về dict kết quả chuẩn;
        success=True nghĩa là thư đã vào HÀNG ĐỢI của máy chủ (xem msdb.dbo.sysmail_allitems để biết đã gửi chưa).
        """
        recipients = ";".join(to) if isinstance(to, (list, tuple)) else str(to)
        copies = ";".join(cc) if isinstance(cc, (list, tuple)) else cc
        return self._call('mail_send', recipients, str(subject or ''), str(body_html or ''), copies)
```

Gọi từ giao diện (luồng nền, không làm đơ giao diện):

```python
self.run_async(
    self.db.send_mail_via_database, "a@congty.com", "Mã OTP", "<p>Mã của bạn: 123456</p>",
    on_success=lambda result: self.show_info("Email", "Đã gửi.") if result["success"]
                              else self.show_error("Email", result["message"]),
)
```

Muốn mọi thư của phần mềm (OTP, kích hoạt tài khoản...) đi qua Database Mail thì thay chỗ gọi
`InternalEmailSender().send_...` bằng `send_mail_via_database(...)` với cùng tiêu đề và nội dung HTML.

---

## 3. Cấp sẵn cho từng máy (đã có sẵn)

Chép tệp `email.json` có mật khẩu (viết thường) vào `%APPDATA%\DucQuan\data\email.json` của từng tài khoản
Windows. Lần đầu phần mềm đọc tệp, mật khẩu được **tự mã hóa bằng DPAPI** và chỉ giải mã được trên đúng máy và
tài khoản Windows đó. Không lộ qua git hay exe, nhưng phải làm trên từng máy.

---

## 4. Nhúng vào exe

### Là gì

Giống [cấu hình CSDL nhúng](../README.md#630-hai-tùy-chọn-không-cần-chạy-gì-trên-máy-client)
(`src/core/_embedded_db.py`): thông tin email được mã hóa rồi đóng gói vào exe, người dùng tải exe về là gửi
được thư, không phải làm gì.

### Giới hạn (đọc kỹ)

Khóa giải mã buộc phải nằm trong exe, nên đây là **làm rối, không phải bí mật**: người dùng bình thường, công cụ
tìm chuỗi và kho git đều không thấy mật khẩu, nhưng người biết dịch ngược exe Python vẫn lấy được.
Vì vậy chỉ dùng khi chấp nhận rủi ro đó, và **bắt buộc**:

1. Dùng **hộp thư riêng chỉ để gửi** (ví dụ `no-reply@congty.com`), không dùng hộp thư của người thật,
   không chứa thư quan trọng.
2. Gmail: bật Xác minh 2 bước và dùng **Mật khẩu ứng dụng**, không dùng mật khẩu tài khoản. Microsoft 365:
   tài khoản chỉ được bật *Authenticated SMTP*, không có quyền quản trị.
3. Bật giới hạn số thư/ngày nếu nhà cung cấp hỗ trợ, và theo dõi hộp *Đã gửi* của hộp thư đó.
4. Khi nghi bị lộ: **thu hồi Mật khẩu ứng dụng ngay**, tạo mật khẩu mới, đóng gói và phát hành exe mới
   (qua chức năng cập nhật tự động).

### Trạng thái trong mẫu

Mẫu **chưa có** lệnh nhúng cấu hình email (khác với CSDL đã có `services/db_embedded_config.py`).
Muốn dùng cách này cần viết thêm, theo đúng cách của phần CSDL:

- Lệnh trên máy lập trình, ví dụ `python -m services.email_embedded_config --create <tệp nguồn>`, sinh tệp
  `src/core/_embedded_email.py` (thêm vào `.gitignore`) chứa cấu hình đã mã hóa, dùng lại hàm `seal`/`unseal`
  của `db_embedded_config.py`.
- `EmailSettings.load()` trong `email_service.py` đọc thêm nguồn này, xếp **sau** tệp đi kèm và **trước**
  `%APPDATA%\...\email.json`, để máy nào cần cấu hình riêng vẫn ghi đè được.
- `update_app/tools/audit.py` (chạy khi phát hành) thêm một **cảnh báo** cho module này, giống cảnh báo đang có
  với `core._embedded_db`, để người phát hành luôn được nhắc rằng exe đang mang mật khẩu email đã làm rối.

Hãy cân nhắc cách 1 và 2 trước, vì cả hai đều không có mật khẩu email nào nằm trên máy người dùng.
