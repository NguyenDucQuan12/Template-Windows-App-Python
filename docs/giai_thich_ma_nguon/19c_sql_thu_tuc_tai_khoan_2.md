# Script SQL (3): thủ tục xóa tài khoản, liên kết/gỡ tài khoản ngoài, kích hoạt, đổi trạng thái, đổi email

Sáu script này tạo sáu stored procedure (thủ tục lưu sẵn trong CSDL, gọi bằng `EXEC tên @tham_số=...`) sửa hoặc xóa một tài khoản đã có. Phần mềm không tự viết lệnh `UPDATE`/`DELETE` cho các việc này mà gọi thủ tục, để mọi kiểm tra và thay đổi nằm trọn trong một giao dịch ở phía máy chủ. Mỗi tệp chỉ định nghĩa thủ tục; chạy tệp không sửa dữ liệu nào.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`docs/database/15_proc_user_delete.sql`](../database/15_proc_user_delete.sql) | 127 | `usp_User_Delete`: xóa vĩnh viễn một tài khoản |
| [`docs/database/16_proc_user_link_external.sql`](../database/16_proc_user_link_external.sql) | 232 | `usp_User_LinkExternal`: gắn tài khoản Google/Facebook vào tài khoản nội bộ |
| [`docs/database/17_proc_user_unlink_external.sql`](../database/17_proc_user_unlink_external.sql) | 221 | `usp_User_UnlinkExternal`: gỡ liên kết, không cho gỡ cách đăng nhập cuối cùng |
| [`docs/database/18_proc_user_activate.sql`](../database/18_proc_user_activate.sql) | 121 | `usp_User_Activate`: kích hoạt tài khoản |
| [`docs/database/19_proc_user_set_status.sql`](../database/19_proc_user_set_status.sql) | 123 | `usp_User_SetStatus`: sửa nhãn phụ `Status` |
| [`docs/database/20_proc_user_change_email.sql`](../database/20_proc_user_change_email.sql) | 132 | `usp_User_ChangeEmail`: đổi email chính |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-26. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

Quy ước đọc: trong khối mã, phần sau dấu `-- ◄` là lời giải thích của tài liệu, không có trong tệp nguồn. Chú thích `--` không có `◄` là chú thích gốc của tác giả.

**Các bảng được dùng**

| Bảng | Khóa chính | Vai trò trong nhóm thủ tục này |
|---|---|---|
| `Users` | `UserId` | Tài khoản: email (duy nhất), mã băm mật khẩu, `IsActivate`, `Status`, `AuthVersion` |
| `UserProfiles` | `UserId` | Họ tên, điện thoại, địa chỉ...; được ghép vào kết quả trả về |
| `UserExternalLogin` | `(Provider, ProviderUserId)` | Mỗi dòng là một liên kết Google/Facebook của một `UserId` |
| `AuthSessions`, `UserOTP` | `SessionId`; `(UserId, Purpose)` | Phiên đăng nhập và mã OTP; bị xóa theo khi xóa tài khoản, mất hiệu lực khi `AuthVersion` tăng |

**`AuthVersion` là gì.** Đây là số phiên bản xác thực của tài khoản. Mỗi phiên trong `AuthSessions` ghi lại số này lúc đăng nhập, và `get_user_by_session()` (`src/services/database_service.py` dòng 1147) chỉ chấp nhận phiên có số bằng số hiện tại. Vì vậy chỉ cần cộng thêm 1 là mọi phiên cũ của tài khoản hết hiệu lực.

| Thủ tục | Tăng `AuthVersion`? |
|---|---|
| `usp_User_Delete` | Không cần: các phiên bị xóa theo tài khoản |
| `usp_User_LinkExternal` | Có, chỉ khi kết quả là `LINKED` |
| `usp_User_UnlinkExternal` | Có, chỉ khi kết quả là `UNLINKED` |
| `usp_User_Activate` | Có, chỉ khi tài khoản đang ở trạng thái chưa kích hoạt |
| `usp_User_SetStatus` | Không |
| `usp_User_ChangeEmail` | Có |

**Đường đi chung từ Python.** Các hàm trong `src/services/database_service.py` kiểm tra tham số rồi gọi `_call(khóa, ...)` (dòng 527). Hàm này tra từ điển `PROCEDURES` (dòng 40) để ghép câu `EXEC dbo.<tên> @UserId=?, ...` và chạy với `autocommit=True`. Khi thủ tục ném lỗi, `_failure()` (dòng 462) tìm mã lỗi trong từ điển `ERRORS` (dòng 64) và trả thông báo tiếng Việt; mã không có trong từ điển thành `DATABASE_ERROR` với câu "Không thể xử lý cơ sở dữ liệu."

| Mã | Khóa trong `ERRORS` | Thông báo cho người dùng | Thủ tục phát ra |
|---|---|---|---|
| 51100 | `NOT_FOUND` | Không tìm thấy tài khoản. | 15, 18, 19, 20 |
| 51102 | `TRANSACTION_MODE` | Cấu hình transaction chưa phù hợp. | cả sáu |
| 51103 | `BUSY` | Hệ thống đang bận; vui lòng thử lại. | cả sáu |
| 51104 | `ACCOUNT_INACTIVE` | Tài khoản chưa kích hoạt hoặc đã bị vô hiệu hóa. | 20 |
| 51105 | `INVALID_EMAIL` | Email không hợp lệ. | 20 |
| 51106 | `EMAIL_EXISTS` | Email đã có tài khoản. | 20 |
| 51109 | `INVALID_PROVIDER` | Thông tin tài khoản bên ngoài không hợp lệ. | 16, 17 |
| 51117 | `AMBIGUOUS_EMAIL` | Email khớp nhiều tài khoản; cần kiểm tra dữ liệu. | 15, 18, 19, 20 |
| 51118 | `UNEXPECTED_ROWS` | Dữ liệu vừa bị thay đổi ở nơi khác; hãy tải lại rồi thử lại. | 17 |

Sơ đồ quan hệ bảng và các luồng đăng nhập: [`docs/HUONG_DAN_CO_SO_DU_LIEU.md`](../HUONG_DAN_CO_SO_DU_LIEU.md). Thứ tự chạy script: [`docs/database/README.md`](../database/README.md).

---

## `docs/database/15_proc_user_delete.sql`

**Vai trò.** Tạo thủ tục `dbo.usp_User_Delete`, xóa hẳn một tài khoản theo `UserId` hoặc email. Phía Python là `MyDatabase.delete_account()` (`src/services/database_service.py` dòng 772, khóa `'delete'` ở dòng 51). Nơi gọi trong giao diện là nút xóa tài khoản ở trang chủ quản trị (`src/gui/home_window.py` dòng 1152), sau khi đã hỏi xác nhận và chặn việc tự xóa chính mình.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Khối mô tả | 1–21 | Mục đích, phụ thuộc, mã lỗi, cách chạy |
| Phần mở đầu | 22–45 | Chốt an toàn: chỉ chạy đúng CSDL |
| Khai báo thủ tục | 47–62 | Tham số, thiết lập, chặn giao dịch bao ngoài |
| Giao dịch và khóa | 63–70 | Mở giao dịch, lấy khóa ghi chung |
| Tìm tài khoản | 72–97 | Từ `UserId` hoặc email ra đúng một `@Id` |
| Xóa và trả kết quả | 99–113 | `DELETE`, `COMMIT`, xử lý lỗi, dòng kết quả |
| Chạy thử, kết thúc | 115–127 | Lệnh mẫu trong chú thích, tắt chốt |

**Tham số vào**

| Tham số | Kiểu | Ý nghĩa |
|---|---|---|
| `@UserId` | `VARCHAR(16)`, mặc định `NULL` | Được ưu tiên nếu có |
| `@Email` | `NVARCHAR(320)`, mặc định `NULL` | Chỉ dùng khi không có `@UserId` |

**Kết quả trả về.** Một dòng gồm `UserId`, `Email`, `UserName` của tài khoản vừa xóa và `Deleted = 1`.

### Dòng 1–21 — Khối mô tả đầu tệp

```sql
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
```

`/* ... */` là chú thích nhiều dòng, SQL Server bỏ qua toàn bộ. Những điều cần nhớ từ khối này:

- **Khi nào chạy.** Chạy một lần lúc cài đặt và chạy lại mỗi khi bạn sửa nội dung thủ tục.
- **Chạy lại an toàn.** Chạy tệp chỉ thay định nghĩa thủ tục. Dữ liệu chỉ bị xóa khi có ai đó `EXEC` thủ tục.
- **Phụ thuộc.** SQL Server cho tạo thủ tục khi bảng chưa tồn tại (nó chỉ kiểm tra tên bảng lúc chạy), nên thiếu bảng sẽ không lộ ra ở bước này mà ở lần gọi đầu tiên.
- **Cụm "liên kết hỏng"** ở mã 51100 là câu mô tả dùng chung cho cả bộ script; trong tệp này 51100 chỉ xảy ra khi thiếu tham số hoặc không thấy tài khoản.
- **Tên và mã lỗi là hợp đồng với Python.** `check_sql_conflicts.py` được nhắc ở đây nằm trong `.claude/skills/python-windows-app-template/scripts/`.

### Dòng 22–45 — Phần mở đầu: chốt đúng CSDL và thiết lập cho thủ tục

```sql
-- ◄ Hai dòng tùy chọn: bỏ dấu -- để script tự chuyển sang đúng CSDL thay vì chọn tay trong SSMS.
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;    -- ◄ không in thông báo "(1 row affected)" sau mỗi lệnh, cửa sổ Messages gọn hơn
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ Tên CSDL được phép cài thủ tục vào. sysname là kiểu có sẵn của SQL Server cho tên đối tượng (nvarchar(128), không NULL); N'...' là chuỗi Unicode.
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
-- ◄ SESSION_CONTEXT là "từ điển" gắn với kết nối; khóa này chỉ có khi 99_run_all.sql đã đặt trước đó.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    -- ◄ Có giá trị thì dùng nó thay cho tên ghi cứng. SESSION_CONTEXT trả kiểu sql_variant nên phải CONVERT về sysname.
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
IF DB_NAME() <> @DatabaseName    -- ◄ DB_NAME() là CSDL đang chọn ở cửa sổ này; <> nghĩa là "khác"
BEGIN    -- ◄ BEGIN ... END gom nhiều lệnh thành một khối, như phần thụt lề sau if của Python
    DECLARE @CurrentDb sysname = DB_NAME();    -- ◄ cất vào biến vì RAISERROR không nhận lời gọi hàm làm đối số
    -- ◄ Báo lỗi đỏ mức 16 (lỗi do người dùng, sửa được); %s thay bằng hai tên CSDL; NOWAIT đẩy thông báo ra ngay.
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;    -- ◄ từ đây SQL Server chỉ biên dịch, không thực thi: thủ tục không bị tạo nhầm chỗ
END
GO    -- ◄ hết batch 1: các lệnh phía trên được gửi đi và chạy trước
SET ANSI_NULLS ON;    -- ◄ so sánh với NULL theo chuẩn ANSI: cột = NULL không bao giờ đúng, phải dùng IS NULL
GO    -- ◄ kết thúc batch để thiết lập có hiệu lực trước CREATE PROCEDURE
SET QUOTED_IDENTIFIER ON;    -- ◄ dấu "..." dùng cho tên đối tượng, không phải cho chuỗi
GO    -- ◄ batch kế tiếp bắt đầu sạch, chỉ chứa thủ tục
```

Các khái niệm T-SQL xuất hiện lần đầu ở đoạn này:

- **`GO` và batch.** `GO` không phải lệnh T-SQL. SSMS và `sqlcmd` đọc nó như dấu cắt: mọi lệnh từ `GO` trước tới `GO` này được gửi tới máy chủ thành một gói, gọi là batch. Biến khai báo bằng `DECLARE` chỉ sống trong batch của nó, nên `@DatabaseName` biến mất sau dòng 41.
- **`SET NOEXEC ON`.** Thiết lập này gắn với kết nối nên vẫn còn hiệu lực sau `GO`. `RAISERROR` mức 16 chỉ báo lỗi chứ không ngăn các batch sau chạy; chính `NOEXEC` mới là cái chốt giữ cho thủ tục không bị tạo nhầm CSDL.
- **`SET ANSI_NULLS` và `SET QUOTED_IDENTIFIER`.** SQL Server lưu hai thiết lập này cùng thủ tục tại thời điểm tạo và dùng lại mỗi lần gọi, bất kể kết nối gọi đang đặt thế nào. Vì vậy script đặt rõ ràng thay vì dựa vào mặc định của công cụ.

`99_run_all.sql` đặt khóa `TemplateApp.TargetDatabase` một lần ở đầu và xóa ở cuối. Nhờ đó khi chạy cả bộ, bạn chỉ sửa tên CSDL ở một nơi.

### Dòng 47–62 — Khai báo thủ tục và chặn giao dịch bao ngoài

```sql
/* Xóa VĨNH VIỄN một tài khoản.
   CASCADE xóa luôn UserProfiles và tất cả UserExternalLogin.
   Không có tham số/không tìm thấy => lỗi, không bao giờ xóa cả bảng.
   Nếu có bảng đơn hàng/lịch sử khác tham chiếu Users, FK có thể chặn xóa;
   cần chính sách lưu trữ riêng cho các bảng đó. Vô hiệu hóa tạm dùng usp_User_Deactivate.
   Ghi nhiều bảng trong cùng transaction: hoặc hoàn thành hết, hoặc rollback hết.
   Application lock ngăn hai procedure ghi trong bộ này tranh chấp tạo/liên kết.
*/
CREATE OR ALTER PROCEDURE [dbo].[usp_User_Delete]    -- ◄ tạo mới, hoặc ghi đè nếu đã có; quyền đã cấp trên thủ tục được giữ
	-- Hai tham số chính
    @UserId VARCHAR(16)=NULL, @Email NVARCHAR(320)=NULL    -- ◄ Có =NULL nên đều là tùy chọn: gọi bằng ID hoặc bằng email.
AS    -- ◄ sau AS là thân thủ tục
BEGIN
    SET NOCOUNT ON;    -- ◄ không gửi thông báo số dòng, để pyodbc chỉ nhận bảng kết quả
    SET XACT_ABORT ON;    -- ◄ lỗi khi chạy (hoặc Python hết giờ chờ) thì hủy trọn giao dịch
    -- ◄ @@TRANCOUNT là số giao dịch đang mở trên kết nối. Khác 0 nghĩa là nơi gọi đã mở giao dịch: từ chối chạy.
    IF @@TRANCOUNT<>0 THROW 51102,N'Procedure cần kết nối không có transaction bao ngoài.',1;
```

- **`CREATE OR ALTER`** (từ SQL Server 2016 SP1) gộp "tạo" và "sửa", nhờ đó tệp chạy lại được. So với xóa rồi tạo lại, cách này không làm mất quyền `EXECUTE` đã cấp.
- **`SET XACT_ABORT ON`** quan trọng nhất trong tình huống hết giờ. Python đặt thời gian chờ truy vấn 15 giây (`query_timeout=15`, `database_service.py` dòng 263). Khi trình điều khiển ODBC hủy lệnh, khối `CATCH` không được chạy; nhờ `XACT_ABORT` SQL Server tự hủy giao dịch và nhả khóa thay vì để treo.
- **`THROW mã, thông_báo, trạng_thái`** ném lỗi. Mã tự đặt phải từ 50000 trở lên; dự án dùng dải 511xx. Số `1` cuối là "state", không dùng tới.
- **Vì sao cấm giao dịch bao ngoài.** Nếu nơi gọi đã mở giao dịch, lệnh `COMMIT` trong thủ tục chỉ giảm bộ đếm chứ chưa lưu, còn `ROLLBACK` lại hủy luôn cả phần việc của nơi gọi. Python tránh điều này bằng cách gọi thủ tục với `transactional=False`, tức `autocommit=True`.
- `THROW` tuân theo `XACT_ABORT`, nên lỗi 51102 cũng hủy luôn giao dịch của nơi gọi. Đừng bắt lỗi này rồi làm tiếp như chưa có gì.

### Dòng 63–70 — Mở giao dịch và lấy khóa ghi chung

```sql
    BEGIN TRY    -- ◄ như try của Python: lỗi bên trong nhảy xuống BEGIN CATCH
        BEGIN TRANSACTION;    -- ◄ từ đây tới COMMIT: hoặc lưu hết, hoặc không lưu gì

        DECLARE @LockResult INT; -- Khóa    -- ◄ nhận mã trả về của sp_getapplock
		-- Chỉ một thao tác ghi user được thực hiện tại một thời điểm. Khóa tồn tại đến khi COMMIT hoặc ROLLBACK.
        -- ◄ sp_getapplock tạo khóa theo TÊN do ứng dụng đặt, không gắn với bảng hay dòng nào.
        EXEC @LockResult=sys.sp_getapplock @Resource=N'UserManagement.Write',
            -- ◄ Exclusive: mỗi lúc một người giữ. Owner Transaction: tự nhả khi COMMIT/ROLLBACK. 10000 là mili giây.
            @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;  -- chờ tối đa 10 giây.
        -- ◄ Số âm là không lấy được khóa (-1 hết giờ chờ, -3 bị chọn làm nạn nhân deadlock...).
        IF @LockResult<0 THROW 51103,N'Không lấy được khóa cập nhật; thử lại có giới hạn.',1;
```

**Vì sao cần khóa này.** Các thủ tục ghi tài khoản đều có dạng "đọc để kiểm tra, rồi mới sửa". Nếu hai phiên cùng kiểm tra trước khi một bên kịp sửa, cả hai đều thấy hợp lệ. Khóa `UserManagement.Write` buộc chúng xếp hàng. Hàm Python `_lock_user()` (`database_service.py` dòng 982) dùng đúng tên khóa này khi đổi quyền hoặc tạo phiên.

Khóa chỉ có tác dụng với những nơi chịu xin nó. Một câu `UPDATE dbo.Users` gõ tay trong SSMS không hề bị chặn bởi khóa này.

Thời gian chờ khóa 10 giây ngắn hơn thời gian chờ truy vấn 15 giây của Python, nên khi bận người dùng thường nhận được câu "Hệ thống đang bận" (51103) thay vì lỗi hết giờ chung chung.

### Dòng 72–97 — Chuẩn hóa tham số và tìm đúng một tài khoản

```sql
		-- Lấy thời gian hiện tại, chuẩn hóa ID và Email
        -- ◄ SYSUTCDATETIME() là giờ UTC hiện tại, DATETIME2(7) chính xác tới 100 nano giây. Biến này không được dùng ở phần sau.
        DECLARE @Now DATETIME2(7)=SYSUTCDATETIME();
        SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),'');    -- ◄ cắt khoảng trắng hai đầu; NULLIF(x,'') đổi chuỗi rỗng thành NULL
        SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');    -- ◄ Email còn được đổi sang chữ thường.
		-- Biến lưu UserId tìm được và đếm số email khớp
        DECLARE @Id VARCHAR(16)=NULL;    -- ◄ UserId thật sự tìm thấy; NULL là chưa thấy
		DECLARE @EmailMatches BIGINT=0;    -- ◄ số tài khoản khớp email (BIGINT vì COUNT_BIG trả kiểu này)

		-- Nếu có UserId thì sử dụng
        IF @UserId IS NOT NULL    -- ◄ có UserId thì bỏ qua email
        BEGIN
			-- Tìm User có UserId và gán biến đó vào ID
            -- ◄ SELECT @biến=cột: gán giá trị vào biến. Không có dòng nào khớp thì @Id giữ nguyên NULL.
            SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
        END
		-- Nếu chỉ truyền vào Email thì chạy câu lệnh tìm kiếm với điều kiện email
        ELSE IF @Email IS NOT NULL    -- ◄ chỉ tìm theo email khi không truyền UserId
        BEGIN
            -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
            -- ◄ MIN chỉ để có một giá trị duy nhất; số lượng mới quyết định có dùng nó hay không.
            SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
            FROM dbo.Users AS u    -- ◄ u là tên gọi tắt của bảng Users trong câu này
            -- ◄ Chuẩn hóa cả email trong bảng; COLLATE chỉ định quy tắc so sánh chữ cho riêng phép so này.
            WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS; -- So sánh không phân biệt hoa thường (CI) nhưng so sánh có phân biệt dấu (AS)
            IF @EmailMatches>1    -- ◄ từ hai tài khoản trở lên cùng khớp
                -- ◄ Không xóa theo phỏng đoán; người gọi phải chỉ rõ UserId.
                THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
        END
        -- ID không tồn tại không được chuyển sang tìm một email khác.
        -- ◄ Không thấy tài khoản, hoặc cả hai tham số đều trống: dừng trước khi tới lệnh DELETE.
        IF @Id IS NULL THROW 51100,N'Không tìm thấy tài khoản hoặc thiếu UserId/Email.',1;
```

- **Collation** là bộ quy tắc so sánh và sắp xếp chữ. `Latin1_General_100_CI_AS`: `CI` không phân biệt hoa/thường, `AS` phân biệt dấu. Ghi rõ collation giúp kết quả không phụ thuộc cấu hình mặc định của CSDL.
- **ID sai thì không thử email.** Nếu truyền `@UserId` không tồn tại kèm một `@Email` hợp lệ, thủ tục báo 51100. Nó không âm thầm xóa tài khoản mang email đó. Python cũng làm vậy: `_who()` bỏ email khi đã có ID.
- **Cột bị bọc trong hàm.** `LOWER(LTRIM(RTRIM(u.Email)))` khiến SQL Server không tra nhanh qua chỉ mục của `Email` được mà phải duyệt. Với bảng vài nghìn tài khoản thì không đáng kể; tìm theo `UserId` vẫn nhanh nhất.
- **Trùng email có xảy ra không?** Cột `Email` có ràng buộc `UNIQUE`, nhưng ràng buộc so giá trị nguyên gốc. Dữ liệu nhập tay kiểu `' a@x.vn'` (thừa dấu cách ở đầu) vẫn lọt qua và chỉ lộ ra khi so sau chuẩn hóa. Mã 51117 dành cho trường hợp đó.

### Dòng 99–113 — Xóa, đóng giao dịch và trả kết quả

```sql
		-- Lưu thông tin email và tên tài khoản sắp bị xóa
        -- ◄ Hai biến giữ lại thông tin, vì sau DELETE không còn đọc được nữa.
        DECLARE @DeletedEmail NVARCHAR(320),@DeletedName NVARCHAR(200);
        -- ◄ Đọc email và tên ngay trước khi xóa.
        SELECT @DeletedEmail=Email,@DeletedName=UserName FROM dbo.Users WHERE UserId=@Id;

		-- Tiến hành xóa tài khoản, tự động xóa luôn UserProfiles và UserExternalLogin vì đều có khóa ngoại đến UserId của bảng Users
        DELETE dbo.Users WHERE UserId=@Id;    -- ◄ xóa đúng một dòng; các bảng con bị xóa theo nhờ ON DELETE CASCADE
        COMMIT;    -- ◄ lưu thật và nhả khóa
    END TRY
    BEGIN CATCH    -- ◄ như except của Python
        IF XACT_STATE()<>0 ROLLBACK;    -- ◄ XACT_STATE() khác 0 là còn giao dịch dở: hủy, đồng thời nhả khóa
        -- ◄ THROW không đối số: ném lại đúng lỗi ban đầu.
        THROW; -- Giữ mã lỗi gốc để backend xử lý đúng nguyên nhân.
    END CATCH;
    -- ◄ Dòng xác nhận cho Python; CONVERT(BIT,1) tạo giá trị kiểu đúng/sai.
    SELECT @Id AS UserId,@DeletedEmail AS Email,@DeletedName AS UserName,CONVERT(BIT,1) AS Deleted;
END;    -- ◄ hết thân thủ tục
GO    -- ◄ gửi batch chứa CREATE PROCEDURE
```

**Xóa dây chuyền.** Khóa ngoại của `UserProfiles`, `AuthSessions`, `UserOTP` và `UserExternalLogin` đều khai báo `ON DELETE CASCADE`: xóa dòng cha ở `Users` thì SQL Server xóa luôn các dòng con trong cùng giao dịch. Chú thích gốc ở dòng 103 chỉ nhắc hai bảng, thực tế là bốn.

Nếu sau này bạn thêm bảng tham chiếu `Users` mà không có `CASCADE` (đơn hàng chẳng hạn), lệnh `DELETE` sẽ bị khóa ngoại chặn. Lỗi hệ thống đó không có trong `ERRORS`, nên Python báo "Không thể xử lý cơ sở dữ liệu."

Câu `SELECT` cuối đặt sau `COMMIT`: Python chỉ nhận dòng xác nhận khi việc xóa đã được lưu.

### Dòng 115–127 — Lệnh chạy thử và tắt chốt an toàn

```sql
/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
-- CẢNH BÁO: lệnh dưới XÓA THẬT dữ liệu. Chỉ chạy trên CSDL thử nghiệm.
DECLARE @MauEmail NVARCHAR(320) = N'quan.new@example.com';

EXEC dbo.usp_User_Delete @Email=@MauEmail;
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;    -- ◄ bỏ chốt NOEXEC; lệnh SET này vẫn có tác dụng cả khi NOEXEC đang bật
GO    -- ◄ gửi batch cuối cùng
```

Đoạn chạy thử nằm trong `/* */` nên nhấn F5 cho cả tệp không gọi thủ tục. Muốn thử thì bôi đen từ dòng `DECLARE` tới lệnh `EXEC` rồi nhấn F5. Đây là lệnh xóa thật, chỉ dùng trên CSDL thử nghiệm.

**Tóm tắt luồng chạy**
- Quản trị viên chọn tài khoản, xác nhận; `delete_account()` gọi `usp_User_Delete` với `UserId` của dòng đang chọn.
- Thủ tục kiểm tra không có giao dịch bao ngoài, mở giao dịch, lấy khóa `UserManagement.Write`.
- Tìm `@Id` theo `UserId`, hoặc theo email nếu không có `UserId`; không thấy thì 51100, thấy nhiều thì 51117.
- Ghi nhớ email và tên, `DELETE` khỏi `Users`; bốn bảng con bị xóa theo.
- `COMMIT` rồi trả một dòng xác nhận. Có lỗi thì `ROLLBACK` và ném lại lỗi gốc.

**Lưu ý khi sửa tệp này**
- Thủ tục không biết ai đang gọi và không kiểm tra "còn quản trị viên nào không". Việc chặn tự xóa mình chỉ có ở giao diện (`_block_self_action()`, `home_window.py` dòng 1102).
- Đừng bỏ lệnh `IF @Id IS NULL THROW`; đó là chỗ biến lời gọi sai thành lỗi rõ ràng.
- Muốn khóa tạm và giữ dữ liệu thì dùng `usp_User_Deactivate`, không sửa thủ tục này.

---

## `docs/database/16_proc_user_link_external.sql`

**Vai trò.** Tạo thủ tục `dbo.usp_User_LinkExternal`: người dùng đã đăng nhập gắn thêm Google hoặc Facebook để lần sau đăng nhập bằng cách đó. Phía Python là `link_external_account()` (`src/services/database_service.py` dòng 945, khóa `'link'` ở dòng 52) và `link_google_account()` (dòng 959), hàm sau tra `UserId` từ email rồi gọi hàm trước. Giao diện gọi ở `src/gui/home_window.py` dòng 1344.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Khối mô tả | 1–24 | Ý nghĩa sáu mã kết quả, mã lỗi |
| Phần mở đầu | 25–48 | Chốt đúng CSDL |
| Khai báo thủ tục | 50–78 | Tham số, biến kết quả |
| Kiểm tra đầu vào | 80–88 | Chuẩn hóa, chặn nhà cung cấp lạ |
| Giao dịch, khóa, tìm tài khoản | 90–122 | Lấy khóa, loại tài khoản không tồn tại/chưa kích hoạt |
| Xét quyền sở hữu định danh | 123–161 | Bốn tình huống của định danh ngoài |
| Tạo liên kết | 162–198 | `INSERT`, tăng `AuthVersion`, đóng giao dịch |
| Dòng kết quả | 200–212 | Sáu cột trả về |
| Chạy thử, kết thúc | 214–232 | Lệnh mẫu, tắt chốt |

**Tham số vào**

| Tham số | Kiểu | Ý nghĩa |
|---|---|---|
| `@UserId` | `VARCHAR(16)` | Tài khoản nội bộ đang đăng nhập |
| `@Provider` | `NVARCHAR(50)` | `google` hoặc `facebook` |
| `@ProviderUserId` | `NVARCHAR(255)` | Mã người dùng do nhà cung cấp cấp |
| `@ProviderEmail` | `NVARCHAR(320)`, tùy chọn | Email bên nhà cung cấp, chỉ để hiển thị |

**Kết quả trả về.** Luôn một dòng: `result_code`, `UserId`, `Provider`, `ProviderUserId`, `ProviderEmail`, `AuthVersion`. Khi bị từ chối, chỉ `result_code` và `Provider` có giá trị.

### Dòng 1–24 — Khối mô tả đầu tệp

```sql
/* =============================================================================
   Tệp        : 16_proc_user_link_external.sql
   Đối tượng  : dbo.usp_User_LinkExternal (STORED PROCEDURE) - README cũ mục 2.6 mục 7
   Mục đích   : Liên kết tài khoản nội bộ ĐANG ĐĂNG NHẬP với Google/Facebook. Cột result_code:
     LINKED                  : vừa liên kết thành công (tăng AuthVersion)
     ALREADY_LINKED          : đúng định danh này đã thuộc tài khoản này
     EXTERNAL_ACCOUNT_IN_USE : định danh ngoài thuộc tài khoản nội bộ khác
     PROVIDER_ALREADY_LINKED : tài khoản đã liên kết định danh khác cùng provider
     USER_NOT_FOUND          : không có tài khoản nội bộ tương ứng
     USER_INACTIVE           : tài khoản có IsActivate = 0
   Email provider không cần giống email chính. Backend lấy UserId từ phiên đã xác thực.
   Khi nào chạy: sau khi đã tạo các bảng; chạy lại mỗi khi cần cập nhật procedure.
   Chạy lại được không: CÓ - CREATE OR ALTER ghi đè định nghĩa cũ, không đụng tới dữ liệu.
   Phụ thuộc  : 00_create_database.sql và bảng 01 (Users), 02 (UserProfiles), 05 (UserExternalLogin).
                (SQL Server cho phép tạo procedure trước khi có bảng, nhưng sẽ lỗi khi GỌI.)
   Mã lỗi THROW:
     51102: đang có transaction bao ngoài (gọi bằng autocommit=True)
     51103: không lấy được application lock 'UserManagement.Write' trong 10 giây
     51109: Provider/ProviderUserId không hợp lệ
   Cách chạy  : SSMS > mở tệp > chọn CSDL ở ô "Available Databases" trên thanh công cụ
                (hoặc bỏ chú thích dòng USE bên dưới) > sửa @DatabaseName nếu cần > F5.
   LƯU Ý      : GIỮ NGUYÊN tên procedure, tên tham số và mã lỗi - mã nguồn Python
                (src/services/database_service.py) và check_sql_conflicts.py dựa vào chúng.
   ============================================================================= */
```

Thủ tục phân biệt hai loại "không thành công":

- **Kết quả nghiệp vụ** (cột `result_code`): tình huống bình thường, ví dụ Google này đã thuộc người khác. Thủ tục chạy xong, không ném lỗi.
- **Lỗi `THROW`**: gọi sai cách hoặc hệ thống trục trặc.

Vì vậy phía Python, `success = True` chỉ nói rằng câu lệnh chạy xong. Phải đọc thêm `rows[0][0]` mới biết có liên kết được hay không; `_show_database_result()` (`home_window.py` dòng 1353) làm đúng như thế.

Tệp chạy lại an toàn. Phần "Phụ thuộc" có nhắc bảng 02 (`UserProfiles`), nhưng thân thủ tục này chỉ dùng `Users` và `UserExternalLogin`.

### Dòng 25–48 — Phần mở đầu: chốt đúng CSDL

```sql
-- ◄ Tùy chọn: tự chuyển CSDL bằng USE.
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;    -- ◄ tắt thông báo số dòng
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ CSDL đích; sửa ở đây nếu CSDL của bạn tên khác.
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
-- ◄ Đang chạy qua 99_run_all.sql thì đã có tên CSDL trong SESSION_CONTEXT.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    -- ◄ Lấy tên đó thay cho giá trị ghi cứng.
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
IF DB_NAME() <> @DatabaseName    -- ◄ chọn sai CSDL?
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();    -- ◄ tên CSDL hiện tại, để đưa vào câu báo lỗi
    -- ◄ Báo lỗi đỏ, nêu CSDL đang chọn và CSDL cần chọn.
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;    -- ◄ chặn mọi batch phía sau, không tạo thủ tục nhầm chỗ
END
GO    -- ◄ hết batch kiểm tra
SET ANSI_NULLS ON;    -- ◄ được lưu kèm thủ tục khi tạo
GO
SET QUOTED_IDENTIFIER ON;    -- ◄ được lưu kèm thủ tục khi tạo
GO
```

Đoạn này giống hệt tệp đầu tiên của tài liệu. Giải thích đầy đủ nằm ở mục `docs/database/15_proc_user_delete.sql`, dòng 22–45.

### Dòng 50–78 — Khai báo thủ tục và các biến kết quả

```sql
/*
LINKED: vừa liên kết thành công.
ALREADY_LINKED: đúng định danh này đã thuộc người dùng này.
EXTERNAL_ACCOUNT_IN_USE: định danh này thuộc người dùng khác.
PROVIDER_ALREADY_LINKED: người dùng đã liên kết định danh khác cùng provider.
USER_NOT_FOUND: không có tài khoản nội bộ tương ứng.
USER_INACTIVE: tài khoản có IsActivate=0.
*/
CREATE OR ALTER PROCEDURE dbo.usp_User_LinkExternal    -- ◄ ghi đè định nghĩa cũ nếu đã có
	-- Các tham số cần truyền vào
    @UserId VARCHAR(16),    -- ◄ không có =NULL: bắt buộc phải truyền
    @Provider NVARCHAR(50),    -- ◄ tên nhà cung cấp
    @ProviderUserId NVARCHAR(255),    -- ◄ mã người dùng bên Google/Facebook
    @ProviderEmail NVARCHAR(320) = NULL    -- ◄ tham số duy nhất được bỏ trống
AS
BEGIN
    SET NOCOUNT ON;    -- ◄ không gửi thông báo số dòng cho Python
    SET XACT_ABORT ON;    -- ◄ lỗi khi chạy thì hủy trọn giao dịch

    IF @@TRANCOUNT <> 0    -- ◄ nơi gọi đang mở giao dịch?
        -- ◄ Từ chối, vì thủ tục tự quản lý giao dịch.
        THROW 51102, N'Procedure cần kết nối không có transaction bao ngoài.', 1;

	-- Các trường kết quả trả về
    DECLARE @ResultCode NVARCHAR(32) = NULL;    -- ◄ mã kết quả nghiệp vụ, thành cột result_code
    DECLARE @Id VARCHAR(16) = NULL;    -- ◄ UserId tìm thấy trong bảng; NULL là không có
    DECLARE @Email NVARCHAR(320) = NULL;    -- ◄ email chính, sẽ chép vào dòng liên kết
    DECLARE @IsActivate BIT = NULL;    -- ◄ tài khoản đã kích hoạt chưa (BIT: 0, 1 hoặc NULL)
    DECLARE @Owner VARCHAR(16) = NULL;    -- ◄ UserId đang sở hữu định danh ngoài này
    DECLARE @AuthVersion INT = NULL;    -- ◄ phiên bản xác thực trả về cho Python
```

Các biến được khai báo ngoài khối `TRY` cho dễ đọc: chúng được gán trong giao dịch rồi dùng lại ở câu `SELECT` cuối. Trong T-SQL, phạm vi của biến là cả batch hoặc cả thủ tục, không phải khối `BEGIN...END` như nhiều ngôn ngữ khác.

### Dòng 80–88 — Chuẩn hóa và kiểm tra đầu vào

```sql
	-- Chuẩn hóa lại thông tin từ người dùng
    SET @UserId = NULLIF(LTRIM(RTRIM(@UserId)), '');    -- ◄ cắt khoảng trắng; rỗng thành NULL, sau đó ra USER_NOT_FOUND
    SET @Provider = LOWER(LTRIM(RTRIM(@Provider)));    -- ◄ 'Google', ' GOOGLE ' đều thành 'google'
    -- ◄ Email chỉ cắt khoảng trắng, giữ nguyên hoa/thường.
    SET @ProviderEmail = NULLIF(LTRIM(RTRIM(@ProviderEmail)), N'');

    IF @Provider IS NULL    -- ◄ phải xét riêng NULL, vì NULL NOT IN (...) không cho kết quả đúng
       OR @Provider NOT IN (N'google', N'facebook')    -- ◄ chỉ hỗ trợ hai nhà cung cấp
       OR NULLIF(LTRIM(RTRIM(@ProviderUserId)), N'') IS NULL    -- ◄ Mã người dùng NULL hoặc toàn khoảng trắng.
        -- ◄ Ném lỗi trước khi mở giao dịch nên không có gì phải hủy.
        THROW 51109, N'Provider/ProviderUserId không hợp lệ.', 1;
```

`NULL` trong SQL nghĩa là "không biết". So sánh với nó cho kết quả "không biết", mà `IF` chỉ chạy nhánh khi điều kiện đúng hẳn. Nếu thiếu dòng 85, `@Provider = NULL` sẽ lọt qua bước kiểm tra.

`@ProviderUserId` chỉ được *kiểm tra* có rỗng hay không chứ không bị cắt gọt. Nó là chuỗi do nhà cung cấp đặt ra, sửa một ký tự là thành người khác.

### Dòng 90–122 — Mở giao dịch, lấy khóa, tìm tài khoản nội bộ

```sql
    -- ProviderUserId là định danh opaque: không strip/lower hay sửa nội dung.
    BEGIN TRY    -- ◄ lỗi bên trong nhảy xuống BEGIN CATCH
        BEGIN TRANSACTION;    -- ◄ mở giao dịch: hoặc lưu hết, hoặc không lưu gì
		-- Tạo khóa có tên giống với các procedure chỉnh sửa tài khoản người dùng
		-- Tại 1 thời điểm chỉ cho phép 1 thao tác với tài khoản người dùng
        DECLARE @LockResult INT;    -- ◄ mã trả về của lệnh xin khóa
        EXEC @LockResult = sys.sp_getapplock    -- ◄ xin khóa theo tên, không gắn với bảng nào
            @Resource = N'UserManagement.Write',    -- ◄ cùng tên với mọi thủ tục ghi tài khoản khác
            @LockMode = N'Exclusive',    -- ◄ độc quyền: mỗi lúc một người giữ
            @LockOwner = N'Transaction',    -- ◄ tự nhả khi COMMIT/ROLLBACK
            @LockTimeout = 10000;    -- ◄ chờ tối đa 10 giây

        IF @LockResult < 0    -- ◄ số âm là không lấy được khóa
            -- ◄ Python đổi thành "Hệ thống đang bận; vui lòng thử lại."
            THROW 51103, N'Không lấy được khóa cập nhật; thử lại có giới hạn.', 1;

		-- Lấy thời gian hiện tại
        DECLARE @Now DATETIME2(7) = SYSUTCDATETIME();    -- ◄ một mốc giờ UTC cho mọi cột thời gian bên dưới
		-- Lấy thông tin người dùng thông qua ID
        SELECT    -- ◄ gán ba cột vào ba biến trong một lần đọc
            @Id = u.UserId,
            @Email = u.Email,
            @IsActivate = u.IsActivate
        FROM dbo.Users AS u
        WHERE u.UserId = @UserId;    -- ◄ không khớp dòng nào thì cả ba biến vẫn là NULL

        IF @Id IS NULL    -- ◄ không có tài khoản này
        BEGIN
            SET @ResultCode = N'USER_NOT_FOUND';    -- ◄ ghi mã rồi đi tiếp tới COMMIT, không ném lỗi
        END
        ELSE IF @IsActivate = 0    -- ◄ có tài khoản nhưng chưa kích hoạt hoặc đã bị khóa
        BEGIN
            SET @ResultCode = N'USER_INACTIVE';    -- ◄ không cho gắn thêm cách đăng nhập
        END
```

Khóa ở đây bảo vệ quy tắc "mỗi tài khoản chỉ một định danh cho mỗi nhà cung cấp". Bảng `UserExternalLogin` không có ràng buộc nào cho quy tắc đó (khóa chính chỉ là `(Provider, ProviderUserId)`). Nếu hai yêu cầu cùng chạy bước kiểm tra trước khi một bên kịp `INSERT`, tài khoản sẽ có hai liên kết Google.

### Dòng 123–161 — Xét định danh ngoài đang thuộc về ai

```sql
        ELSE
        BEGIN
            -- Bước 1: định danh provider đang thuộc tài khoản nội bộ nào?
            SELECT @Owner = e.UserId    -- ◄ tìm chủ hiện tại của định danh Google/Facebook này
            FROM dbo.UserExternalLogin AS e
            WHERE e.Provider = @Provider    -- ◄ tra theo đúng khóa chính (Provider, ProviderUserId)
              -- ◄ So sánh nhị phân: phân biệt cả chữ hoa và chữ thường.
              AND e.ProviderUserId = @ProviderUserId COLLATE Latin1_General_100_BIN2;

			-- Nếu định danh này đã có (tức là đã liên kết với tài khoản khác)
            IF @Owner IS NOT NULL AND @Owner <> @Id    -- ◄ đã có chủ, và chủ là tài khoản khác
            BEGIN
                -- Ưu tiên xung đột sở hữu định danh bên ngoài.
                -- ◄ từ chối, không chuyển chủ
                SET @ResultCode = N'EXTERNAL_ACCOUNT_IN_USE';
            END
            ELSE IF @Owner = @Id    -- ◄ chủ chính là tài khoản này
            BEGIN
                -- Cùng UserId + Provider + ProviderUserId: không INSERT thêm dòng.
                SET @ResultCode = N'ALREADY_LINKED';    -- ◄ gọi lại lần hai vẫn ra kết quả êm, không lỗi trùng khóa

                -- Chỉ cập nhật metadata như bản trước, không tăng AuthVersion.
                UPDATE dbo.UserExternalLogin    -- ◄ chỉ làm mới thông tin phụ của dòng đã có
                SET ProviderEmail = @ProviderEmail,    -- ◄ email bên nhà cung cấp có thể đã đổi; không truyền thì cột này về NULL
                    UpdatedAt = @Now    -- ◄ đánh dấu thời điểm cập nhật
                WHERE UserId = @Id    -- ◄ ba điều kiện trỏ đúng một dòng liên kết
                  AND Provider = @Provider
                  AND ProviderUserId = @ProviderUserId COLLATE Latin1_General_100_BIN2;
            END
            ELSE IF EXISTS    -- ◄ định danh chưa có chủ; EXISTS trả đúng nếu câu con có ít nhất một dòng
            (
                -- Kiểm tra xem tài khoản này đã liên kết với tài khoản Google/Facebook nào khác chưa
                SELECT 1    -- ◄ chỉ cần biết có dòng hay không, nên chọn hằng số 1
                FROM dbo.UserExternalLogin AS e
                WHERE e.UserId = @Id    -- ◄ đã có liên kết cùng nhà cung cấp, với định danh khác?
                  AND e.Provider = @Provider
            )
            BEGIN
				-- Nếu có rồi thì không cho phép liên kết tài khoản thứ 2
                -- ◄ phải gỡ liên kết cũ trước rồi mới gắn cái mới
                SET @ResultCode = N'PROVIDER_ALREADY_LINKED';
            END
```

`Latin1_General_100_BIN2` so theo mã ký tự, trùng với collation khai báo cho cột `ProviderUserId`. Nhờ vậy `AbC` và `abc` là hai định danh khác nhau.

Thứ tự kiểm tra có chủ ý: định danh đã thuộc người khác thì báo `EXTERNAL_ACCOUNT_IN_USE`, kể cả khi tài khoản đang xét cũng đã có liên kết Google khác.

| `@Owner` | Tài khoản đã có liên kết cùng nhà cung cấp? | Kết quả |
|---|---|---|
| Tài khoản khác | bất kỳ | `EXTERNAL_ACCOUNT_IN_USE` |
| Chính tài khoản này | có (chính nó) | `ALREADY_LINKED` |
| `NULL` (chưa ai có) | có | `PROVIDER_ALREADY_LINKED` |
| `NULL` | không | `LINKED` |

### Dòng 162–198 — Tạo liên kết, tăng `AuthVersion`, đóng giao dịch

```sql
            ELSE    -- ◄ định danh chưa có chủ và tài khoản chưa có liên kết loại này
            BEGIN
				-- Nếu tài khoản này chưa được liên kết thì tiến hành thêm tài khoản này vào
                INSERT dbo.UserExternalLogin    -- ◄ thêm một dòng liên kết
                (
                    -- ◄ Liệt kê rõ cột: thứ tự cột trong bảng có đổi thì lệnh vẫn đúng.
                    UserId, UserEmail, Provider, ProviderUserId, ProviderEmail, CreatedAt, UpdatedAt
                )
                VALUES
                (
                    -- ◄ UserEmail là email chính của tài khoản nội bộ; ProviderEmail là email bên nhà cung cấp.
                    @Id, @Email, @Provider, @ProviderUserId, @ProviderEmail, @Now, @Now
                );

                -- Thêm phương thức đăng nhập mới: đổi phiên bản xác thực.
                UPDATE dbo.Users    -- ◄ sửa tài khoản
                SET UpdatedAt = @Now,
                    AuthVersion = AuthVersion + 1    -- ◄ cộng 1 làm mọi phiên đăng nhập cũ hết hiệu lực
                WHERE UserId = @Id;

                SET @ResultCode = N'LINKED';    -- ◄ mã thành công
            END;

            IF @ResultCode IN (N'LINKED', N'ALREADY_LINKED')    -- ◄ hai trường hợp được coi là đã liên kết
            BEGIN
                -- Chụp version trong transaction; không đọc lại sau COMMIT.
                SELECT @AuthVersion = AuthVersion    -- ◄ đọc khi còn giữ khóa nên đúng là giá trị của lần ghi này
                FROM dbo.Users
                WHERE UserId = @Id;
            END;
        END;

        COMMIT TRANSACTION;    -- ◄ các nhánh từ chối cũng qua đây: không có gì để lưu, nhưng cần nhả khóa
    END TRY
    BEGIN CATCH    -- ◄ có lỗi ở bất kỳ lệnh nào phía trên
        IF XACT_STATE() <> 0    -- ◄ còn giao dịch đang mở
            ROLLBACK TRANSACTION;    -- ◄ bỏ cả INSERT lẫn UPDATE, nhả khóa
        THROW;    -- ◄ ném lại nguyên lỗi gốc cho Python
    END CATCH;
```

`INSERT` và `UPDATE` nằm chung giao dịch: không thể có chuyện đã thêm cách đăng nhập mới mà phiên cũ vẫn còn hiệu lực.

**Hệ quả cần biết.** `LINKED` làm mất hiệu lực cả phiên của người vừa bấm liên kết. Giao diện chỉ hiện "Liên kết tài khoản Google thành công." và không xin phiên mới. Người dùng vẫn ở trong ứng dụng, nhưng token đang giữ không còn dùng được cho trang trò chuyện (`usp_Chatbot_ResolveSession` cũng so `AuthVersion`), và phiên đã ghi nhớ sẽ bị từ chối ở lần mở phần mềm sau.

### Dòng 200–212 — Dòng kết quả trả cho Python

```sql
	-- Trả về các trường cần theiets
    SELECT
        @ResultCode AS result_code,    -- ◄ cột đầu tiên, Python đọc bằng rows[0][0]
        -- ◄ CASE WHEN ... THEN ... END là biểu thức if; không có ELSE nên trường hợp còn lại là NULL
        CASE WHEN @ResultCode IN (N'LINKED', N'ALREADY_LINKED')
             THEN @Id END AS UserId,
        @Provider AS Provider,    -- ◄ luôn trả, đã đổi sang chữ thường
        -- ◄ chỉ trả định danh khi liên kết thuộc về người gọi
        CASE WHEN @ResultCode IN (N'LINKED', N'ALREADY_LINKED')
             THEN @ProviderUserId END AS ProviderUserId,
        -- ◄ email bên nhà cung cấp, cũng chỉ khi đã liên kết
        CASE WHEN @ResultCode IN (N'LINKED', N'ALREADY_LINKED')
             THEN @ProviderEmail END AS ProviderEmail,
        @AuthVersion AS AuthVersion;    -- ◄ NULL nếu bị từ chối
END;
GO    -- ◄ gửi batch chứa CREATE PROCEDURE
```

Khi bị từ chối, kết quả không cho biết tài khoản nào đang giữ định danh đó, nên không lộ thông tin của người khác.

### Dòng 214–232 — Lệnh chạy thử và tắt chốt an toàn

```sql
/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
DECLARE @MauUserId         VARCHAR(16)   = '0123456789ABCDEF';
DECLARE @MauProvider       NVARCHAR(50)  = N'facebook';
DECLARE @MauProviderUserId NVARCHAR(255) = N'<ID_FACEBOOK_DA_XAC_THUC>';
DECLARE @MauProviderEmail  NVARCHAR(320) = N'quan.facebook@example.com';

EXEC dbo.usp_User_LinkExternal @UserId=@MauUserId,
@Provider=@MauProvider,@ProviderUserId=@MauProviderUserId,
@ProviderEmail=@MauProviderEmail;
-- Nếu định danh đã thuộc người khác: result_code = EXTERNAL_ACCOUNT_IN_USE;
-- không chuyển quyền sở hữu tự động.
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;    -- ◄ bỏ chốt NOEXEC; lệnh SET này vẫn có tác dụng cả khi NOEXEC đang bật
GO    -- ◄ gửi batch cuối cùng
```

Lệnh mẫu dùng giá trị giữ chỗ; thay bằng một `UserId` có thật trong CSDL thử nghiệm trước khi bôi đen và chạy.

**Tóm tắt luồng chạy**
- Người dùng xác thực với Google trong trình duyệt; ứng dụng nhận `google_id` và email, hỏi xác nhận.
- `link_google_account()` tra `UserId` theo email rồi gọi `usp_User_LinkExternal`.
- Thủ tục kiểm tra đầu vào (51109), mở giao dịch, lấy khóa (51103).
- Lần lượt xét: tài khoản có tồn tại, có kích hoạt, định danh thuộc ai, đã có liên kết cùng loại chưa.
- Nếu hợp lệ: thêm dòng `UserExternalLogin`, tăng `AuthVersion`, `COMMIT`.
- Giao diện đọc `result_code` và chọn câu thông báo trong `_LINK_RESULT_MESSAGES` (`home_window.py` dòng 62).

**Lưu ý khi sửa tệp này**
- Thêm nhà cung cấp mới phải sửa cả danh sách `IN (...)` ở đây, ở `17_proc_user_unlink_external.sql`, ở `13_proc_user_login_external.sql` và hàm `_provider()` trong `database_service.py`.
- Thêm `result_code` mới thì thêm câu tương ứng vào `_LINK_RESULT_MESSAGES`, nếu không giao diện chỉ báo "trạng thái chưa được hỗ trợ".
- `result_code` phải luôn là cột đầu tiên, vì Python đọc theo vị trí.
- Thủ tục tin `@UserId` được truyền vào. Nơi gọi phải lấy nó từ phiên đã xác thực, không lấy từ ô nhập liệu.

---

## `docs/database/17_proc_user_unlink_external.sql`

**Vai trò.** Tạo thủ tục `dbo.usp_User_UnlinkExternal`, gỡ một liên kết Google/Facebook khỏi tài khoản, với điều kiện sau khi gỡ người dùng vẫn còn cách đăng nhập. Phía Python là `unlink_external_account()` (`src/services/database_service.py` dòng 970, khóa `'unlink'` ở dòng 53). Hiện chưa có màn hình nào trong `src/` gọi hàm này; nó sẵn sàng cho khi bạn thêm nút "Gỡ liên kết".

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Khối mô tả | 1–24 | Ý nghĩa năm mã kết quả, mã lỗi |
| Phần mở đầu | 25–48 | Chốt đúng CSDL |
| Khai báo thủ tục | 50–76 | Tham số, thiết lập, biến |
| Bảng kết quả, kiểm tra đầu vào | 78–97 | `@Result`, chuẩn hóa, 51109 |
| Giao dịch, khóa, đọc tài khoản | 99–126 | Lấy khóa, xem có mật khẩu nội bộ không |
| Xét điều kiện | 128–150 | Bốn lý do từ chối |
| Gỡ liên kết | 151–185 | `DELETE`, tăng `AuthVersion`, chụp hồ sơ |
| Đóng giao dịch, trả kết quả | 187–204 | `COMMIT`, `CATCH`, dòng kết quả |
| Chạy thử, kết thúc | 206–221 | Lệnh mẫu, tắt chốt |

**Tham số vào** (cả ba đều bắt buộc)

| Tham số | Kiểu | Ý nghĩa |
|---|---|---|
| `@UserId` | `VARCHAR(16)` | Tài khoản đang đăng nhập |
| `@Provider` | `NVARCHAR(50)` | `google` hoặc `facebook` |
| `@ProviderUserId` | `NVARCHAR(255)` | Đúng định danh cần gỡ |

**Kết quả trả về.** Luôn một dòng, 20 cột: `result_code` và 19 cột hồ sơ sau khi gỡ. Nếu không phải `UNLINKED` thì 19 cột sau đều là `NULL`.

### Dòng 1–24 — Khối mô tả đầu tệp

```sql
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
```

Năm giá trị `result_code` là kết quả nghiệp vụ bình thường, không phải lỗi; Python vẫn nhận `success = True` với cả năm. Tệp chạy lại an toàn vì chỉ ghi đè định nghĩa thủ tục. Bảng `UserProfiles` cần có vì hồ sơ được ghép vào kết quả trả về.

Từ điển `ERRORS` của Python có sẵn hai mã 51112 (`LINK_NOT_FOUND`) và 51113 (`LAST_LOGIN_METHOD`), nhưng thủ tục này không ném chúng mà trả `NOT_LINKED` và `LAST_LOGIN_METHOD` qua `result_code`. Khi viết giao diện, hãy đọc `result_code`, đừng chờ mã lỗi.

### Dòng 25–48 — Phần mở đầu: chốt đúng CSDL

```sql
-- ◄ Tùy chọn: tự chuyển CSDL bằng USE.
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;    -- ◄ tắt thông báo số dòng
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ CSDL đích; sửa ở đây nếu CSDL của bạn tên khác.
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
-- ◄ Đang chạy qua 99_run_all.sql thì đã có tên CSDL trong SESSION_CONTEXT.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    -- ◄ Lấy tên đó thay cho giá trị ghi cứng.
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
IF DB_NAME() <> @DatabaseName    -- ◄ chọn sai CSDL?
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();    -- ◄ tên CSDL hiện tại, để đưa vào câu báo lỗi
    -- ◄ Báo lỗi đỏ, nêu CSDL đang chọn và CSDL cần chọn.
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;    -- ◄ chặn mọi batch phía sau, không tạo thủ tục nhầm chỗ
END
GO    -- ◄ hết batch kiểm tra
SET ANSI_NULLS ON;    -- ◄ được lưu kèm thủ tục khi tạo
GO
SET QUOTED_IDENTIFIER ON;    -- ◄ được lưu kèm thủ tục khi tạo
GO
```

Đoạn này giống hệt tệp đầu tiên của tài liệu. Giải thích đầy đủ nằm ở mục `docs/database/15_proc_user_delete.sql`, dòng 22–45.

### Dòng 50–76 — Khai báo thủ tục và các biến

```sql
/* Hủy một liên kết Google/Facebook của tài khoản đang đăng nhập.
   Backend phải lấy UserId từ phiên đã xác thực, không tin UserId tùy ý từ client.

   Kết quả nghiệp vụ: cột đầu tiên là result_code:
     UNLINKED          : Đã xóa liên kết và tăng AuthVersion.
     NOT_LINKED        : Liên kết không thuộc người dùng này hoặc đã bị xóa.
     LAST_LOGIN_METHOD : Không thể xóa phương thức đăng nhập cuối cùng.
     USER_NOT_FOUND    : UserId rỗng hoặc tài khoản không tồn tại.
     USER_INACTIVE     : IsActivate = 0.
*/
CREATE OR ALTER PROCEDURE dbo.usp_User_UnlinkExternal    -- ◄ ghi đè định nghĩa cũ nếu đã có
    @UserId VARCHAR(16),    -- ◄ không có giá trị mặc định: bắt buộc truyền
    @Provider NVARCHAR(50),
    @ProviderUserId NVARCHAR(255)    -- ◄ phải nêu đúng định danh, không chỉ tên nhà cung cấp
AS
BEGIN
    -- ◄ bảng kết quả là thứ duy nhất gửi về
    SET NOCOUNT ON; -- Không gửi thông báo số dòng bị ảnh hưởng tới Python.
    -- ◄ đồng thời bảo đảm giao dịch bị hủy khi Python hết giờ chờ
    SET XACT_ABORT ON; -- Lỗi thực thi được xử lý bằng rollback trong CATCH.

    -- Procedure tự quản lý transaction; pyodbc nên gọi bằng autocommit=True.
    IF @@TRANCOUNT <> 0    -- ◄ số giao dịch đang mở trên kết nối này
        -- ◄ Từ chối chạy bên trong giao dịch của nơi gọi.
        THROW 51102, N'Procedure cần kết nối không có transaction bao ngoài.', 1;

    DECLARE @ResultCode NVARCHAR(32) = NULL;    -- ◄ mã kết quả nghiệp vụ
    DECLARE @Id VARCHAR(16) = NULL;    -- ◄ UserId tìm thấy; NULL là không có tài khoản
    DECLARE @IsActivate BIT = NULL;    -- ◄ trạng thái kích hoạt
    DECLARE @HasLocalPassword BIT = 0;    -- ◄ mặc định coi như chưa có mật khẩu
```

### Dòng 78–97 — Bảng kết quả trong biến và kiểm tra đầu vào

```sql
    -- Bảng tạm trong biến chỉ có một dòng khi hủy liên kết thành công.
    DECLARE @Result TABLE (    -- ◄ biến kiểu bảng: dùng như bảng thật nhưng chỉ sống trong lần gọi này
        -- ◄ ba cột từ Users
        UserId VARCHAR(16), UserName NVARCHAR(200), Email NVARCHAR(320),
        -- ◄ ba cột này và Address, AvatarUrl ở dòng dưới lấy từ UserProfiles
        FullName NVARCHAR(200), PhoneNumber NVARCHAR(30), DateOfBirth DATE,
        Address NVARCHAR(500), AvatarUrl NVARCHAR(2048), IsActivate BIT,
        ActivatedAt DATETIME2(7), Privilege NVARCHAR(50), Status NVARCHAR(50),
        CreatedAt DATETIME2(7), UpdatedAt DATETIME2(7), LastLoginAt DATETIME2(7),
        -- ◄ thời điểm tạo/sửa của hồ sơ, khác với của tài khoản
        ProfileCreatedAt DATETIME2(7), ProfileUpdatedAt DATETIME2(7),
        AuthVersion INT, HasLocalPassword BIT    -- ◄ phiên bản xác thực mới, và cờ còn mật khẩu nội bộ hay không
    );

    SET @UserId = NULLIF(LTRIM(RTRIM(@UserId)), '');    -- ◄ cắt khoảng trắng; rỗng thành NULL, sau đó ra USER_NOT_FOUND
    SET @Provider = LOWER(LTRIM(RTRIM(@Provider)));    -- ◄ đưa tên nhà cung cấp về chữ thường

    -- Chỉ chấp nhận hai nhà cung cấp đã được chương trình hỗ trợ.
    -- Kiểm tra chuỗi rỗng nhưng KHÔNG sửa nội dung ProviderUserId.
    IF @Provider IS NULL    -- ◄ NULL phải xét riêng, vì NULL NOT IN (...) không cho kết quả đúng
       OR @Provider NOT IN (N'google', N'facebook')    -- ◄ danh sách nhà cung cấp được hỗ trợ
       OR NULLIF(LTRIM(RTRIM(@ProviderUserId)), N'') IS NULL    -- ◄ NULL, rỗng hoặc toàn khoảng trắng
        -- ◄ Lỗi do gọi sai cách; chưa mở giao dịch nên không cần hủy gì.
        THROW 51109, N'Provider/ProviderUserId không hợp lệ.', 1;
```

Hồ sơ được chép vào `@Result` khi còn giữ khóa, rồi mới trả về sau `COMMIT`. Nếu đọc lại từ `Users` sau `COMMIT`, một phiên khác có thể đã kịp sửa và Python sẽ nhận `AuthVersion` của lần sửa đó.

### Dòng 99–126 — Mở giao dịch, lấy khóa, đọc tài khoản

```sql
    BEGIN TRY    -- ◄ lỗi bên trong nhảy xuống BEGIN CATCH
        BEGIN TRANSACTION;    -- ◄ mở giao dịch

        -- Các procedure ghi dùng cùng tên khóa và lấy khóa trước khi đọc/ghi.
        -- Khóa tự giải phóng khi COMMIT/ROLLBACK; tối đa chờ 10 giây.
        DECLARE @LockResult INT;    -- ◄ mã trả về của lệnh xin khóa
        EXEC @LockResult = sys.sp_getapplock    -- ◄ xin khóa theo tên do ứng dụng đặt
            @Resource = N'UserManagement.Write',    -- ◄ cùng tên với các thủ tục ghi tài khoản khác nên chúng xếp hàng
            @LockMode = N'Exclusive',    -- ◄ mỗi lúc một người giữ
            @LockOwner = N'Transaction',    -- ◄ khóa thuộc về giao dịch, tự nhả khi giao dịch kết thúc
            @LockTimeout = 10000;    -- ◄ mili giây

        IF @LockResult < 0    -- ◄ số âm: hết giờ chờ hoặc không cấp được
            -- ◄ Python báo "Hệ thống đang bận; vui lòng thử lại."
            THROW 51103, N'Không lấy được khóa cập nhật; thử lại có giới hạn.', 1;

        DECLARE @Now DATETIME2(7) = SYSUTCDATETIME();    -- ◄ một mốc giờ UTC cho lần sửa này

        -- Tìm bằng UserId của phiên đăng nhập. Không có nhánh tìm bằng email.
        -- Hash rỗng/khoảng trắng không được coi là có mật khẩu nội bộ.
        -- Backend phải bảo đảm hash đúng định dạng và salt hợp lệ nếu cần.
        SELECT    -- ◄ đọc ba thông tin vào ba biến trong một câu
            @Id = u.UserId,
            @IsActivate = u.IsActivate,
            @HasLocalPassword = CONVERT(BIT, CASE    -- ◄ CASE cho 0 hoặc 1, CONVERT đổi sang BIT
                -- ◄ Mã băm NULL, rỗng hoặc toàn khoảng trắng đều coi là chưa có mật khẩu.
                WHEN NULLIF(LTRIM(RTRIM(u.PasswordHash)), N'') IS NULL
                    THEN 0 ELSE 1 END)
        FROM dbo.Users AS u
        WHERE u.UserId = @UserId;    -- ◄ không thấy dòng nào thì @Id vẫn là NULL
```

Tài khoản tạo bằng Google/Facebook có `PasswordHash` là `NULL` cho tới khi người dùng đặt mật khẩu. Với họ, liên kết ngoài là cách duy nhất để vào, nên cờ `@HasLocalPassword` quyết định có được gỡ hay không.

### Dòng 128–150 — Xét lần lượt bốn lý do từ chối

```sql
        -- Thứ tự ưu tiên: tồn tại -> kích hoạt -> có liên kết -> còn cách đăng nhập.
        IF @Id IS NULL    -- ◄ @UserId rỗng hoặc không tồn tại
            SET @ResultCode = N'USER_NOT_FOUND';
        ELSE IF @IsActivate = 0    -- ◄ chưa kích hoạt hoặc đã bị khóa
            SET @ResultCode = N'USER_INACTIVE';
        ELSE IF NOT EXISTS (    -- ◄ tài khoản này không có đúng liên kết được yêu cầu
            SELECT 1 FROM dbo.UserExternalLogin
            WHERE UserId = @Id AND Provider = @Provider    -- ◄ điều kiện UserId ngăn gỡ liên kết của người khác
              -- ◄ so sánh nhị phân, phân biệt hoa/thường
              AND ProviderUserId = @ProviderUserId COLLATE Latin1_General_100_BIN2
        )
            -- Cũng trả mã này nếu định danh thuộc người khác; không tiết lộ chủ sở hữu.
            SET @ResultCode = N'NOT_LINKED';
        ELSE IF @HasLocalPassword = 0 AND NOT EXISTS (    -- ◄ không có mật khẩu, và câu con bên dưới cũng không tìm thấy gì
            SELECT 1 FROM dbo.UserExternalLogin
            WHERE UserId = @Id
              -- [Giải thích] Còn liên kết NÀO KHÁC ngoài đúng cặp Provider/ProviderUserId đang muốn xóa không?
              AND NOT (    -- ◄ loại chính liên kết sắp gỡ ra khỏi phép tìm
                  Provider = @Provider    -- ◄ cặp Provider + ProviderUserId xác định một liên kết
                  AND ProviderUserId = @ProviderUserId COLLATE Latin1_General_100_BIN2
              )
        )
            -- Không có mật khẩu và không có liên kết khác: từ chối xóa.
            SET @ResultCode = N'LAST_LOGIN_METHOD';    -- ◄ từ chối để người dùng không tự khóa mình ở ngoài
```

Chuỗi `IF ... ELSE IF` dừng ở điều kiện đúng đầu tiên. Ví dụ với một tài khoản đang hoạt động, muốn gỡ Google:

| Mật khẩu nội bộ | Liên kết đang có | Kết quả |
|---|---|---|
| Có | Google | `UNLINKED` |
| Không | Google, Facebook | `UNLINKED` (còn Facebook) |
| Không | Google | `LAST_LOGIN_METHOD` |
| Bất kỳ | Facebook | `NOT_LINKED` |

Khóa chung là điều kiện để quy tắc này đứng vững. Thiếu khóa, hai yêu cầu gỡ Google và gỡ Facebook chạy cùng lúc sẽ đều thấy "vẫn còn cái kia" và cùng xóa.

### Dòng 151–185 — Xóa liên kết, tăng `AuthVersion`, chụp hồ sơ

```sql
        ELSE    -- ◄ đủ điều kiện để gỡ
        BEGIN
            -- Chỉ xóa đúng liên kết được yêu cầu, không xóa Users/UserProfiles.
            DELETE FROM dbo.UserExternalLogin    -- ◄ xóa đúng một dòng liên kết
            WHERE UserId = @Id AND Provider = @Provider    -- ◄ WHERE lặp lại đúng điều kiện đã kiểm tra ở dòng 135–136
              AND ProviderUserId = @ProviderUserId COLLATE Latin1_General_100_BIN2;

            -- Bất thường dữ liệu/luồng ghi: không được báo thành công giả.
            IF @@ROWCOUNT <> 1    -- ◄ @@ROWCOUNT: số dòng mà lệnh NGAY TRƯỚC vừa tác động
                -- ◄ Nhảy xuống CATCH, giao dịch bị hủy.
                THROW 51118, N'Số liên kết bị xóa không đúng dự kiến.', 1;

            -- Thay đổi bảo mật: tăng phiên bản để backend loại bỏ phiên cũ.
            -- Không thay IsActivate, Status, mật khẩu hoặc LastLoginAt.
            UPDATE dbo.Users    -- ◄ sửa tài khoản
            -- ◄ phiên cũ mang số AuthVersion cũ nên hết hiệu lực
            SET UpdatedAt = @Now, AuthVersion = AuthVersion + 1
            WHERE UserId = @Id;

            IF @@ROWCOUNT <> 1    -- ◄ phải kiểm tra ngay, vì lệnh kế tiếp sẽ ghi đè @@ROWCOUNT
                -- ◄ Hủy luôn cả lệnh DELETE ở trên.
                THROW 51118, N'Số tài khoản được cập nhật không đúng dự kiến.', 1;

            -- Chụp thông tin trong transaction, tránh đọc AuthVersion của lần ghi khác.
            -- Không trả PasswordHash hoặc PasswordSalt về giao diện.
            INSERT INTO @Result    -- ◄ không liệt kê cột: khớp với @Result theo VỊ TRÍ
            SELECT
                u.UserId, u.UserName, u.Email,    -- ◄ 19 biểu thức, đúng thứ tự 19 cột của @Result
                p.FullName, p.PhoneNumber, p.DateOfBirth, p.Address, p.AvatarUrl,
                u.IsActivate, u.ActivatedAt, u.Privilege, u.Status,
                u.CreatedAt, u.UpdatedAt, u.LastLoginAt,
                -- ◄ p là hồ sơ, u là tài khoản; hai cặp CreatedAt/UpdatedAt khác nhau
                p.CreatedAt, p.UpdatedAt, u.AuthVersion, @HasLocalPassword
            FROM dbo.Users AS u
            -- ◄ LEFT JOIN: chưa có hồ sơ vẫn ra một dòng, cột hồ sơ là NULL
            LEFT JOIN dbo.UserProfiles AS p ON p.UserId = u.UserId
            WHERE u.UserId = @Id;

            SET @ResultCode = N'UNLINKED';    -- ◄ chỉ đặt mã thành công khi mọi bước đã xong
        END;
```

**Mã 51118** là lưới an toàn. Các điều kiện vừa được kiểm tra trong cùng giao dịch nên bình thường luôn có đúng một dòng bị tác động. Nó chỉ xảy ra khi có người sửa thẳng bảng, không qua khóa chung, đúng khoảnh khắc đó. Khi ấy Python trả "Dữ liệu vừa bị thay đổi ở nơi khác; hãy tải lại rồi thử lại." (`database_service.py` dòng 83).

### Dòng 187–204 — Đóng giao dịch và trả đúng một dòng

```sql
        -- Kết quả từ chối cũng đi qua COMMIT để giải phóng khóa;
        -- các nhánh từ chối ở trên không sửa dữ liệu.
        COMMIT TRANSACTION;    -- ◄ nhả khóa; lưu thay đổi nếu có
    END TRY
    BEGIN CATCH    -- ◄ mọi lỗi trong TRY tới đây
        IF XACT_STATE() <> 0    -- ◄ còn giao dịch đang mở
            ROLLBACK TRANSACTION;    -- ◄ khôi phục liên kết vừa xóa, nhả khóa
        -- ◄ lỗi gốc tới Python với đúng mã
        THROW; -- Giữ nguyên lỗi gốc. Không biến lỗi database thành mã thành công.
    END CATCH;

    -- VALUES luôn tạo một dòng; LEFT JOIN giữ dòng đó ngay cả khi @Result rỗng.
    -- Python: rows[0][0] là result_code; rows[0][1] là UserId.
    -- Đây là cột của result set, KHÔNG phải tham số OUTPUT hay RETURN integer.
    SELECT code.result_code, detail.*    -- ◄ detail.* là toàn bộ 19 cột của @Result
    FROM (VALUES (@ResultCode)) AS code(result_code)    -- ◄ VALUES dựng ngay một bảng một dòng, một cột tên result_code
    LEFT JOIN @Result AS detail ON 1 = 1;    -- ◄ ON 1 = 1 luôn đúng: ghép với mọi dòng của @Result
END;
GO    -- ◄ gửi batch chứa CREATE PROCEDURE
```

Nếu viết `SELECT @ResultCode, * FROM @Result`, các trường hợp bị từ chối (khi `@Result` rỗng) sẽ không trả dòng nào và Python mất luôn mã kết quả. Đặt mã ở vế trái của `LEFT JOIN` bảo đảm luôn có một dòng.

### Dòng 206–221 — Lệnh chạy thử và tắt chốt an toàn

```sql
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
SET NOEXEC OFF;    -- ◄ bỏ chốt NOEXEC; lệnh SET này vẫn có tác dụng cả khi NOEXEC đang bật
GO    -- ◄ gửi batch cuối cùng
```

Khi thử, hãy dùng tài khoản còn mật khẩu hoặc còn liên kết khác; nếu không bạn sẽ nhận `LAST_LOGIN_METHOD`.

**Tóm tắt luồng chạy**
- `unlink_external_account()` kiểm tra nhà cung cấp và `UserId`, rồi gọi thủ tục.
- Thủ tục kiểm tra đầu vào, mở giao dịch, lấy khóa chung.
- Xét theo thứ tự: tồn tại, kích hoạt, có đúng liên kết, còn cách đăng nhập khác.
- Đủ điều kiện: xóa liên kết, tăng `AuthVersion`, chép hồ sơ vào `@Result`.
- `COMMIT`, rồi trả một dòng có `result_code` ở cột đầu.

**Lưu ý khi sửa tệp này**
- Thêm hoặc đổi thứ tự cột trong `@Result` thì phải sửa danh sách `SELECT` ở dòng 174–179 cho khớp vị trí. Hai cột cùng kiểu bị đổi chỗ sẽ không gây lỗi nào, chỉ ra dữ liệu sai.
- Đừng chèn lệnh nào giữa `DELETE`/`UPDATE` và `IF @@ROWCOUNT` theo sau nó.
- Sau khi gỡ thành công, phiên hiện tại của người dùng cũng hết hiệu lực; giao diện cần cấp phiên mới hoặc yêu cầu đăng nhập lại.

---

## `docs/database/18_proc_user_activate.sql`

**Vai trò.** Tạo thủ tục `dbo.usp_User_Activate`, chuyển `IsActivate` từ 0 sang 1 để tài khoản được phép đăng nhập. Phía Python là `activate_user(activate=True)` (`src/services/database_service.py` dòng 745, khóa `'activate'` ở dòng 54); với `activate=False` cùng hàm đó gọi `usp_User_Deactivate`. Trang chủ quản trị gọi ở hai chỗ trong `src/gui/home_window.py`: dòng 1131 (nút kích hoạt/khóa) và dòng 1015 (tạo tài khoản kèm kích hoạt ngay).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Khối mô tả | 1–19 | Mục đích, phụ thuộc, mã lỗi |
| Phần mở đầu | 20–43 | Chốt đúng CSDL |
| Khai báo thủ tục | 45–59 | Tham số, thiết lập, bảng kết quả |
| Khóa và tìm tài khoản | 60–87 | Từ `UserId`/email ra `@Id` |
| Kích hoạt, trả kết quả | 88–108 | `UPDATE`, chụp hồ sơ, đóng giao dịch |
| Chạy thử, kết thúc | 110–121 | Lệnh mẫu, tắt chốt |

**Tham số vào**

| Tham số | Kiểu | Ý nghĩa |
|---|---|---|
| `@UserId` | `VARCHAR(16)`, mặc định `NULL` | Được ưu tiên nếu có |
| `@Email` | `NVARCHAR(320)`, mặc định `NULL` | Chỉ dùng khi không có `@UserId` |

**Kết quả trả về.** Một dòng hồ sơ đầy đủ, 19 cột: `UserId`, `UserName`, `Email`, `FullName`, `PhoneNumber`, `DateOfBirth`, `Address`, `AvatarUrl`, `IsActivate`, `ActivatedAt`, `Privilege`, `Status`, `CreatedAt`, `UpdatedAt`, `LastLoginAt`, `ProfileCreatedAt`, `ProfileUpdatedAt`, `AuthVersion`, `HasLocalPassword`.

### Dòng 1–19 — Khối mô tả đầu tệp

```sql
/* =============================================================================
   Tệp        : 18_proc_user_activate.sql
   Đối tượng  : dbo.usp_User_Activate (STORED PROCEDURE) - README cũ mục 2.6 mục 9
   Mục đích   : Kích hoạt tài khoản (IsActivate = 1, giữ ActivatedAt lần đầu, tăng AuthVersion).
   Tài khoản đã kích hoạt rồi thì không đổi gì, vẫn trả thông tin.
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
```

Chạy tệp này chỉ tạo hoặc cập nhật thủ tục, không kích hoạt ai. Gọi thủ tục nhiều lần cho cùng một tài khoản cũng an toàn: từ lần thứ hai trở đi không có gì thay đổi. Cụm "liên kết hỏng" ở mã 51100 là câu mô tả dùng chung cho cả bộ script, không áp dụng ở đây.

### Dòng 20–43 — Phần mở đầu: chốt đúng CSDL

```sql
-- ◄ Tùy chọn: tự chuyển CSDL bằng USE.
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;    -- ◄ tắt thông báo số dòng
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ CSDL đích; sửa ở đây nếu CSDL của bạn tên khác.
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
-- ◄ Đang chạy qua 99_run_all.sql thì đã có tên CSDL trong SESSION_CONTEXT.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    -- ◄ Lấy tên đó thay cho giá trị ghi cứng.
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
IF DB_NAME() <> @DatabaseName    -- ◄ chọn sai CSDL?
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();    -- ◄ tên CSDL hiện tại, để đưa vào câu báo lỗi
    -- ◄ Báo lỗi đỏ, nêu CSDL đang chọn và CSDL cần chọn.
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;    -- ◄ chặn mọi batch phía sau, không tạo thủ tục nhầm chỗ
END
GO    -- ◄ hết batch kiểm tra
SET ANSI_NULLS ON;    -- ◄ được lưu kèm thủ tục khi tạo
GO
SET QUOTED_IDENTIFIER ON;    -- ◄ được lưu kèm thủ tục khi tạo
GO
```

Đoạn này giống hệt tệp đầu tiên của tài liệu. Giải thích đầy đủ nằm ở mục `docs/database/15_proc_user_delete.sql`, dòng 22–45.

### Dòng 45–59 — Khai báo thủ tục và bảng kết quả

```sql
CREATE OR ALTER PROCEDURE dbo.usp_User_Activate    -- ◄ ghi đè định nghĩa cũ nếu đã có
    @UserId VARCHAR(16)=NULL, @Email NVARCHAR(320)=NULL    -- ◄ hai cách chỉ tài khoản, đều tùy chọn
AS
BEGIN
    SET NOCOUNT ON;    -- ◄ không gửi thông báo số dòng, để pyodbc chỉ nhận bảng kết quả
    SET XACT_ABORT ON;    -- ◄ lỗi khi chạy (hoặc Python hết giờ chờ) thì hủy trọn giao dịch
    -- ◄ Từ chối chạy bên trong giao dịch của nơi gọi: thủ tục phải tự mở và tự đóng giao dịch của mình.
    IF @@TRANCOUNT<>0 THROW 51102,N'Procedure cần kết nối không có transaction bao ngoài.',1;
    DECLARE @Result TABLE (    -- ◄ biến kiểu bảng: chứa dòng hồ sơ sẽ trả về cho Python
        -- ◄ 19 cột, đúng thứ tự mà lệnh INSERT bên dưới ghi vào; ba cột này lấy từ Users
        UserId VARCHAR(16),UserName NVARCHAR(200),Email NVARCHAR(320),
        -- ◄ ba cột này và hai cột đầu dòng dưới lấy từ UserProfiles
        FullName NVARCHAR(200),PhoneNumber NVARCHAR(30),DateOfBirth DATE,
        Address NVARCHAR(500),AvatarUrl NVARCHAR(2048),IsActivate BIT,
        ActivatedAt DATETIME2(7),Privilege NVARCHAR(50),Status NVARCHAR(50),
        CreatedAt DATETIME2(7),UpdatedAt DATETIME2(7),LastLoginAt DATETIME2(7),
        -- ◄ thời điểm tạo/sửa của HỒ SƠ, khác CreatedAt/UpdatedAt của tài khoản
        ProfileCreatedAt DATETIME2(7),ProfileUpdatedAt DATETIME2(7),
        AuthVersion INT,HasLocalPassword BIT);    -- ◄ phiên bản xác thực, và cờ "có mật khẩu nội bộ hay không"
```

`@Result` chỉ sống trong một lần gọi. Hồ sơ được chép vào đây khi còn giữ khóa, sau đó mới trả về, để `AuthVersion` gửi cho Python đúng là của lần sửa này.

### Dòng 60–87 — Mở giao dịch, lấy khóa, tìm tài khoản

```sql
    BEGIN TRY    -- ◄ lỗi bên trong khối này nhảy thẳng xuống BEGIN CATCH
        BEGIN TRANSACTION;    -- ◄ từ đây tới COMMIT: hoặc lưu hết, hoặc không lưu gì
        DECLARE @LockResult INT;    -- ◄ nhận mã trả về của sp_getapplock
        -- ◄ Xin khóa mang tên UserManagement.Write, dùng chung cho mọi thủ tục ghi tài khoản.
        EXEC @LockResult=sys.sp_getapplock @Resource=N'UserManagement.Write',
            -- ◄ Khóa độc quyền, tự nhả khi giao dịch kết thúc, chờ tối đa 10.000 ms.
            @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;
        -- ◄ Số âm là không lấy được khóa: báo "hệ thống đang bận".
        IF @LockResult<0 THROW 51103,N'Không lấy được khóa cập nhật; thử lại có giới hạn.',1;
        DECLARE @Now DATETIME2(7)=SYSUTCDATETIME();    -- ◄ một mốc giờ UTC dùng chung cho mọi cột thời gian
        -- Xác định tài khoản ngay trong procedure, không gọi hàm phụ.
        -- Chuỗi rỗng coi là không truyền. Nếu có cả ID/email thì ID ưu tiên.
        SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),'');    -- ◄ cắt khoảng trắng; chuỗi rỗng thành NULL (coi như không truyền)
        SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');    -- ◄ Email còn đổi sang chữ thường để so khớp.
        DECLARE @Id VARCHAR(16)=NULL;    -- ◄ UserId thật sự tìm thấy trong bảng; NULL là chưa thấy
    DECLARE @EmailMatches BIGINT=0;    -- ◄ số tài khoản khớp email
        IF @UserId IS NOT NULL    -- ◄ ưu tiên UserId
        BEGIN
            -- ◄ Không có dòng nào khớp thì @Id giữ nguyên NULL.
            SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
        END
        ELSE IF @Email IS NOT NULL    -- ◄ chỉ dùng email khi không truyền UserId
        BEGIN
            -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
            -- ◄ Vừa lấy một UserId, vừa đếm số dòng khớp trong cùng một lần đọc.
            SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
            FROM dbo.Users AS u
            -- ◄ Chuẩn hóa cả email trong bảng rồi so sánh: bỏ qua hoa/thường, phân biệt dấu.
            WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS;
            IF @EmailMatches>1    -- ◄ hai tài khoản trở lên khớp: không đoán
                -- ◄ Dừng lại, yêu cầu gọi bằng UserId.
                THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
        END
        -- ID không tồn tại không được chuyển sang tìm một email khác.
        -- ◄ Không tìm thấy, hoặc cả UserId lẫn email đều trống.
        IF @Id IS NULL THROW 51100,N'Không tìm thấy tài khoản hoặc thiếu UserId/Email.',1;
```

`sp_getapplock` tạo khóa theo tên do ứng dụng đặt. Mọi thủ tục ghi tài khoản cùng xin tên `UserManagement.Write` nên chạy lần lượt từng cái một.

`MIN(u.UserId)` luôn trả một dòng, kể cả khi không email nào khớp (lúc đó là `NULL`, dẫn tới 51100). Nếu `@UserId` được truyền nhưng không tồn tại, thủ tục báo lỗi luôn và không thử sang email.

### Dòng 88–108 — Kích hoạt, chụp hồ sơ và đóng giao dịch

```sql
        -- ◄ COALESCE lấy giá trị đầu tiên khác NULL: giữ ngày kích hoạt lần đầu nếu đã có.
        UPDATE dbo.Users SET IsActivate=1,ActivatedAt=COALESCE(ActivatedAt,@Now),
            UpdatedAt=@Now,AuthVersion=AuthVersion+1    -- ◄ AuthVersion tăng: phiên và OTP cấp trước đó hết hiệu lực
        WHERE UserId=@Id AND IsActivate=0;    -- ◄ đã kích hoạt rồi thì không khớp dòng nào, không đổi gì
        -- Chụp kết quả trước COMMIT để không trả AuthVersion của thay đổi khác.
        -- ◄ Chép hồ sơ SAU khi sửa vào @Result. INSERT không liệt kê cột nên khớp theo VỊ TRÍ, không theo tên.
        INSERT @Result SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
               -- ◄ Tiếp các cột hồ sơ và cột trạng thái tài khoản.
               p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
               -- ◄ AS đặt tên khác cho cột, vì Users và UserProfiles đều có CreatedAt/UpdatedAt.
               u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
               -- ◄ AuthVersion ở đây là giá trị sau thay đổi
               p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
               -- ◄ Chỉ trả cờ 1/0 "có mật khẩu"; không bao giờ trả bản thân mã băm.
               CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword
        FROM dbo.Users AS u
        LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId    -- ◄ LEFT JOIN: tài khoản chưa có hồ sơ vẫn ra một dòng, cột hồ sơ là NULL.
        WHERE u.UserId=@Id;    -- ◄ đúng tài khoản đã xác định ở trên
        COMMIT;    -- ◄ lưu thay đổi và nhả khóa
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK;    -- ◄ còn giao dịch dở thì hủy, đồng thời nhả khóa
        -- ◄ Ném lại nguyên lỗi ban đầu cho Python.
        THROW; -- Giữ mã lỗi gốc để backend xử lý đúng nguyên nhân.
    END CATCH;
    SELECT * FROM @Result;    -- ◄ trả một dòng, 19 cột
END;    -- ◄ hết thân thủ tục
GO    -- ◄ gửi batch chứa CREATE PROCEDURE
```

Điều kiện `IsActivate=0` ở dòng 90 làm cho thủ tục "gọi lại không sao": quản trị viên bấm hai lần thì lần sau không tăng `AuthVersion`, người dùng đang làm việc không bị mất phiên. Kết quả vẫn là hồ sơ đầy đủ, nên từ phía Python không phân biệt được "vừa kích hoạt" với "đã kích hoạt từ trước".

`ActivatedAt` được giữ lại khi khóa tài khoản. Nhờ đó danh sách ở trang chủ phân biệt được "Chờ kích hoạt" (chưa từng có `ActivatedAt`) với "Đã khóa" (đã có).

### Dòng 110–121 — Lệnh chạy thử và tắt chốt an toàn

```sql
/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
DECLARE @MauEmail NVARCHAR(320) = N'quan@example.com';

EXEC dbo.usp_User_Activate @Email=@MauEmail;
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;    -- ◄ bỏ chốt NOEXEC; lệnh SET này vẫn có tác dụng cả khi NOEXEC đang bật
GO    -- ◄ gửi batch cuối cùng
```

**Tóm tắt luồng chạy**
- Quản trị viên chọn tài khoản và xác nhận; `activate_user()` gọi thủ tục với `UserId`.
- Thủ tục mở giao dịch, lấy khóa chung, xác định `@Id` (51100 hoặc 51117 nếu không được).
- Nếu đang là 0: đặt `IsActivate = 1`, ghi `ActivatedAt` lần đầu, tăng `AuthVersion`.
- Chụp hồ sơ vào `@Result`, `COMMIT`, trả một dòng.

**Lưu ý khi sửa tệp này**
- Bỏ điều kiện `AND IsActivate=0` sẽ khiến mỗi lần bấm "kích hoạt" lại đẩy người dùng ra khỏi phiên.
- Phần tìm tài khoản (dòng 67–87) được chép giống nhau ở tệp 18, 19, 20 và 24, cùng logic với tệp 15. Sửa quy tắc so email thì sửa ở mọi tệp.

---

## `docs/database/19_proc_user_set_status.sql`

**Vai trò.** Tạo thủ tục `dbo.usp_User_SetStatus`, ghi một nhãn tự do vào cột `Status` (ví dụ "Khách VIP"). Nhãn này không ảnh hưởng tới việc đăng nhập. Phía Python là `set_user_status()` (`src/services/database_service.py` dòng 755, khóa `'status'` ở dòng 56). Hiện chưa có màn hình nào trong `src/` gọi hàm này.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Khối mô tả | 1–19 | Mục đích, phụ thuộc, mã lỗi |
| Phần mở đầu | 20–43 | Chốt đúng CSDL |
| Khai báo thủ tục | 45–59 | Tham số, thiết lập, bảng kết quả |
| Khóa và tìm tài khoản | 60–87 | Từ `UserId`/email ra `@Id` |
| Ghi nhãn, trả kết quả | 88–108 | `UPDATE`, chụp hồ sơ, đóng giao dịch |
| Chạy thử, kết thúc | 110–123 | Lệnh mẫu, tắt chốt |

**Tham số vào**

| Tham số | Kiểu | Ý nghĩa |
|---|---|---|
| `@Status` | `NVARCHAR(50)`, bắt buộc truyền | Nhãn mới; `NULL` hoặc rỗng là xóa nhãn |
| `@UserId` | `VARCHAR(16)`, mặc định `NULL` | Được ưu tiên nếu có |
| `@Email` | `NVARCHAR(320)`, mặc định `NULL` | Chỉ dùng khi không có `@UserId` |

**Kết quả trả về.** Một dòng hồ sơ đầy đủ, 19 cột: `UserId`, `UserName`, `Email`, `FullName`, `PhoneNumber`, `DateOfBirth`, `Address`, `AvatarUrl`, `IsActivate`, `ActivatedAt`, `Privilege`, `Status`, `CreatedAt`, `UpdatedAt`, `LastLoginAt`, `ProfileCreatedAt`, `ProfileUpdatedAt`, `AuthVersion`, `HasLocalPassword`.

### Dòng 1–19 — Khối mô tả đầu tệp

```sql
/* =============================================================================
   Tệp        : 19_proc_user_set_status.sql
   Đối tượng  : dbo.usp_User_SetStatus (STORED PROCEDURE) - README cũ mục 2.6 mục 10
   Mục đích   : Sửa thông tin phụ Status (vd: 'Khách VIP', 'Khách mới'). KHÔNG đổi IsActivate/
   ActivatedAt/AuthVersion; KHÔNG khóa/mở tài khoản. Status rỗng -> NULL.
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
```

Tên `Status` dễ gây hiểu nhầm. Trạng thái được phép đăng nhập là `IsActivate`; muốn khóa hay mở tài khoản thì dùng `usp_User_Deactivate` và `usp_User_Activate`. Đặt `Status = N'Đã khóa'` không khóa được ai.

Tệp chạy lại an toàn: chỉ ghi đè định nghĩa thủ tục.

### Dòng 20–43 — Phần mở đầu: chốt đúng CSDL

```sql
-- ◄ Tùy chọn: tự chuyển CSDL bằng USE.
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;    -- ◄ tắt thông báo số dòng
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ CSDL đích; sửa ở đây nếu CSDL của bạn tên khác.
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
-- ◄ Đang chạy qua 99_run_all.sql thì đã có tên CSDL trong SESSION_CONTEXT.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    -- ◄ Lấy tên đó thay cho giá trị ghi cứng.
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
IF DB_NAME() <> @DatabaseName    -- ◄ chọn sai CSDL?
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();    -- ◄ tên CSDL hiện tại, để đưa vào câu báo lỗi
    -- ◄ Báo lỗi đỏ, nêu CSDL đang chọn và CSDL cần chọn.
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;    -- ◄ chặn mọi batch phía sau, không tạo thủ tục nhầm chỗ
END
GO    -- ◄ hết batch kiểm tra
SET ANSI_NULLS ON;    -- ◄ được lưu kèm thủ tục khi tạo
GO
SET QUOTED_IDENTIFIER ON;    -- ◄ được lưu kèm thủ tục khi tạo
GO
```

Đoạn này giống hệt tệp đầu tiên của tài liệu. Giải thích đầy đủ nằm ở mục `docs/database/15_proc_user_delete.sql`, dòng 22–45.

### Dòng 45–59 — Khai báo thủ tục và bảng kết quả

```sql
CREATE OR ALTER PROCEDURE dbo.usp_User_SetStatus    -- ◄ ghi đè định nghĩa cũ nếu đã có
    -- ◄ @Status không có mặc định: thiếu nó là SQL Server báo lỗi ngay khi gọi
    @Status NVARCHAR(50), @UserId VARCHAR(16)=NULL, @Email NVARCHAR(320)=NULL
AS
BEGIN
    SET NOCOUNT ON;    -- ◄ không gửi thông báo số dòng, để pyodbc chỉ nhận bảng kết quả
    SET XACT_ABORT ON;    -- ◄ lỗi khi chạy (hoặc Python hết giờ chờ) thì hủy trọn giao dịch
    -- ◄ Từ chối chạy bên trong giao dịch của nơi gọi: thủ tục phải tự mở và tự đóng giao dịch của mình.
    IF @@TRANCOUNT<>0 THROW 51102,N'Procedure cần kết nối không có transaction bao ngoài.',1;
    DECLARE @Result TABLE (    -- ◄ biến kiểu bảng: chứa dòng hồ sơ sẽ trả về cho Python
        -- ◄ 19 cột, đúng thứ tự mà lệnh INSERT bên dưới ghi vào; ba cột này lấy từ Users
        UserId VARCHAR(16),UserName NVARCHAR(200),Email NVARCHAR(320),
        -- ◄ ba cột này và hai cột đầu dòng dưới lấy từ UserProfiles
        FullName NVARCHAR(200),PhoneNumber NVARCHAR(30),DateOfBirth DATE,
        Address NVARCHAR(500),AvatarUrl NVARCHAR(2048),IsActivate BIT,
        ActivatedAt DATETIME2(7),Privilege NVARCHAR(50),Status NVARCHAR(50),
        CreatedAt DATETIME2(7),UpdatedAt DATETIME2(7),LastLoginAt DATETIME2(7),
        -- ◄ thời điểm tạo/sửa của HỒ SƠ, khác CreatedAt/UpdatedAt của tài khoản
        ProfileCreatedAt DATETIME2(7),ProfileUpdatedAt DATETIME2(7),
        AuthVersion INT,HasLocalPassword BIT);    -- ◄ phiên bản xác thực, và cờ "có mật khẩu nội bộ hay không"
```

`@Status` bắt buộc phải có mặt trong lời gọi nhưng được phép mang giá trị `NULL`. Cách này buộc người gọi nói rõ ý định: quên tham số thì báo lỗi, chứ không vô tình xóa mất nhãn.

### Dòng 60–87 — Mở giao dịch, lấy khóa, tìm tài khoản

```sql
    BEGIN TRY    -- ◄ lỗi bên trong khối này nhảy thẳng xuống BEGIN CATCH
        BEGIN TRANSACTION;    -- ◄ từ đây tới COMMIT: hoặc lưu hết, hoặc không lưu gì
        DECLARE @LockResult INT;    -- ◄ nhận mã trả về của sp_getapplock
        -- ◄ Xin khóa mang tên UserManagement.Write, dùng chung cho mọi thủ tục ghi tài khoản.
        EXEC @LockResult=sys.sp_getapplock @Resource=N'UserManagement.Write',
            -- ◄ Khóa độc quyền, tự nhả khi giao dịch kết thúc, chờ tối đa 10.000 ms.
            @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;
        -- ◄ Số âm là không lấy được khóa: báo "hệ thống đang bận".
        IF @LockResult<0 THROW 51103,N'Không lấy được khóa cập nhật; thử lại có giới hạn.',1;
        DECLARE @Now DATETIME2(7)=SYSUTCDATETIME();    -- ◄ một mốc giờ UTC dùng chung cho mọi cột thời gian
        -- Xác định tài khoản ngay trong procedure, không gọi hàm phụ.
        -- Chuỗi rỗng coi là không truyền. Nếu có cả ID/email thì ID ưu tiên.
        SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),'');    -- ◄ cắt khoảng trắng; chuỗi rỗng thành NULL (coi như không truyền)
        SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');    -- ◄ Email còn đổi sang chữ thường để so khớp.
        DECLARE @Id VARCHAR(16)=NULL;    -- ◄ UserId thật sự tìm thấy trong bảng; NULL là chưa thấy
    DECLARE @EmailMatches BIGINT=0;    -- ◄ số tài khoản khớp email
        IF @UserId IS NOT NULL    -- ◄ ưu tiên UserId
        BEGIN
            -- ◄ Không có dòng nào khớp thì @Id giữ nguyên NULL.
            SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
        END
        ELSE IF @Email IS NOT NULL    -- ◄ chỉ dùng email khi không truyền UserId
        BEGIN
            -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
            -- ◄ Vừa lấy một UserId, vừa đếm số dòng khớp trong cùng một lần đọc.
            SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
            FROM dbo.Users AS u
            -- ◄ Chuẩn hóa cả email trong bảng rồi so sánh: bỏ qua hoa/thường, phân biệt dấu.
            WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS;
            IF @EmailMatches>1    -- ◄ hai tài khoản trở lên khớp: không đoán
                -- ◄ Dừng lại, yêu cầu gọi bằng UserId.
                THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
        END
        -- ID không tồn tại không được chuyển sang tìm một email khác.
        -- ◄ Không tìm thấy, hoặc cả UserId lẫn email đều trống.
        IF @Id IS NULL THROW 51100,N'Không tìm thấy tài khoản hoặc thiếu UserId/Email.',1;
```

`sp_getapplock` tạo khóa theo tên do ứng dụng đặt. Mọi thủ tục ghi tài khoản cùng xin tên `UserManagement.Write` nên chạy lần lượt từng cái một.

Đổi nhãn không động tới xác thực nhưng vẫn lấy khóa chung, để hồ sơ trả về ở cuối không lẫn thay đổi đang dở của thủ tục khác.

### Dòng 88–108 — Ghi nhãn, chụp hồ sơ và đóng giao dịch

```sql
        -- Chuyển chuỗi rỗng thành NULL. Status không tham gia xác thực.
        SET @Status=NULLIF(LTRIM(RTRIM(@Status)),N'');    -- ◄ cắt khoảng trắng; nhãn rỗng thành NULL
        -- ◄ Chỉ đổi nhãn và thời điểm sửa; không đụng IsActivate hay AuthVersion.
        UPDATE dbo.Users SET Status=@Status,UpdatedAt=@Now WHERE UserId=@Id;
        -- Chụp kết quả trước COMMIT để không trả AuthVersion của thay đổi khác.
        -- ◄ Chép hồ sơ SAU khi sửa vào @Result. INSERT không liệt kê cột nên khớp theo VỊ TRÍ, không theo tên.
        INSERT @Result SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
               -- ◄ Tiếp các cột hồ sơ và cột trạng thái tài khoản.
               p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
               -- ◄ AS đặt tên khác cho cột, vì Users và UserProfiles đều có CreatedAt/UpdatedAt.
               u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
               -- ◄ AuthVersion ở đây là giá trị sau thay đổi
               p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
               -- ◄ Chỉ trả cờ 1/0 "có mật khẩu"; không bao giờ trả bản thân mã băm.
               CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword
        FROM dbo.Users AS u
        LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId    -- ◄ LEFT JOIN: tài khoản chưa có hồ sơ vẫn ra một dòng, cột hồ sơ là NULL.
        WHERE u.UserId=@Id;    -- ◄ đúng tài khoản đã xác định ở trên
        COMMIT;    -- ◄ lưu thay đổi và nhả khóa
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK;    -- ◄ còn giao dịch dở thì hủy, đồng thời nhả khóa
        -- ◄ Ném lại nguyên lỗi ban đầu cho Python.
        THROW; -- Giữ mã lỗi gốc để backend xử lý đúng nguyên nhân.
    END CATCH;
    SELECT * FROM @Result;    -- ◄ trả một dòng, 19 cột
END;    -- ◄ hết thân thủ tục
GO    -- ◄ gửi batch chứa CREATE PROCEDURE
```

Vì không tăng `AuthVersion`, người dùng đang đăng nhập không bị gián đoạn khi nhãn thay đổi. `UpdatedAt` luôn được ghi mới, kể cả khi nhãn mới giống nhãn cũ.

### Dòng 110–123 — Lệnh chạy thử và tắt chốt an toàn

```sql
/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
DECLARE @MauEmail  NVARCHAR(320) = N'quan@example.com';
DECLARE @MauStatus NVARCHAR(50)  = N'Khách VIP';

EXEC dbo.usp_User_SetStatus @Email=@MauEmail,@Status=@MauStatus;
EXEC dbo.usp_User_SetStatus @Email=@MauEmail,@Status=NULL;   -- xóa Status
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;    -- ◄ bỏ chốt NOEXEC; lệnh SET này vẫn có tác dụng cả khi NOEXEC đang bật
GO    -- ◄ gửi batch cuối cùng
```

Hai lệnh `EXEC` mẫu minh họa đặt nhãn rồi xóa nhãn. Chuỗi tiếng Việt cần tiền tố `N`; viết `'Khách VIP'` không có `N` có thể mất dấu.

**Tóm tắt luồng chạy**
- `set_user_status()` kiểm tra nhãn dài tối đa 50 ký tự, đổi chuỗi rỗng thành `None`, rồi gọi thủ tục.
- Thủ tục mở giao dịch, lấy khóa chung, xác định `@Id`.
- Ghi `Status` và `UpdatedAt`, chụp hồ sơ, `COMMIT`, trả một dòng.

**Lưu ý khi sửa tệp này**
- CSDL không giới hạn các giá trị của `Status`. Muốn một danh sách cố định thì thêm kiểm tra ở đây hoặc ràng buộc `CHECK` trên bảng.
- Đừng dùng `Status` để quyết định quyền truy cập ở nơi khác trong mã.

---

## `docs/database/20_proc_user_change_email.sql`

**Vai trò.** Tạo thủ tục `dbo.usp_User_ChangeEmail`, thay email chính của tài khoản sau khi email mới đã được xác minh. Phía Python là `change_email_user()` (`src/services/database_service.py` dòng 762, khóa `'email'` ở dòng 57). Hiện chưa có màn hình nào trong `src/` gọi hàm này.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Khối mô tả | 1–23 | Mục đích, phụ thuộc, mã lỗi |
| Phần mở đầu | 24–47 | Chốt đúng CSDL |
| Khai báo thủ tục | 49–63 | Tham số, thiết lập, bảng kết quả |
| Khóa và tìm tài khoản | 64–91 | Từ `UserId`/email hiện tại ra `@Id` |
| Kiểm tra và đổi email | 92–99 | 51104, 51105, 51106, hai lệnh `UPDATE` |
| Trả kết quả | 100–117 | Chụp hồ sơ, đóng giao dịch |
| Chạy thử, kết thúc | 119–132 | Lệnh mẫu, tắt chốt |

**Tham số vào**

| Tham số | Kiểu | Ý nghĩa |
|---|---|---|
| `@NewEmail` | `NVARCHAR(320)`, bắt buộc | Email mới, đã xác minh quyền sở hữu |
| `@UserId` | `VARCHAR(16)`, mặc định `NULL` | Được ưu tiên nếu có |
| `@Email` | `NVARCHAR(320)`, mặc định `NULL` | Email HIỆN TẠI, chỉ dùng khi không có `@UserId` |

**Kết quả trả về.** Một dòng hồ sơ đầy đủ, 19 cột: `UserId`, `UserName`, `Email`, `FullName`, `PhoneNumber`, `DateOfBirth`, `Address`, `AvatarUrl`, `IsActivate`, `ActivatedAt`, `Privilege`, `Status`, `CreatedAt`, `UpdatedAt`, `LastLoginAt`, `ProfileCreatedAt`, `ProfileUpdatedAt`, `AuthVersion`, `HasLocalPassword`. Cột `Email` đã là email mới.

### Dòng 1–23 — Khối mô tả đầu tệp

```sql
/* =============================================================================
   Tệp        : 20_proc_user_change_email.sql
   Đối tượng  : dbo.usp_User_ChangeEmail (STORED PROCEDURE) - README cũ mục 2.6 mục 11
   Mục đích   : Đổi email chính SAU KHI đã xác minh email mới (tăng AuthVersion). Đồng bộ cột
   UserExternalLogin.UserEmail; KHÔNG đổi ProviderEmail (dữ liệu của Google/Facebook).
   Không gộp với tài khoản khác đã dùng email mới.
   Khi nào chạy: sau khi đã tạo các bảng; chạy lại mỗi khi cần cập nhật procedure.
   Chạy lại được không: CÓ - CREATE OR ALTER ghi đè định nghĩa cũ, không đụng tới dữ liệu.
   Phụ thuộc  : 00_create_database.sql và bảng 01 (Users), 02 (UserProfiles), 05 (UserExternalLogin).
                (SQL Server cho phép tạo procedure trước khi có bảng, nhưng sẽ lỗi khi GỌI.)
   Mã lỗi THROW:
     51100: không tìm thấy tài khoản / thiếu UserId-Email / liên kết hỏng
     51102: đang có transaction bao ngoài (gọi bằng autocommit=True)
     51103: không lấy được application lock 'UserManagement.Write' trong 10 giây
     51104: tài khoản chưa kích hoạt hoặc đã bị vô hiệu hóa
     51105: email không hợp lệ
     51106: email đã có tài khoản
     51117: email khớp nhiều tài khoản
   Cách chạy  : SSMS > mở tệp > chọn CSDL ở ô "Available Databases" trên thanh công cụ
                (hoặc bỏ chú thích dòng USE bên dưới) > sửa @DatabaseName nếu cần > F5.
   LƯU Ý      : GIỮ NGUYÊN tên procedure, tên tham số và mã lỗi - mã nguồn Python
                (src/services/database_service.py) và check_sql_conflicts.py dựa vào chúng.
   ============================================================================= */
```

"Sau khi đã xác minh" là trách nhiệm của nơi gọi: thủ tục không có cách nào biết email mới có thật sự thuộc về người dùng hay không. Nếu bạn làm màn hình đổi email, hãy gửi mã OTP tới email mới và chỉ gọi thủ tục khi mã đúng.

Tệp chạy lại an toàn: chỉ ghi đè định nghĩa thủ tục.

### Dòng 24–47 — Phần mở đầu: chốt đúng CSDL

```sql
-- ◄ Tùy chọn: tự chuyển CSDL bằng USE.
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;    -- ◄ tắt thông báo số dòng
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ CSDL đích; sửa ở đây nếu CSDL của bạn tên khác.
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
-- ◄ Đang chạy qua 99_run_all.sql thì đã có tên CSDL trong SESSION_CONTEXT.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    -- ◄ Lấy tên đó thay cho giá trị ghi cứng.
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
IF DB_NAME() <> @DatabaseName    -- ◄ chọn sai CSDL?
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();    -- ◄ tên CSDL hiện tại, để đưa vào câu báo lỗi
    -- ◄ Báo lỗi đỏ, nêu CSDL đang chọn và CSDL cần chọn.
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;    -- ◄ chặn mọi batch phía sau, không tạo thủ tục nhầm chỗ
END
GO    -- ◄ hết batch kiểm tra
SET ANSI_NULLS ON;    -- ◄ được lưu kèm thủ tục khi tạo
GO
SET QUOTED_IDENTIFIER ON;    -- ◄ được lưu kèm thủ tục khi tạo
GO
```

Đoạn này giống hệt tệp đầu tiên của tài liệu. Giải thích đầy đủ nằm ở mục `docs/database/15_proc_user_delete.sql`, dòng 22–45.

### Dòng 49–63 — Khai báo thủ tục và bảng kết quả

```sql
CREATE OR ALTER PROCEDURE dbo.usp_User_ChangeEmail    -- ◄ ghi đè định nghĩa cũ nếu đã có
    -- ◄ Email mới là bắt buộc; hai tham số sau dùng để chỉ ra tài khoản.
    @NewEmail NVARCHAR(320), @UserId VARCHAR(16)=NULL, @Email NVARCHAR(320)=NULL
AS
BEGIN
    SET NOCOUNT ON;    -- ◄ không gửi thông báo số dòng, để pyodbc chỉ nhận bảng kết quả
    SET XACT_ABORT ON;    -- ◄ lỗi khi chạy (hoặc Python hết giờ chờ) thì hủy trọn giao dịch
    -- ◄ Từ chối chạy bên trong giao dịch của nơi gọi: thủ tục phải tự mở và tự đóng giao dịch của mình.
    IF @@TRANCOUNT<>0 THROW 51102,N'Procedure cần kết nối không có transaction bao ngoài.',1;
    DECLARE @Result TABLE (    -- ◄ biến kiểu bảng: chứa dòng hồ sơ sẽ trả về cho Python
        -- ◄ 19 cột, đúng thứ tự mà lệnh INSERT bên dưới ghi vào; ba cột này lấy từ Users
        UserId VARCHAR(16),UserName NVARCHAR(200),Email NVARCHAR(320),
        -- ◄ ba cột này và hai cột đầu dòng dưới lấy từ UserProfiles
        FullName NVARCHAR(200),PhoneNumber NVARCHAR(30),DateOfBirth DATE,
        Address NVARCHAR(500),AvatarUrl NVARCHAR(2048),IsActivate BIT,
        ActivatedAt DATETIME2(7),Privilege NVARCHAR(50),Status NVARCHAR(50),
        CreatedAt DATETIME2(7),UpdatedAt DATETIME2(7),LastLoginAt DATETIME2(7),
        -- ◄ thời điểm tạo/sửa của HỒ SƠ, khác CreatedAt/UpdatedAt của tài khoản
        ProfileCreatedAt DATETIME2(7),ProfileUpdatedAt DATETIME2(7),
        AuthVersion INT,HasLocalPassword BIT);    -- ◄ phiên bản xác thực, và cờ "có mật khẩu nội bộ hay không"
```

### Dòng 64–91 — Mở giao dịch, lấy khóa, tìm tài khoản

```sql
    BEGIN TRY    -- ◄ lỗi bên trong khối này nhảy thẳng xuống BEGIN CATCH
        BEGIN TRANSACTION;    -- ◄ từ đây tới COMMIT: hoặc lưu hết, hoặc không lưu gì
        DECLARE @LockResult INT;    -- ◄ nhận mã trả về của sp_getapplock
        -- ◄ Xin khóa mang tên UserManagement.Write, dùng chung cho mọi thủ tục ghi tài khoản.
        EXEC @LockResult=sys.sp_getapplock @Resource=N'UserManagement.Write',
            -- ◄ Khóa độc quyền, tự nhả khi giao dịch kết thúc, chờ tối đa 10.000 ms.
            @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;
        -- ◄ Số âm là không lấy được khóa: báo "hệ thống đang bận".
        IF @LockResult<0 THROW 51103,N'Không lấy được khóa cập nhật; thử lại có giới hạn.',1;
        DECLARE @Now DATETIME2(7)=SYSUTCDATETIME();    -- ◄ một mốc giờ UTC dùng chung cho mọi cột thời gian
        -- Xác định tài khoản ngay trong procedure, không gọi hàm phụ.
        -- Chuỗi rỗng coi là không truyền. Nếu có cả ID/email thì ID ưu tiên.
        SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),'');    -- ◄ cắt khoảng trắng; chuỗi rỗng thành NULL (coi như không truyền)
        SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');    -- ◄ Email còn đổi sang chữ thường để so khớp.
        DECLARE @Id VARCHAR(16)=NULL;    -- ◄ UserId thật sự tìm thấy trong bảng; NULL là chưa thấy
    DECLARE @EmailMatches BIGINT=0;    -- ◄ số tài khoản khớp email
        IF @UserId IS NOT NULL    -- ◄ ưu tiên UserId
        BEGIN
            -- ◄ Không có dòng nào khớp thì @Id giữ nguyên NULL.
            SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
        END
        ELSE IF @Email IS NOT NULL    -- ◄ chỉ dùng email khi không truyền UserId
        BEGIN
            -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
            -- ◄ Vừa lấy một UserId, vừa đếm số dòng khớp trong cùng một lần đọc.
            SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
            FROM dbo.Users AS u
            -- ◄ Chuẩn hóa cả email trong bảng rồi so sánh: bỏ qua hoa/thường, phân biệt dấu.
            WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS;
            IF @EmailMatches>1    -- ◄ hai tài khoản trở lên khớp: không đoán
                -- ◄ Dừng lại, yêu cầu gọi bằng UserId.
                THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
        END
        -- ID không tồn tại không được chuyển sang tìm một email khác.
        -- ◄ Không tìm thấy, hoặc cả UserId lẫn email đều trống.
        IF @Id IS NULL THROW 51100,N'Không tìm thấy tài khoản hoặc thiếu UserId/Email.',1;
```

`sp_getapplock` tạo khóa theo tên do ứng dụng đặt. Mọi thủ tục ghi tài khoản cùng xin tên `UserManagement.Write` nên chạy lần lượt từng cái một.

Với thủ tục này khóa còn bảo vệ bước kiểm tra trùng email bên dưới: thủ tục đăng ký (`12_proc_user_register_local.sql`) cũng dùng khóa đó, nên không ai chen vào giành email giữa lúc kiểm tra và lúc ghi.

### Dòng 92–99 — Kiểm tra điều kiện rồi đổi email

```sql
        -- ◄ tài khoản phải đang được kích hoạt
        IF NOT EXISTS(SELECT 1 FROM dbo.Users WHERE UserId=@Id AND IsActivate=1)
            -- ◄ Tài khoản chờ duyệt hoặc bị khóa không được đổi email.
            THROW 51104,N'Tài khoản chưa được kích hoạt hoặc đã bị vô hiệu hóa.',1;
        -- ◄ chuẩn hóa: cắt khoảng trắng, đổi sang chữ thường
        SET @NewEmail=NULLIF(LOWER(LTRIM(RTRIM(@NewEmail))),N'');
        -- ◄ LIKE so theo mẫu: % là chuỗi bất kỳ, _ là đúng một ký tự. Mẫu này đòi có ký tự, @, ký tự, dấu chấm, ký tự.
        IF @NewEmail IS NULL OR @NewEmail NOT LIKE N'%_@_%._%' THROW 51105,N'Email không hợp lệ.',1;
        -- ◄ Có tài khoản KHÁC đang dùng email này không? UserId<>@Id bỏ qua chính mình.
        IF EXISTS(SELECT 1 FROM dbo.Users WHERE LOWER(LTRIM(RTRIM(Email)))=@NewEmail COLLATE Latin1_General_100_CI_AS AND UserId<>@Id)
            THROW 51106,N'Email đã có tài khoản.',1;    -- ◄ không gộp hai tài khoản, chỉ báo lỗi
        -- ◄ Đổi email và tăng AuthVersion: mọi phiên đăng nhập và mã OTP cũ hết hiệu lực.
        UPDATE dbo.Users SET Email=@NewEmail,UpdatedAt=@Now,AuthVersion=AuthVersion+1 WHERE UserId=@Id;
        -- ◄ Đồng bộ bản sao email chính trên mọi liên kết; ProviderEmail giữ nguyên.
        UPDATE dbo.UserExternalLogin SET UserEmail=@NewEmail,UpdatedAt=@Now WHERE UserId=@Id;
```

- **Mẫu `LIKE` chỉ là lưới thô.** Nó vẫn cho qua `a b@x.y` hay `a@@x.y`. Hàm `_email()` của Python (`database_service.py` dòng 123) chặt hơn, dùng biểu thức chính quy; mẫu ở đây phòng khi thủ tục được gọi trực tiếp từ SSMS.
- **Hai lớp chống trùng.** Lớp một là câu kiểm tra ở dòng 96, cho thông báo dễ hiểu (51106). Lớp hai là ràng buộc `UQ_Users_Email` của bảng. Nếu lớp hai chặn, đó là lỗi hệ thống 2627, Python chỉ báo "Không thể xử lý cơ sở dữ liệu."
- **Email mới trùng email cũ** vẫn được chấp nhận và vẫn tăng `AuthVersion`, tức người dùng vẫn bị mất các phiên đang có.
- **`AuthSessions.UserEmail` không được cập nhật.** Điều này không gây hại, vì các phiên cũ đã mất hiệu lực theo `AuthVersion` và `get_user_by_session()` lấy email từ `Users`.

### Dòng 100–117 — Chụp hồ sơ, đóng giao dịch và trả kết quả

```sql
        -- Chụp kết quả trước COMMIT để không trả AuthVersion của thay đổi khác.
        -- ◄ Chép hồ sơ SAU khi sửa vào @Result. INSERT không liệt kê cột nên khớp theo VỊ TRÍ, không theo tên.
        INSERT @Result SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
               -- ◄ Tiếp các cột hồ sơ và cột trạng thái tài khoản.
               p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
               -- ◄ AS đặt tên khác cho cột, vì Users và UserProfiles đều có CreatedAt/UpdatedAt.
               u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
               -- ◄ AuthVersion ở đây là giá trị sau thay đổi
               p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
               -- ◄ Chỉ trả cờ 1/0 "có mật khẩu"; không bao giờ trả bản thân mã băm.
               CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword
        FROM dbo.Users AS u
        LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId    -- ◄ LEFT JOIN: tài khoản chưa có hồ sơ vẫn ra một dòng, cột hồ sơ là NULL.
        WHERE u.UserId=@Id;    -- ◄ đúng tài khoản đã xác định ở trên
        COMMIT;    -- ◄ lưu thay đổi và nhả khóa
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK;    -- ◄ còn giao dịch dở thì hủy, đồng thời nhả khóa
        -- ◄ Ném lại nguyên lỗi ban đầu cho Python.
        THROW; -- Giữ mã lỗi gốc để backend xử lý đúng nguyên nhân.
    END CATCH;
    SELECT * FROM @Result;    -- ◄ trả một dòng, 19 cột
END;    -- ◄ hết thân thủ tục
GO    -- ◄ gửi batch chứa CREATE PROCEDURE
```

Hai lệnh `UPDATE` nằm chung giao dịch, nên không có lúc nào `Users.Email` là email mới mà `UserExternalLogin.UserEmail` còn là email cũ.

### Dòng 119–132 — Lệnh chạy thử và tắt chốt an toàn

```sql
/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
DECLARE @MauEmail    NVARCHAR(320) = N'quan@example.com';       -- email hiện tại
DECLARE @MauNewEmail NVARCHAR(320) = N'quan.new@example.com';   -- email mới đã xác minh

EXEC dbo.usp_User_ChangeEmail
@Email=@MauEmail,@NewEmail=@MauNewEmail;
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;    -- ◄ bỏ chốt NOEXEC; lệnh SET này vẫn có tác dụng cả khi NOEXEC đang bật
GO    -- ◄ gửi batch cuối cùng
```

Trong lệnh mẫu, `@Email` là email hiện tại để tìm tài khoản, `@NewEmail` là email sẽ thay vào. Cả hai đều dùng tên miền ví dụ.

**Tóm tắt luồng chạy**
- Nơi gọi xác minh quyền sở hữu email mới, rồi gọi `change_email_user(new_email, user_id=...)`.
- Thủ tục mở giao dịch, lấy khóa chung, xác định `@Id` (51100, 51117).
- Kiểm tra tài khoản đang hoạt động (51104), email mới đúng dạng (51105), chưa ai dùng (51106).
- Cập nhật `Users` và `UserExternalLogin`, tăng `AuthVersion`.
- Chụp hồ sơ, `COMMIT`, trả một dòng với email mới.

**Lưu ý khi sửa tệp này**
- Sau khi đổi email, ứng dụng phải cấp phiên mới hoặc yêu cầu đăng nhập lại. Phiên đã ghi nhớ trên máy còn bị từ chối vì email lưu kèm không khớp nữa (`restore()` trong `src/services/auth_adapter.py`).
- `AuthSessions.UserEmail` chỉ rộng 256 ký tự trong khi `Users.Email` rộng 320. Email dài hơn 256 ký tự đổi được ở đây nhưng sau đó không tạo được phiên đăng nhập.
- Bảng nào khác trong tương lai chép lại email thì cập nhật thêm ở đây, trong cùng giao dịch.
