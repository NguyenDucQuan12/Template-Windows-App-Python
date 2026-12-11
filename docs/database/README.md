# Script cơ sở dữ liệu của dự án mẫu

Thư mục này gom **mọi câu lệnh SQL** của dự án mẫu (README gốc mục 2 → 2.7 và `assets/sql/sql_agent_backup_jobs.sql`)
thành các script chạy thẳng trong **SQL Server Management Studio (SSMS)**. Mọi giá trị cần thay đổi
(tên CSDL, login, mật khẩu, tài khoản quản trị, đường dẫn sao lưu…) đã được đưa lên **đầu mỗi tệp thành biến**.

| Tệp | Nội dung | Khi nào chạy |
| --- | --- | --- |
| `01_cai_dat_csdl.sql` | Tạo CSDL, login, 5 bảng + index, 16 procedure, tài khoản quản trị đầu tiên, user trong CSDL và quyền | Cài mới, hoặc chạy lại để cập nhật procedure |
| `02_sao_luu_sql_agent.sql` | Thủ tục `master.dbo.usp_BackupDatabase` và 3 job sao lưu FULL/DIFF/LOG trong SQL Server Agent | Tùy chọn. Chỉ dùng khi máy chủ **không** phải bản Express |
| `03_kiem_tra.sql` | Kiểm tra login, bảng, procedure, index, quyền, tài khoản quản trị. **Chỉ đọc** | Sau khi chạy 01/02, hoặc khi phần mềm không kết nối được |

Cả ba tệp **chạy lại bao nhiêu lần cũng được**. Bảng, login, user hay tài khoản quản trị đã có thì được giữ nguyên;
procedure được cập nhật bằng `CREATE OR ALTER`; job sao lưu bị xóa rồi tạo lại.

---

## 1. Chuẩn bị

1. Đăng nhập SSMS bằng tài khoản có quyền **sysadmin** (hoặc ít nhất `dbcreator` + `securityadmin`).
   Riêng tệp 02 bắt buộc phải là sysadmin.
2. **Bật SQLCMD Mode**. Các biến dùng cú pháp `:setvar`, nên thiếu bước này script sẽ không chạy:
   - Cho cửa sổ đang mở: menu **Query → SQLCMD Mode**. Các dòng `:setvar` chuyển sang nền xám là đã bật.
   - Bật mặc định cho mọi cửa sổ mới: **Tools → Options → Query Execution → SQL Server → General →**
     tích **By default, open new queries in SQLCMD mode**.

   Quên bật thì script tự dừng ở đầu tệp với thông báo *"CHƯA BẬT SQLCMD MODE"* và **không thay đổi gì**.
   Khi bật SQLCMD Mode, IntelliSense trong SSMS bị tắt; đây là hành vi bình thường của SSMS.

## 2. Các bước cài đặt

1. **File → Open → File…** mở `01_cai_dat_csdl.sql`, bật SQLCMD Mode.
2. Sửa **PHẦN 0** ở đầu tệp, tối thiểu là `AppLoginPassword` (bắt buộc) và `AdminEmail`. Danh sách biến ở mục 3.
3. Bấm **Execute (F5)** và chạy **cả tệp**. Đừng bôi đen một đoạn rồi chạy, vì khi đó các dòng `:setvar` không được gửi đi.
4. Xem tab **Messages**. Mỗi đối tượng có một dòng `+ Đã tạo …` hoặc `= … đã có - giữ nguyên`; dòng cuối là `== Hoàn tất`.
   Tab **Results** có bảng tổng kết: 5 bảng, 16 procedure, số tài khoản.
5. Mở và chạy `03_kiem_tra.sql`, đặt cùng giá trị `DbName`, `AppLogin`, `AdminEmail`. Mọi đối tượng phải ở trạng thái `OK`.
   Mục 5 trong tab Messages phải in `OK: login [...] gọi được procedure`.
6. (Tùy chọn) Chạy `02_sao_luu_sql_agent.sql` nếu muốn SQL Server Agent tự sao lưu.
7. Cập nhật cấu hình kết nối của phần mềm (mục 5).

Script dùng `:on error exit`, nên gặp lỗi đầu tiên là dừng ngay. Sửa nguyên nhân trong thông báo lỗi rồi chạy lại cả tệp.

## 3. Biến của `01_cai_dat_csdl.sql`

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `DbName` | `DucQuanApp` | Tên CSDL. Phải trùng `DB_NAME` trong `.env` |
| `DbDataPath` | *(trống)* | Thư mục chứa tệp `.mdf`/`.ldf` trên máy SQL Server. Trống = thư mục mặc định. Chỉ có tác dụng khi CSDL chưa tồn tại |
| `AppLogin` | `ducquan_user` | Login SQL Server mà phần mềm dùng (`DB_USER`) |
| `AppLoginPassword` | `DOI_MAT_KHAU_NAY` | Mật khẩu login (`DB_PASSWORD`). **Bắt buộc đổi**; script dừng nếu còn giá trị mẫu. Chỉ dùng khi login chưa tồn tại |
| `LoginCheckPolicy` | `ON` | `ON` = áp chính sách mật khẩu của Windows (độ dài, độ phức tạp). `OFF` = cho phép mật khẩu đơn giản như README gốc |
| `AppAccessMode` | `OWNER` | Quyền của login trong CSDL. `OWNER`: `db_datareader` + `db_datawriter` + `db_owner`, giống README gốc. `READWRITE`: đọc/ghi + `EXECUTE` trên schema `dbo`. `EXECUTE`: chỉ gọi procedure, ít quyền nhất |
| `GrantViewServerState` | `0` | `1` = cấp `VIEW SERVER STATE` để trang Giám sát xem dịch vụ và yêu cầu đang chạy |
| `CreateAdmin` | `1` | `1` = tạo tài khoản quản trị đầu tiên trong bảng `Users`. `0` = bỏ qua |
| `AdminUserId` | *(trống)* | Mã người dùng 16 ký tự hex. Trống = tự sinh, giống `usp_User_RegisterLocal` |
| `AdminName` | `Quản trị viên` | Tên hiển thị (`UserName`, `FullName`) |
| `AdminEmail` | `admin@example.com` | Email đăng nhập phần mềm. Được lưu dạng chữ thường |
| `AdminPrivilege` | `Admin` | Quyền trong phần mềm: `Admin`, `User` hoặc `Guest` |
| `AdminPasswordHash`, `AdminPasswordSalt` | ứng với mật khẩu `123456789` | Hash và salt do `src/services/hash.py` tạo ra. Xem mục 4 để tự tạo |

Lưu ý khi đặt giá trị:
- Đặt giá trị trong dấu `"..."` và **không dùng** dấu `'` hoặc `"` bên trong giá trị.
- Lưu tệp ở dạng UTF-8; tệp đã kèm BOM để SSMS đọc đúng tiếng Việt.

Biến của 02 và 03 có chú thích ngay trong tệp. Ở tệp 02, ngày trong tuần là **tổng** các giá trị
CN=1, T2=2, T3=4, T4=8, T5=16, T6=32, T7=64; giờ viết dạng `HHMMSS` không có số 0 ở đầu (ví dụ `3000` = 00:30:00).

## 4. Tạo hash cho mật khẩu quản trị

Mật khẩu không được lưu dạng chữ thường mà là hash + salt theo `Hash.scrypt` trong `src/services/hash.py`.
Để đặt mật khẩu khác `123456789`, chạy lệnh sau trong PowerShell ở thư mục `src`, với môi trường ảo đã kích hoạt:
```powershell
cd "D:\8. Project\Template-Windows-App-Python\src"
..\.venv_source\Scripts\activate
python -c "from services.hash import Hash; s, h = Hash.scrypt('MatKhauCuaBan'); print('AdminPasswordSalt =', s); print('AdminPasswordHash =', h)"
```
Chép hai giá trị in ra vào PHẦN 0 của `01_cai_dat_csdl.sql` rồi xóa lệnh trên khỏi lịch sử terminal nếu cần.
Cũng có thể giữ mật khẩu mẫu và đổi ngay trong phần mềm sau lần đăng nhập đầu tiên.

## 5. Kết nối phần mềm với CSDL vừa tạo

Trong tệp `.env` ở thư mục gốc dự án (mẫu: `.env.example`):
```ini
DB_SERVER=localhost              # hoặc TEN_MAY\TEN_INSTANCE
DB_NAME=DucQuanApp               # = DbName
DB_AUTH_MODE=sql
DB_USER=ducquan_user             # = AppLogin
DB_PASSWORD=dpapi:...            # mật khẩu AppLoginPassword, nên mã hóa DPAPI theo hướng dẫn trong .env.example
```
Khi đóng gói exe với cấu hình nhúng hoặc cấp cấu hình cho cả máy, dùng `data/db_provision.json`
với các giá trị tương tự nhưng **không ghi `password`** vào tệp (lệnh sẽ hỏi mật khẩu).
Xem README gốc, mục 6 "Cấu hình kết nối cơ sở dữ liệu và bảo vệ thông tin nhạy cảm".
Sau đó chạy `python src/main.py` và đăng nhập bằng `AdminEmail` cùng mật khẩu quản trị.

## 6. Lệnh tham khảo thường dùng

Chạy ở chế độ thường (không cần SQLCMD Mode). Thay tên CSDL và login cho đúng.
```sql
-- Đổi mật khẩu login của phần mềm (nhớ cập nhật DB_PASSWORD trong .env)
ALTER LOGIN [ducquan_user] WITH PASSWORD = N'MatKhauMoi';

-- Giảm quyền: bỏ db_owner sau khi đã chạy 01 với AppAccessMode = READWRITE hoặc EXECUTE
USE [DucQuanApp];
ALTER ROLE db_owner DROP MEMBER [ducquan_user];

-- GRANT: cấp quyền trên một đối tượng
GRANT SELECT ON dbo.Users TO [ducquan_user];
GRANT SELECT, INSERT, UPDATE ON dbo.Users TO [ducquan_user];   -- không cấp DELETE
-- DENY: từ chối quyền (ưu tiên cao hơn GRANT)
DENY SELECT ON dbo.Users TO [ducquan_user];
-- REVOKE: thu hồi quyền đã GRANT/DENY trước đó
REVOKE SELECT ON dbo.Users TO [ducquan_user];
-- ALTER ROLE: thêm/bớt user khỏi vai trò CSDL
ALTER ROLE db_datareader ADD MEMBER [ducquan_user];
ALTER ROLE db_datareader DROP MEMBER [ducquan_user];

-- Vô hiệu hóa / bật lại login
ALTER LOGIN [ducquan_user] DISABLE;
ALTER LOGIN [ducquan_user] ENABLE;
```
Truy vấn kiểm tra vai trò và quyền (README gốc mục 2.7.5) đã nằm trong `03_kiem_tra.sql`, mục 3.

## 7. Khác biệt so với README gốc

Nội dung bảng và procedure **giữ nguyên** như README gốc. Chỉ phần bao quanh được thay đổi để chạy an toàn nhiều lần:

- Mỗi `CREATE TABLE`/`CREATE INDEX` được bọc trong `IF ... IS NULL`. Bảng đã có thì không bị sửa hay xóa dữ liệu.
- Tên CSDL, login, mật khẩu và quyền là biến. Login có tùy chọn `CHECK_POLICY` và `DEFAULT_DATABASE`.
- Thêm lựa chọn mức quyền `READWRITE`/`EXECUTE` bên cạnh `OWNER` (mặc định `OWNER` giống README gốc).
- Tài khoản ban đầu dùng email/tên lấy từ biến, email lưu chữ thường, và `ActivatedAt = SYSUTCDATETIME()`
  (README gốc dùng `GETDATE()`). Lý do: mọi cột thời gian khác trong CSDL đều lưu giờ UTC.
- Bỏ lệnh `ALTER TABLE Users ADD CONSTRAINT UQ_Email` vì đây chỉ là lệnh dùng khi quên ràng buộc;
  bảng đã có sẵn `UQ_Users_Email`. Hai index `UX_Users_Email` và `UX_ExternalLogin_Provider_ProviderUserId`
  vẫn được tạo như README gốc, dù trùng chức năng với ràng buộc sẵn có.
- `02_sao_luu_sql_agent.sql` có cùng nội dung với `assets/sql/sql_agent_backup_jobs.sql`; các giá trị
  (`Docker`, `D:\Backup`, lịch chạy) được chuyển thành biến.

## 8. Khi dự án mẫu thay đổi SQL

`01_cai_dat_csdl.sql` được tổng hợp từ các khối SQL trong README gốc tại commit `5005f48` (2026-12-11).
Khi README gốc hoặc `assets/sql/` thêm hay sửa bảng/procedure, hãy cập nhật các tệp ở đây cho khớp,
hoặc nhờ Claude: *"Cập nhật docs/database theo thay đổi SQL mới của mẫu"*.
Bảng và procedure cho **nghiệp vụ mới** không đặt ở đây; chúng nằm trong `assets/sql/migrations/` của từng app
(xem skill, `references/database.md`).
