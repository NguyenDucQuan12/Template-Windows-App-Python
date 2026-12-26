# Chương trình phần mềm trên máy tính windows được xây dựng bằng Python  


> [!NOTE]  
> Tổng quan về phần mềm  

## 1. Phần mềm có chức năng đăng nhập trước khi sử dụng phần mềm  

![image](assets/github/images/login_screen_windows.png)

> [!TIP]
> 💡 Các tài khoản đăng nhập theo : Email và Password  
> Hoặc có thể đăng nhập với Google/Facebook  

Phần mềm được phân quyền với 3 mức độ: `Admin`, `User`, `Guest`  

- `Admin`: Được truy cập toàn bộ chức năng  
- `User`: Được truy cập toàn bộ chức năng (Ngoại trừ trang chủ)  
- `Guest`: Giới hạn truy cập một số chức năng cụ thể  

## 1.1 Chức năng tạo tài khoản mới

Nếu chưa có tài khoản thì có thể sử dụng chức năng tạo tài khoản mới để đăng nhập.  

![image](assets/github/images/create_account_screen_windows.png)  

Sau khi tạo tài khoản xong vẫn `chưa thể đăng nhập` được trừ khi được tài khoản có quyền `admin` kích hoạt tài khoản cho từ tab `Trang chủ`. Xem thêm [tại đây]()  

## 1.2 Chức năng quên mật khẩu  

Khi bạn đã có tài khoản sử dụng nhưng `quên mật khẩu` thì có thể sử dụng chức năng quên mật khẩu từ trang đăng nhập.  

![image](assets/github/images/forgot_password_screen_windows.png)

Yêu cầu người dùng nhập `email đã đăng ký` và ấn nút `Lấy OTP` để nhận 1 mã `8 ký tự` thì mới có thể thay đổi mật khẩu. Mã OTP sẽ được gửi tới mail đã đăng ký, thời hạn của mã OTP sẽ là `10 phút`.  

## 2. Trang chủ
Sau khi đăng nhập phần mềm thành công sẽ tiến vào trang chủ `(nếu tài khoản là admin)`  

![image](assets/github/images/home_screen_windows.png)

Tại đây có thể `kích hoạt tài khoản`, `Xóa tài khoản`, `Thay đổi quyền hạn`, ...  

Nửa dưới của trang là khung **Phiên đăng nhập**: tài khoản nào đang đăng nhập ở máy nào, lịch sử đăng nhập, và nút
`Đăng xuất thiết bị đã chọn`. Phần mềm đang mở ở máy bị đăng xuất quay về màn hình đăng nhập sau khoảng 5 giây.
Xem [HUONG_DAN_PHIEN_DANG_NHAP.md](docs/HUONG_DAN_PHIEN_DANG_NHAP.md).  

![image](docs/images/phien_dang_nhap/phien_tat_ca_light.png)

## 2.1 Chuông thông báo
Góc phải thanh trên cùng có **chuông thông báo**. Trang nào cũng báo được cho người dùng bằng một dòng
(`self.context.notifications.add("Tiêu đề", "Nội dung")`), và gửi được cho tài khoản khác qua CSDL. Thông báo được lưu
theo từng tài khoản trong bảng `UserNotifications`, **tối đa 30 ngày**: thoát phần mềm không mất, đã đọc ở máy nào
cũng tính. Phần mềm tự báo một số việc đáng biết:  

| Thông báo | Ai nhận |
| --- | --- |
| Phần mềm đã cập nhật lên phiên bản mới (kèm nội dung thay đổi) | Người đăng nhập trên máy vừa cập nhật |
| Có bản cập nhật đang chờ cài (đã tải quá 24 giờ mà phần mềm chưa thoát) | Người đang đăng nhập |
| Tài khoản mới chờ kích hoạt | Mọi quản trị viên |
| Đăng nhập trên thiết bị mới | Chủ tài khoản |
| Tác vụ tự động lỗi hoặc lỡ giờ chạy | Người quản lý lịch |

Chuông cũng nhận thông báo từ dự án Notification Server nếu đã cấu hình. Xem [HUONG_DAN_THONG_BAO.md](docs/HUONG_DAN_THONG_BAO.md).  

# Lập trình phần mềm với Python  

> Danh mục tài liệu: [docs/README.md](docs/README.md) — tạo CSDL bằng SSMS ([docs/database](docs/database/README.md)), đóng gói + phát hành + cập nhật tự động ([HUONG_DAN_CAP_NHAT_PHAN_MEM.md](docs/HUONG_DAN_CAP_NHAT_PHAN_MEM.md)), làm việc với Claude ([HUONG_DAN_CLAUDE.md](docs/HUONG_DAN_CLAUDE.md)).  

> [!IMPORTANT]  
> **Trước khi đi vào lập trình phần mềm cần lưu ý một số điều sau**  
> **Python**: từ 3.12 trở lên  
> **Database**: SQL Server  
> **Công cụ lập trình**: Visual Studio Code  
> ## Cài đặt driver ODBC cho từng thiết bị sử dụng phần mềm!  

Để chương trình có thể kết nối với `SQL Server` ta cần sử dụng `driver ODBC`. Driver được tải trực tiếp từ `Microsoft`.

Đầu tiên ta cần sao chép dự án này về máy tính, ta có thể download hoặc clone nó về và đặt tên thư mục tương ứng.  
Sau đó mở thư mục này lên và thêm nó vào `workspace` của Visual studio code bằng chức năng `Add Folder To Workspace`. Ta sẽ được như sau:  

![image](assets/github/images/add_folder_to_workspace.png)

Tất cả các thao tác lệnh được thực hiện trên `Terminal` của `Visual studio code`  

![image](assets/github/images/terminal_vscode.png)

# 1. Tạo môi trường ảo

Để đảm bảo an toàn và tránh cài đặt những thứ không cần thiết vào thư mục gốc của máy tính thì ta sử dụng `môi trường ảo`. Có thể tham khảo về môi trường ảo trong Python tại [github](https://github.com/NguyenDucQuan12/virtual_environment_python) hoặc [youtube](https://youtu.be/FnqKNUp4Htg).  

Chạy lệnh sau để tạo môi trường ảo:  

```python
python -m venv .venv_source --prompt="virtual environment source"
```

Nếu trong máy bạn có nhiều hơn 1 phiên bản Python thì chạy như sau (ví dụ chỉ định cụ thể phiên bản 3.12):  
```python
py -3.12 -m venv .venv_source --prompt="virtual environment source"
```

Kích hoạt môi trường ảo:  
```python
.venv_source\Scripts\activate
```

Cài đặt các thư viện cần thiết:  
```python
python -m pip install -r requirements.txt
```

![image](assets/github/images/setup_virtual_enviroment.png)

Liệt kê các thư viện đã sử dụng vào tệp `requirements.txt`:  
```python
python -m pip freeze > requirements.txt
```

Khởi động chương trình bằng `Terminal` của `VS code`:  
```python
python src/main.py
```

# 2. Tạo CSDL  

Toàn bộ lệnh SQL tạo CSDL, bảng, procedure, tài khoản và phân quyền nằm trong thư mục [docs/database](docs/database/README.md), mỗi bước một tệp `.sql` đánh số theo thứ tự chạy, có chú thích tiếng Việt và khối `DECLARE` ở đầu tệp để sửa tên CSDL, tài khoản, mật khẩu... Hướng dẫn chi tiết (thứ tự chạy, sơ đồ quan hệ bảng, SQLCMD Mode, kiểm tra sau khi chạy, bảo mật) xem tại [docs/database/README.md](docs/database/README.md).  

Mở `SQL Server Management Studio (SSMS)` kết nối tới `Database`, rồi chọn `New Query` (hoặc `File > Open > File...` để mở tệp `.sql`).  

![image](assets/github/images/open_new_query_ssms.png)

Đầu tiên tạo CSDL có tên là `DucQuanApp` bằng [00_create_database.sql](docs/database/00_create_database.sql) (sửa `@DatabaseName` nếu muốn tên khác).  

![image](assets/github/images/create_database.png)

Sau khi tạo xong, chọn CSDL `DucQuanApp` ở ô `Available Databases` trên thanh công cụ SSMS (hoặc chạy `USE DucQuanApp`) rồi mới chạy các tệp tiếp theo. Mỗi tệp có chốt an toàn: chọn sai CSDL thì báo lỗi và không chạy gì.  

> Muốn chạy tất cả một lần: mở [99_run_all.sql](docs/database/99_run_all.sql), bật `Query > SQLCMD Mode`, sửa đường dẫn `ScriptDir` rồi nhấn `F5`.  

## 2.1 Tạo bảng Users

Bảng chứa thông tin đăng nhập của người dùng (`UserId`, `Email`, hash/salt mật khẩu, trạng thái kích hoạt, quyền, `AuthVersion`...): [01_table_users.sql](docs/database/01_table_users.sql). Tệp này cũng thêm ràng buộc `UQ_Email` nếu bảng cũ quên ràng buộc duy nhất cho `Email` (ràng buộc này cũng là chỉ mục để tìm theo email), và xóa chỉ mục thừa `UX_Users_Email` nếu CSDL cũ còn.  

![image](assets/github/images/create_users_table.png)

# 2.2 Tạo bảng UserProfiles

Bảng chứa thông tin cá nhân người dùng, xóa người dùng ở `Users` sẽ tự xóa hồ sơ tương ứng: [02_table_user_profiles.sql](docs/database/02_table_user_profiles.sql).  

![image](assets/github/images/create_userprofiles_table.png)

Sau khi đã có bảng `Users` và `UserProfiles` thì thêm 1 tài khoản Admin ban đầu để đăng nhập: [06_seed_admin_user.sql](docs/database/06_seed_admin_user.sql) (điền email, hash và salt mật khẩu ở khối `DECLARE`).  

> Lưu ý giá trị 2 trường `PasswordHash` và `PasswordSalt` phải tuân thủ cách mã hóa ở [tệp mã hóa](src/services/hash.py); lệnh sinh hash/salt có ghi trong tệp seed.  

## 2.3 Tạo bảng AuthSession

Bảng `AuthSessions` lưu trữ các phiên đăng nhập (chỉ lưu hash của token) kèm 3 chỉ mục tối ưu: [03_table_auth_sessions.sql](docs/database/03_table_auth_sessions.sql).  

![image](assets/github/images/create_authsessions_table.png)

Bảng đi kèm `AuthSessionActivity` ghi lần hoạt động gần nhất của từng phiên, để trang chủ biết phiên nào đang mở phần mềm:
[07_table_auth_session_activity.sql](docs/database/07_table_auth_session_activity.sql). CSDL đã cài từ trước chỉ cần chạy riêng tệp này một lần.  

## 2.4 Tạo bảng UserOTP
Bảng chứa thông tin mã OTP: [04_table_user_otp.sql](docs/database/04_table_user_otp.sql).  

![image](assets/github/images/create_userotp_table.png)

## 2.5 Tạo bảng UserExternalLogin
Bảng lưu trữ thông tin người dùng đăng nhập bằng nhà cung cấp thứ ba như `Google` hoặc `Facebook` (khóa chính `(Provider, ProviderUserId)`; tệp tự xóa chỉ mục thừa `UX_ExternalLogin_Provider_ProviderUserId` nếu CSDL cũ còn): [05_table_user_external_login.sql](docs/database/05_table_user_external_login.sql).  

## 2.5.1 Tạo bảng UserNotifications
Bảng lưu thông báo của chuông theo từng tài khoản (thông báo do phần mềm tạo và thông báo lấy từ Notification Server), giữ tối đa 30 ngày:
[08_table_user_notifications.sql](docs/database/08_table_user_notifications.sql). CSDL đã cài từ trước chỉ cần chạy riêng tệp này một lần.
Chưa chạy thì phần mềm vẫn hoạt động, thông báo chỉ nằm trong bộ nhớ.  

## 2.6 Tạo các procedure

Mỗi procedure một tệp, chạy lại được (`CREATE OR ALTER`). Ví dụ gọi thử nằm ở cuối mỗi tệp trong khối chú thích `CHẠY THỬ`.  

| STT | Procedure | Chức năng | Tệp |
| --- | --- | --- | --- |
| 1 | `usp_User_Get` | Lấy thông tin chi tiết 1 người (2 result set: thông tin chung/hồ sơ và các liên kết Google/Facebook) | [10_proc_user_get.sql](docs/database/10_proc_user_get.sql) |
| 2 | `usp_User_List` | Danh sách người dùng có phân trang (`TotalRows` + dữ liệu trang) | [11_proc_user_list.sql](docs/database/11_proc_user_list.sql) |
| 3 | `usp_User_RegisterLocal` | Tạo tài khoản đăng nhập nội bộ và hồ sơ trong cùng transaction | [12_proc_user_register_local.sql](docs/database/12_proc_user_register_local.sql) |
| 4 | `usp_User_LoginExternal` | Đăng nhập bằng Google/Facebook (tạo tài khoản mới chờ duyệt nếu cần) | [13_proc_user_login_external.sql](docs/database/13_proc_user_login_external.sql) |
| 5 | `usp_User_UpdateProfile` | Cập nhật hồ sơ người dùng (cờ `SetX=1` mới ghi trường X) | [14_proc_user_update_profile.sql](docs/database/14_proc_user_update_profile.sql) |
| 6 | `usp_User_Delete` | Xóa vĩnh viễn một người dùng | [15_proc_user_delete.sql](docs/database/15_proc_user_delete.sql) |
| 7 | `usp_User_LinkExternal` | Liên kết tài khoản đã đăng nhập với Google/Facebook | [16_proc_user_link_external.sql](docs/database/16_proc_user_link_external.sql) |
| 8 | `usp_User_UnlinkExternal` | Hủy liên kết Google/Facebook | [17_proc_user_unlink_external.sql](docs/database/17_proc_user_unlink_external.sql) |
| 9 | `usp_User_Activate` | Kích hoạt tài khoản | [18_proc_user_activate.sql](docs/database/18_proc_user_activate.sql) |
| 10 | `usp_User_SetStatus` | Sửa thông tin phụ (`Status`) | [19_proc_user_set_status.sql](docs/database/19_proc_user_set_status.sql) |
| 11 | `usp_User_ChangeEmail` | Đổi email chính sau khi xác minh email mới | [20_proc_user_change_email.sql](docs/database/20_proc_user_change_email.sql) |
| 12 | `usp_User_GetLocalCredentials` | Lấy Hash/Salt Password để xác thực đăng nhập | [21_proc_user_get_local_credentials.sql](docs/database/21_proc_user_get_local_credentials.sql) |
| 13 | `usp_User_RecordLocalLogin` | Ghi lại lịch sử đăng nhập | [22_proc_user_record_local_login.sql](docs/database/22_proc_user_record_local_login.sql) |
| 14 | `usp_User_SetPassword` | Đặt/Đổi mật khẩu | [23_proc_user_set_password.sql](docs/database/23_proc_user_set_password.sql) |
| 15 | `usp_User_Deactivate` | Vô hiệu hóa tài khoản | [24_proc_user_deactivate.sql](docs/database/24_proc_user_deactivate.sql) |
| 16 | `usp_UpdateLastLoginAt` | Cập nhật thời gian đăng nhập | [25_proc_update_last_login_at.sql](docs/database/25_proc_update_last_login_at.sql) |

### Đăng nhập bằng Google hoặc Facebook (`usp_User_LoginExternal`)

Khi người dùng sử dụng chức năng đăng nhập bằng mạng xã hội như `Facebook` hoặc `Google` sẽ có các trường hợp sau:  
Ví dụ với `google`  

1. Người dùng đã có tài khoản nhưng chưa liên kết với google
Ban đầu người dùng tạo tài khoản trên phần mềm, họ đã có `tài khoản nội bộ` dùng để đăng nhập. Lần sau họ đăng nhập thì họ sử dụng tài khoản google thì ta cần thông báo cho họ đăng nhập bằng tài khoản nội bộ và tiến hành liên kết tài khoản google với tài khoản này, không tự động liên kết mail này với tài khoản nội bộ.  

2. Người dùng đã có tài khoản và đã liên kết với tài khoản google
Với người dùng đã có tài khoản nội bộ và đã liên kết với tài khoản google thì khi họ sử dụng bất kỳ cách đăng nhập nào thì cũng tiến hành đăng nhập cho họ. Dựa vào `Provider` + `ProviderUserId` để tìm, không phụ thuộc email  

3. Người dùng hoàn toàn mới  
Đây là lần đầu họ đăng nhập phần mềm, vì vậy khi họ đăng nhập bằng tài khoản Google thì ta cần tạo cho họ một tài khoản nội bộ dùng để đăng nhập bình thường, nhưng mật khẩu để `NULL`, và liên kết tài khoản nội bộ đó với tài khoản google này. Sau đó thông báo người dùng cần đợi Admin kích hoạt tài khoản này để sử dụng.  

### Liên kết tài khoản với Google/Facebook (`usp_User_LinkExternal`)
Email provider không cần giống email chính. Một định danh bên ngoài chỉ thuộc một UserId; cùng một liên kết gọi lại là hợp lệ. Thiết kế cho phép một người liên kết với một tài khoản/provider.  
Procedure này trả về `Resultcode` như sau:  
| ResultCode              | Ý nghĩa                                      |
| ----------------------- | -------------------------------------------- |
| LINKED                  | Vừa liên kết thành công                      | 
| ALREADY_LINKED          | Đã liên kết đúng tài khoản này               |
| EXTERNAL_ACCOUNT_IN_USE | Google này thuộc tài khoản nội bộ khác       |
| PROVIDER_ALREADY_LINKED | Tài khoản nội bộ đã liên kết Google khác     |
| USER_NOT_FOUND          | Không tìm thấy tài khoản nội bộ              |
| USER_INACTIVE           | Tài khoản nội bộ chưa kích hoạt hoặc bị khóa |

Hủy liên kết (`usp_User_UnlinkExternal`): không cho xóa cách đăng nhập cuối cùng, phải còn mật khẩu nội bộ hoặc một liên kết khác.  

## 2.7 Tạo tài khoản đăng nhập vào CSDL

Để có thể có quyền truy cập vào CSDL bằng tài khoản thì ta cần tạo tài khoản login, tạo người dùng và cấp quyền trong SQL Server. Cả 4 bước dưới đây nằm trong [30_create_login_and_user.sql](docs/database/30_create_login_and_user.sql): sửa `@LoginName`, `@UserName`, `@Password` (bắt buộc đổi mật khẩu giữ chỗ) và các cờ vai trò ở khối `DECLARE` rồi nhấn `F5`.  

Bước 1: Tạo tài khoản login (mặc định `ducquanapp_login`).  
> [!NOTE]  
> Đây chỉ là tài khoản để đăng nhập vào SQL Server, không thể truy cập Database.  

![image](assets/github/images/create_login_sql_server.png)

Bước 2: Tạo người dùng trong CSDL `DucQuanApp` để tài khoản vừa tạo có thể truy cập CSDL `DucQuanApp`.  

![image](assets/github/images/create_user_database.png)

Bước 3: Cấp quyền truy cập cho người dùng để có thể thao tác với dữ liệu (mặc định: đọc, ghi dữ liệu và `EXECUTE` procedure; không cấp `db_owner`).  

Bước 4: Kiểm tra lại quyền truy cập (tệp tự in danh sách vai trò của người dùng sau khi chạy).  

![image](assets/github/images/create_role_databse.png)

Vậy là đã hoàn thành cấp quyền truy cập CSDL để thao tác với phần mềm.  
Một số lệnh cấp quyền cho người dùng trong SQL Server (Dùng tham khảo cho các trường hợp phân quyền rõ ràng, giới hạn chức năng cho 1 số người): `DENY`, `GRANT`, `REVOKE`, và `ALTER ROLE`. Giải thích chi tiết sự khác nhau xem tại [docs/database/README.md mục 7](docs/database/README.md#7-phân-quyền-grant-deny-revoke-alter-role).  

### 2.7.1 GRANT - Cấp quyền cho người dùng hoặc nhóm người dùng
### 2.7.2 DENY - Từ chối quyền của người dùng cho các thao tác vs DB 
### 2.7.3 REVOKE - Thu hồi quyền của người dùng
### 2.7.4 ALTER ROLE

Bốn lệnh trên được thực hiện bằng [31_permissions_grant_deny_revoke.sql](docs/database/31_permissions_grant_deny_revoke.sql): chọn `@Action` (`GRANT`/`DENY`/`REVOKE`/`ADD_ROLE`/`DROP_ROLE`), `@Permissions`, `@ObjectName`, người dùng nhận quyền; mặc định `@DryRun = 1` chỉ in câu lệnh để kiểm tra trước. Các ví dụ gốc (`GRANT SELECT ON dbo.Users TO ducquanapp_login;`...) nằm ở cuối tệp.  

### 2.7.5 Cách truy vấn các quyền đã cấp cho tài khoản người dùng

Các truy vấn kiểm tra `vai trò` (thêm bởi `ALTER ROLE`) và `quyền` (thêm bởi `GRANT`, `DENY`, `REVOKE`) của một người dùng, của toàn CSDL hoặc trên một đối tượng như bảng `Users`: [32_query_permissions.sql](docs/database/32_query_permissions.sql).  

## 2.8 Module Chatbot: trang "Trò chuyện"

Trang **Trò chuyện** (`src/gui/chat_window.py`, client `src/services/chatbot_client.py`) gọi REST API của Chatbot (dự án `AI_chatbot`). Không cần đăng nhập lần nữa: app gửi token phiên đăng nhập hiện tại (`Authorization: Bearer <token>`); Chatbot băm SHA-256 và tra trong `dbo.AuthSessions` để biết ai đang hỏi, nên **mỗi người chỉ thấy hội thoại của mình**.

- **Đổi máy chủ Chatbot**: chỉ sửa `CHATBOT_API_URL` trong `.env` (ví dụ `http://172.16.34.250:8090`) rồi mở lại app. Các bước, cách kiểm tra và bảng lỗi: [docs/HUONG_DAN_CHATBOT.md](docs/HUONG_DAN_CHATBOT.md).
- Đăng nhập giờ **luôn cấp token**: có tích "Ghi nhớ" thì token 30 ngày, lưu ra đĩa như trước; không tích thì token 1 ngày (`SESSION_DAYS`), chỉ giữ trong bộ nhớ và bị thu hồi khi thoát app.
- CSDL: Chatbot tra token bằng procedure, chạy theo thứ tự trên CSDL của app bằng tài khoản DBA:
  - [40_table_app_schema_migrations.sql](docs/database/40_table_app_schema_migrations.sql): bảng `dbo.AppSchemaMigrations`.
  - [41_proc_chatbot_resolve_session.sql](docs/database/41_proc_chatbot_resolve_session.sql): procedure `dbo.usp_Chatbot_ResolveSession @TokenHash binary(32)` (cùng điều kiện với `get_user_by_session`; THROW `52000` nếu phiên không hợp lệ, `52001` nếu thiếu mã băm) và role `role_chatbot_auth` (chỉ có `EXECUTE` procedure này).
  - Sau đó chạy `AI_chatbot/scripts/sql/03_app_auth_login.sql` để tạo login `chatbot_auth` và thêm vào role.
- **Giao diện** (`src/gui/chat_window.py`, các khối con ở `src/gui/chat_widgets.py`): danh sách hội thoại tìm được theo tiêu đề (không cần gõ dấu) và nhóm theo ngày; ô nhập tự giãn; nút **Dừng** (hoặc Esc) khi đang trả lời; sao chép từng câu trả lời; Ctrl+N mở cuộc mới.
- **Khi có lỗi**: thông báo nằm ngay trong trang kèm nút xử lý, không bật hộp thoại. Mất kết nối thì tự thử lại trong lúc trang đang mở. Câu hỏi lỗi giữa chừng vẫn giữ phần đã nhận và có nút **Thử lại** / **Sửa câu hỏi**.
- **Hiển thị câu trả lời** (`src/gui/markdown_view.py`): Markdown được định dạng thật, không lộ ký tự `**`, `#`, `` ` ``, `$`: chữ đậm/nghiêng/gạch, tiêu đề, danh sách nhiều cấp, trích dẫn, bảng (khung kẻ, canh cột), khối code (phông Consolas, nền riêng, nhãn ngôn ngữ), công thức LaTeX `$...$`, `$$...$$`, `\(...\)`, `\[...\]` đổi sang ký hiệu Unicode (`\frac{a}{b}` → a/b, `x^2` → x², `\alpha` → α, `\sqrt{x+1}` → √(x+1)), số trích nguồn `[1]` tô màu, link http/https bấm được. Vẽ lại ngay khi đang stream (tối đa ~11 lần/giây, câu trả lời dài thì giãn ra), co giãn theo DPI và đổi màu theo Sáng/Tối. Cần gói `markdown-it-py`, `mdit-py-plugins`, `mdurl` (đã có trong `requirements.txt`).
- **Chế độ admin xem toàn bộ (chỉ để kiểm thử)**: khi server Chatbot đặt `CHAT_ADMIN_VIEW=true` và tài khoản có quyền Admin, thanh bên hiện công tắc "Xem tất cả (admin – kiểm thử)". Danh sách có tên chủ hội thoại (lấy từ `get_information_all_user`); hội thoại của người khác chỉ xem, không hỏi tiếp/đổi tên/lưu trữ. App không tự bật được chế độ này: server quyết định qua `GET /api/v1/me` (`admin_view`).
- Phía máy chủ (nơi chạy Chatbot, khởi động, tường lửa, bảo mật): `AI_chatbot/docs/HUONG_DAN.md` (mục 5 "App desktop").

# 3. Tạo 1 navigation mới

Ví dụ thêm 1 navigation có tên là `Cơ sở dữ liệu`, ta sẽ chỉnh sửa như sau.  

## 3.1 Đặt tên và hình ảnh icon của navigation mới

Ta tạo 1 tên mới cho navigation và các icon tương ứng với nó trong tệp [constants](src/utils/constants.py). Tương ứng ở vị trí tên và image như hình ảnh dưới.  

![image](assets/github/images/create_new_name_navigation.png)

## 3.2 Thêm nút bấm vào navigation

Sau khi đặt tên và có hình ảnh tương ứng, ta thêm một `NavItem` vào danh sách trong hàm `build_nav_items()` của tệp [navigation](src/gui/navigation.py). Đây là nơi **duy nhất** khai báo các trang của phần mềm, không cần sửa `main.py`.  

> Hình dưới chụp từ phiên bản cũ (khi danh sách còn nằm trong `main.py`); cấu trúc của mỗi mục vẫn như vậy.  

![image](assets/github/images/add_new_navigation.png)  

Với cấu trúc cho mỗi navigation như sau:  
```python
NavItem(
    name=DATABASE_NAV,
    icon_light="DATABASE_NAVIGATION_LIGHT_IMG",
    icon_dark="DATABASE_NAVIGATION_DARK_IMG",
    required_permissions=(PERMISSION["ADMIN"], PERMISSION["USER"]),
    frame_class=DatabasePage,
),
```

Trong đó:  

- `DATABASE_NAV`: Là tên mà ta đã khai báo trong tệp `contanst.py`  
- `icon_light - icon_dark`: Là 2 hình ảnh nút bấm cho navigation này tương ứng với chế độ sáng và tối  
- `required_permissions`: Là 1 danh sách các quyền hạn có thể được truy cập vào navigation này, những người có quyền hạn ko nằm ở đây sẽ ko thể truy cập  
- `frame_class`: Là 1 class chứa toàn bộ nội dung của navigation này, khi người dùng click vào thì nó sẽ hiển thị  
- `frame_loader` (tùy chọn, dùng thay cho `frame_class`): một hàm trả về class giao diện. Dùng cho trang **nặng** (ví dụ trang có `matplotlib`) để chỉ `import` khi người dùng mở trang, giúp phần mềm khởi động nhanh và đỡ tốn bộ nhớ:  

```python
def _load_report_page():
    from gui.report_window import ReportPage    # chỉ import khi người dùng mở trang
    return ReportPage

NavItem(
    name=REPORT_NAV,
    icon_light="...",
    icon_dark="...",
    required_permissions=(PERMISSION["ADMIN"],),
    frame_loader=_load_report_page
),
```

Thứ tự khai báo là thứ tự hiển thị; trang đầu tiên mà người dùng có quyền sẽ được mở sau khi đăng nhập.  

## 3.3 Tạo class hiển thị giao diện  

Để tạo giao diện cho `navigation`, khi người dùng nhấn vào nút thì ta sẽ tạo tệp tương ứng ở thư mục [gui](src/gui/).  
Mỗi một class giao diện thì yêu cầu sử dụng cấu trúc như sau:  
```python
from gui.base_page import BasePage
from services.database_service import MyDatabase

# Class Page nên kế thừa BasePage (BasePage kế thừa customtkinter.CTkFrame)
class HomePage(BasePage):
    """
    Tạo giao diện cho trang chủ của phần mềm
    """
    def __init__(self, parent, database_service: MyDatabase, app_context=None):
        """
        `parent` là frame cha
        `database_service` là kết nối chung (dùng qua self.db)
        `app_context` (không bắt buộc khai báo): các dịch vụ dùng chung - bộ lập lịch, phiên đăng nhập...
        """
        super().__init__(parent, database_service, app_context=app_context)
```

`BasePage` cung cấp sẵn các công cụ để trang **không bao giờ làm đơ giao diện** và không phát sinh lỗi luồng:  

| Hàm | Công dụng |
| --- | --- |
| `self.run_async(func, on_success=..., on_error=..., on_done=..., loading=True)` | Chạy `func` trong luồng nền (truy vấn CSDL, gọi mạng...). Kết quả được trả về **luồng giao diện** qua các callback. `loading=True` tự hiện/ẩn màn hình chờ. |
| `self.ui(func, *args)` | Cập nhật giao diện một cách an toàn từ luồng nền. |
| `self.later(ms, func)` / `self.debounce(key, ms, func)` | Hẹn giờ có theo dõi, tự hủy khi trang bị hủy. |
| `self.show_info / show_warning / show_error / ask_yes_no` | Hộp thoại gắn đúng cửa sổ cha. |
| `on_show()` / `on_hide()` / `cleanup()` | Được gọi khi trang hiện ra, bị che đi, hoặc khi đăng xuất/đóng phần mềm. |

Ví dụ nút bấm tải dữ liệu:  
```python
def load(self):
    self.button.configure(state="disabled")
    self.run_async(
        self.db.get_information_all_user,                       # luồng nền
        on_success=self.show_rows,                              # luồng giao diện
        on_done=lambda: self.button.configure(state="normal"),
        loading=True,
    )
```

### Ví dụ đầy đủ: trang tải dữ liệu theo trang, có tìm kiếm  

Trang dưới đây (tệp `src/gui/user_list_window.py`) hiển thị danh sách tài khoản: chỉ tải khi người dùng **mở trang lần đầu**, chia trang 50 dòng, tìm theo email bằng phím Enter, khóa nút khi đang tải và **bỏ kết quả cũ** nếu người dùng bấm nhiều lần liên tiếp. Đăng ký trang vào `build_nav_items()` như mục 3.2 (`frame_class=UserListPage`).  

```python
"""
Trang "Danh sách tài khoản": tải dữ liệu theo trang, tìm theo email, không làm đơ giao diện.
"""
import customtkinter as ctk

from gui.base_page import BasePage
from gui.widgets import create_table, replace_rows

PAGE_SIZE = 50
# (mã cột, tiêu đề, độ rộng ở tỉ lệ 100%, căn lề)
COLUMNS = (
    ("UserId", "Mã", 140, "w"),
    ("UserName", "Tên đăng nhập", 160, "w"),
    ("Email", "Email", 240, "w"),
    ("Privilege", "Quyền", 90, "center"),
    ("IsActivate", "Kích hoạt", 90, "center"),
    ("LastLoginAt", "Đăng nhập gần nhất", 170, "center"),
)


class UserListPage(BasePage):
    def __init__(self, parent, database_service, app_context=None):
        super().__init__(parent, database_service, app_context=app_context)
        self.page_number = 1
        self.total_rows = 0
        self._request_id = 0        # Chỉ hiển thị kết quả của lần tải MỚI NHẤT
        self._loaded_once = False

        # ---- Thanh công cụ ----
        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 5))
        self.ent_email = ctk.CTkEntry(toolbar, width=260, placeholder_text="Tìm theo email (Enter)")
        self.ent_email.pack(side="left")
        self.ent_email.bind("<Return>", lambda _event: self.search())
        self.btn_refresh = ctk.CTkButton(toolbar, text="Làm mới", width=90, command=self.load)
        self.btn_refresh.pack(side="left", padx=6)
        self.btn_next = ctk.CTkButton(toolbar, text="Trang sau ›", width=90,
                                      command=lambda: self.go_to(self.page_number + 1))
        self.btn_next.pack(side="right")
        self.btn_prev = ctk.CTkButton(toolbar, text="‹ Trang trước", width=90,
                                      command=lambda: self.go_to(self.page_number - 1))
        self.btn_prev.pack(side="right", padx=6)
        self.lbl_status = ctk.CTkLabel(toolbar, text="")
        self.lbl_status.pack(side="right", padx=10)

        # ---- Bảng dữ liệu ----
        self.tree, scrollbar = create_table(self, COLUMNS)
        self.tree.grid(row=1, column=0, sticky="nsew", padx=(10, 0), pady=(0, 10))
        scrollbar.grid(row=1, column=1, sticky="ns", padx=(0, 10), pady=(0, 10))
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

    # ------------------------------------------------------------------
    # Vòng đời trang
    # ------------------------------------------------------------------
    def on_show(self):
        """Lần đầu người dùng mở trang mới tải (không tải lúc khởi động phần mềm)."""
        if not self._loaded_once:
            self._loaded_once = True
            self.load()

    # ------------------------------------------------------------------
    # Tải dữ liệu
    # ------------------------------------------------------------------
    def search(self):
        self.page_number = 1
        self.load()

    def go_to(self, page_number):
        last_page = max(1, -(-self.total_rows // PAGE_SIZE))      # làm tròn lên
        if 1 <= page_number <= last_page and page_number != self.page_number:
            self.page_number = page_number
            self.load()

    def load(self):
        """Chạy trên luồng giao diện: khóa nút, gửi truy vấn sang luồng nền, trả về ngay."""
        self._request_id += 1
        request_id = self._request_id
        email = self.ent_email.get().strip() or None    # đọc widget TRƯỚC khi sang luồng nền
        self._set_busy(True)
        self.run_async(
            self._fetch, self.page_number, email,       # hàm + tham số, chạy ở luồng nền
            on_success=lambda result: self._show(request_id, result),
            on_error=self._on_error,                    # lỗi không mong muốn (mất mạng, bug...)
            on_done=lambda: self._set_busy(False),      # luôn chạy, kể cả khi lỗi
            loading=True,                               # màn hình chờ
            name="LoadUserList",
        )

    def _fetch(self, page_number, email):
        """Chạy ở LUỒNG NỀN: chỉ truy vấn và xử lý dữ liệu, KHÔNG chạm vào widget."""
        result = self.db.list_users_page(page_number, PAGE_SIZE, email=email)
        if result["success"]:
            # Chuẩn bị sẵn giá trị hiển thị ở luồng nền để luồng giao diện chỉ việc chèn
            result["rows"] = [self._to_row(user) for user in result["users"]]
        return result

    @staticmethod
    def _to_row(user):
        last_login = user.get("LastLoginAt")
        return (
            user.get("UserId"),
            user.get("UserName") or "",
            user.get("Email") or "",
            user.get("Privilege") or "",
            "Có" if user.get("IsActivate") else "Không",
            last_login.strftime("%d/%m/%Y %H:%M") if last_login else "-",
        )

    def _show(self, request_id, result):
        """Chạy trên LUỒNG GIAO DIỆN với kết quả của _fetch."""
        if request_id != self._request_id:
            return                      # Đã có lần tải mới hơn (người dùng bấm liên tục): bỏ kết quả cũ
        if not result["success"]:
            # Lỗi nghiệp vụ do procedure trả về (không tìm thấy, sai tham số...) - đã có câu tiếng Việt
            replace_rows(self.tree, [])
            self.lbl_status.configure(text="")
            self.show_warning("Danh sách tài khoản", result["message"])
            return
        self.total_rows = result["total_rows"]
        replace_rows(self.tree, result["rows"])
        last_page = max(1, -(-self.total_rows // PAGE_SIZE))
        self.lbl_status.configure(text=f"Trang {self.page_number}/{last_page} · {self.total_rows} tài khoản")

    def _on_error(self, error):
        self.show_error("Lỗi tải dữ liệu", f"Không tải được danh sách tài khoản: {error}")

    def _set_busy(self, busy):
        state = "disabled" if busy else "normal"
        for button in (self.btn_refresh, self.btn_prev, self.btn_next):
            button.configure(state=state)
```

Việc gì chạy ở luồng nào:  

| Hàm | Luồng | Được làm gì |
| --- | --- | --- |
| `load()` | Giao diện | Đọc giá trị ô nhập, khóa nút, gọi `run_async` rồi **trả về ngay** |
| `_fetch()` | Nền | Gọi CSDL, chuẩn bị dữ liệu hiển thị. **Không** đọc/ghi widget, không mở hộp thoại |
| `_show()`, `_on_error()`, `on_done` | Giao diện | Cập nhật bảng, nhãn, hộp thoại |

Những điểm cần nhớ:  

- **Hai loại lỗi**: lỗi nghiệp vụ (không tìm thấy, sai tham số...) nằm trong kết quả `result["success"] == False` kèm `result["message"]` tiếng Việt, xử lý trong `on_success`. Lỗi bất ngờ (ngoại lệ) mới đi vào `on_error`; không truyền `on_error` thì `BasePage` tự hiện hộp thoại lỗi.  
- **Đọc widget trước khi sang luồng nền** (`email = self.ent_email.get()` nằm trong `load()`), rồi truyền vào `_fetch` qua tham số của `run_async`.  
- **`_request_id`**: mỗi lần tải tăng số thứ tự; kết quả về muộn của lần tải cũ bị bỏ, nên bảng không bị "nhảy" về dữ liệu cũ.  
- **Tải trong `on_show()`** thay vì `__init__`: phần mềm khởi động nhanh, trang người dùng không mở thì không truy vấn.  
- Trang bị hủy (đăng xuất, đóng phần mềm) khi đang tải: `run_async` tự bỏ qua các callback, không cần kiểm tra.  
- Bảng tạo bằng `create_table` (tự co giãn độ rộng cột theo DPI) và cập nhật bằng `replace_rows` trong [widgets](src/gui/widgets.py).  

> [!IMPORTANT]  
> **Không** gọi `widget.configure(...)`, `messagebox...` hay `self.after(...)` từ luồng nền - Tkinter chỉ cho phép thao tác giao diện trên luồng chính. Luôn đi qua `run_async` / `self.ui`.  
> **Không** dùng `widget.grid_remove()` với widget của CustomTkinter: thư viện sẽ tự hiện lại widget đó khi cửa sổ sang màn hình có tỉ lệ DPI khác. Dùng `hide_grid_widget()` / `show_grid_widget()` trong [dpi](src/gui/dpi.py) hoặc `grid_forget()`.  

Class kế thừa trực tiếp `customtkinter.CTkFrame` với `__init__(self, parent, database_service)` như trước đây **vẫn dùng được**.  
Vì ta sử dụng `semaphore` để giới hạn số connection, nên chỉ cần `một instance MyDatabase duy nhất` cho toàn bộ app.  
Nếu tạo nhiều instance MyDatabase thì sẽ tạo nhiều semaphore độc lập và tổng giới hạn sẽ tăng theo, dẫn đến việc vượt quá số connection tối đa của SQL Server.  
Ví dụ: nếu `MyDatabase` có giới hạn `4 connection`, thì tạo 3 instance MyDatabase sẽ cho phép tối đa `12 connection` cùng lúc, vượt quá giới hạn của SQL Server.  

> Vì vậy chỉ khởi tạo 1 instance MyDatabase tại tệp main.py và truyền nó vào các giao diện khác  

Tại đây ta tạo tệp tương ứng với `database navigation` sẽ có tên là [database_window](src/gui/database_window.py). Class trong tệp này kế thừa thuộc tính là `CtkFrame` từ `Customtkinter`.  

Tùy theo giao diện mà ta sẽ tạo nó tương ứng với nhu cầu, tuy nhiên cần đúng định dạng là 1 Frame. Có thể tham khảo tại thư mục `gui` các giao diện trước đó.  

# 4. Cấu trúc mã nguồn

```
src/
├─ main.py                  Cửa sổ chính (App): ghép các thành phần, đăng nhập/đăng xuất, khay hệ thống
├─ core/                    Hạ tầng dùng chung, không chứa nghiệp vụ
│  ├─ paths.py              Xác định thư mục tài nguyên / cài đặt / dữ liệu (không phụ thuộc thư mục đang đứng)
│  ├─ env.py                Nạp tệp .env, đọc giá trị bí mật (chấp nhận dạng đã mã hóa dpapi:...)
│  ├─ ui_dispatcher.py      Đưa lời gọi từ luồng nền về luồng giao diện một cách an toàn
│  ├─ background.py         Chạy tác vụ nền và trả kết quả về luồng giao diện
│  ├─ tk_finalizers.py      Chống treo khi Python thu gom rác đối tượng Tk ở luồng nền
│  └─ context.py            AppContext: gói dịch vụ dùng chung truyền cho các trang
├─ gui/
│  ├─ navigation.py         Thanh điều hướng + DANH SÁCH CÁC TRANG (thêm trang mới ở đây)
│  ├─ base_page.py          BasePage: lớp cơ sở của mọi trang
│  ├─ dpi.py                Xử lý màn hình có tỉ lệ DPI khác nhau (kéo cửa sổ giữa hai màn hình)
│  ├─ theme.py              Giao diện chung của bảng (Treeview), tự co giãn theo DPI
│  ├─ images.py             Nạp ảnh tiết kiệm bộ nhớ
│  ├─ widgets.py            Widget dùng chung: LogBox, create_table...
│  ├─ tray_icon.py          Biểu tượng khay hệ thống
│  ├─ login_gui.py          Cửa sổ đăng nhập
│  ├─ db_setup_dialog.py    Hộp thoại "Cấu hình kết nối cơ sở dữ liệu" (lần chạy đầu tiên / đổi máy chủ)
│  ├─ home_window.py        Trang chủ (quản lý tài khoản)
│  ├─ home_sessions.py      Khung "Phiên đăng nhập" của trang chủ: ai đang đăng nhập ở đâu, lịch sử, đăng xuất từng thiết bị
│  ├─ schedule_window.py    Trang "Lập lịch" tác vụ tự động
│  ├─ database_window.py    Trang "Cơ sở dữ liệu"
│  └─ backup_page/          Các mục con: kết nối, dashboard, giám sát, quản trị, lịch backup, restore, logs
├─ schedule_work/
│  ├─ scheduler.py          Bộ lập lịch (hằng ngày / tuần / tháng / chu kỳ)
│  ├─ tasks.py              Khai báo tác vụ + lưu lịch do người dùng đặt
│  ├─ builtin_tasks.py      Các tác vụ có sẵn (thêm tác vụ mới ở đây)
│  └─ schedule_work.py      Lớp Schedule_Auto giữ cách gọi cũ
├─ services/
│  ├─ db_config.py          Cấu hình kết nối CSDL của ứng dụng (DatabaseSettings)
│  ├─ database_service.py   MyDatabase: truy cập CSDL tài khoản
│  ├─ sql_server_session.py SqlServerSession: kết nối quản trị cho trang "Cơ sở dữ liệu"
│  ├─ sql_server_monitor.py Giám sát SQL Server: Agent, job sao lưu, nhật ký lỗi, sức khỏe CSDL (chỉ đọc)
│  ├─ auth_adapter.py       Xác thực đăng nhập
│  ├─ session_watcher.py    Phần mềm đang mở tự kiểm tra phiên: bị đăng xuất từ xa thì về màn hình đăng nhập
│  ├─ notification_service.py Kho thông báo của chuông (NotificationCenter) và nguồn lấy từ Notification Server
│  ├─ notification_store.py Lưu thông báo vào CSDL (bảng UserNotifications), nạp lại lúc đăng nhập, giữ tối đa 30 ngày
│  ├─ app_notices.py        Các thông báo phần mềm tự tạo: đã cập nhật phiên bản mới, tài khoản chờ kích hoạt, thiết bị mới...
│  ├─ chatbot_client.py     Gọi REST API của Chatbot (trang "Trò chuyện")
│  ├─ email_service.py      Gửi email
│  └─ update_service.py     Kiểm tra / chạy cập nhật phần mềm
├─ utils/                   Hằng số, tài nguyên, màn hình chờ, mã hóa mật khẩu trong tệp cấu hình...
└─ logger/                  Ghi log theo ngày
tests/                      Kiểm thử tự động (xem mục 8)
.env.example                Mẫu tệp cấu hình theo máy (sao chép thành .env rồi điền giá trị thật)
```

Nơi lưu dữ liệu khi chương trình chạy:  

| Vị trí | Nội dung | Lên git? | Vào exe? |
| --- | --- | --- | --- |
| `data/` của dự án | Giá trị **mặc định** đi kèm phần mềm (ví dụ `update_information.json`). Chỉ đọc. | Có | Có |
| `%APPDATA%\DucQuan\data\` | Mọi thứ chương trình **ghi** ra: `database.json`, `email.json`, `scheduled_tasks.json`, `backup\scheduler.json`, `update_journal.json`. Riêng từng tài khoản Windows. | Không | Không |
| `%APPDATA%\DucQuan_logs\log\` | Nhật ký theo ngày. | Không | Không |
| `.env` cạnh phần mềm | Giá trị thật theo máy (tùy chọn). | Không (`.gitignore`) | Không |

# 5. Lập lịch tác vụ tự động

Mục `Lập lịch` trên thanh điều hướng (chỉ `Admin` thấy) liệt kê các tác vụ tự động của phần mềm. Với mỗi tác vụ có thể:  

- `Bật / Tắt`, chọn kiểu lịch: `Hằng ngày`, `Hằng tuần` (chọn thứ), `Hằng tháng` (chọn ngày), `Lặp theo chu kỳ` (N phút).  
- Nhập tham số riêng của tác vụ (ví dụ email người nhận).  
- `Chạy ngay` để thử mà không phải chờ tới giờ.  
- Xem lần chạy kế tiếp, lần chạy gần nhất và kết quả.  

Thiết lập được lưu vào `%APPDATA%\DucQuan\data\scheduled_tasks.json`. Tác vụ chạy khi phần mềm đang mở (kể cả lúc ẩn dưới khay hệ thống). Nếu tới giờ mà máy đang tắt/ngủ hoặc phần mềm đang đóng thì tác vụ được **chạy bù một lần** ở lần mở kế tiếp.  

Các tác vụ có sẵn:  

| Tác vụ | Mặc định | Ghi chú |
| --- | --- | --- |
| Dọn phiên đăng nhập hết hạn | Tắt, 02:00 hằng ngày | Xóa phiên hết hạn/thu hồi quá 30 ngày trong bảng `AuthSessions`. Cần quyền `DELETE` trên bảng này. |
| Dọn nhật ký (log) cũ | Bật, 00:30 hằng ngày | Tham số: số ngày lưu log. |
| Kiểm tra cập nhật phần mềm | Bật, 08:00 hằng ngày | Bỏ qua nếu chưa cấu hình máy chủ cập nhật. |
| Gửi email thống kê tài khoản | Tắt, 07:30 hằng ngày | Tham số: email người nhận. |
| Kiểm tra kết nối cơ sở dữ liệu | Tắt, mỗi 30 phút | Kết quả lỗi hiện ngay trong bảng. |

Giá trị mặc định nằm ở biến `SCHEDULE` trong tệp [constants](src/utils/constants.py).  

## 5.1 Thêm một tác vụ mới

Viết một hàm nhận `ctx` rồi thêm `TaskDefinition` vào `builtin_task_definitions()` trong tệp [builtin_tasks](src/schedule_work/builtin_tasks.py):  

```python
def export_report(ctx):                       # chạy trong LUỒNG NỀN, không chạm vào widget
    folder = ctx.param("folder")              # tham số do Admin nhập ở trang Lập lịch
    rows = ctx.database.get_information_all_user()
    ...
    return "Đã xuất 3 tệp"                    # dòng kết quả hiển thị trên giao diện (ném lỗi = thất bại)

TaskDefinition(
    key="report.export_daily",                # định danh cố định, không đổi sau khi phát hành
    title="Xuất báo cáo hằng ngày",
    description="Xuất báo cáo ra thư mục chỉ định.",
    handler=export_report,
    default_schedule=ScheduleSpec(kind="daily", time="07:30"),
    parameters=(TaskParameter("folder", "Thư mục lưu", required=True),),
    max_retries=2, retry_delay_seconds=600,   # tự thử lại khi lỗi (ví dụ mất mạng)
),
```

Một trang giao diện cũng có thể tự đăng ký tác vụ của nó: `self.context.task_manager.register(TaskDefinition(...))`.  

## 5.2 Lập lịch trực tiếp trong mã nguồn

Với công việc cố định không cần giao diện, dùng thẳng bộ lập lịch chung:  

```python
scheduler = self.context.scheduler            # hoặc app.scheduler
scheduler.add_daily_job(func, "07:30", job_id="report.daily")
scheduler.add_weekly_job(func, ["MON", "THU"], 8, 0, job_id="data.sync")
scheduler.add_monthly_job(func, 31, 17, 0, job_id="month.close")   # tháng thiếu ngày -> ngày cuối tháng
scheduler.add_interval_job(func, minutes=15, job_id="health.check")
```

Lớp cũ `Schedule_Auto` (`schedule_daily`, `start_schedule`, `stop_schedule`, `restart_schedule`) vẫn gọi được như trước và dùng chung bộ lập lịch mới.  

# 6. Cấu hình kết nối cơ sở dữ liệu và bảo vệ thông tin nhạy cảm

Nguyên tắc: **mã nguồn và kho git không chứa tài khoản hay mật khẩu nào**. Mặc định chúng chỉ tồn tại trên từng máy. Muốn người dùng tải exe về là dùng ngay thì có thể nhúng vào exe ở dạng **làm rối** (mục 6.3.0), và khi đó phải dùng tài khoản quyền tối thiểu.  

## 6.1 Thông số kết nối được lấy từ đâu

Tệp [db_config](src/services/db_config.py) nạp thông số theo thứ tự ưu tiên (nguồn trên ghi đè nguồn dưới):  

1. Biến môi trường hoặc tệp `.env` đặt cạnh phần mềm: `DB_SERVER`, `DB_NAME`, `DB_AUTH_MODE` (`sql`/`windows`), `DB_USER`, `DB_PASSWORD`, `DB_DRIVER`, `DB_MAX_CONNECTIONS`... (mẫu: [.env.example](.env.example)).  
2. Tệp của **từng máy** `%APPDATA%\DucQuan\data\database.json`, do hộp thoại `Cấu hình kết nối cơ sở dữ liệu` ghi ra. Mật khẩu trong tệp được mã hóa bằng Windows DPAPI.  
3. Tệp **mặc định đi kèm phần mềm** `data/database.json` (tùy chọn) - chỉ dành cho thông tin không bí mật, ví dụ:  
```json
{ "server": "MAYCHU\\SQLEXPRESS", "database": "DucQuanApp", "auth_mode": "windows" }
```
Mật khẩu ghi trong tệp này luôn **bị bỏ qua** (tệp có thể bị đóng gói vào exe hoặc đưa lên git).  

Ngoài ba nguồn trên còn hai nguồn do người triển khai chủ động tạo: tệp **dùng chung của cả máy** `%PROGRAMDATA%\DucQuan\database.json` (mục 6.3.1) và cấu hình **nhúng trong exe** (mục 6.3.0). Thứ tự đầy đủ, nguồn trước ghi đè nguồn sau: biến môi trường/`.env` > tệp của từng máy (`%APPDATA%`) > tệp dùng chung của cả máy > cấu hình nhúng trong exe > tệp mặc định đi kèm. Khi cấu hình nhúng hoặc tệp dùng chung được tạo ở chế độ **khóa**, tệp của từng máy và biến `DB_*` bị bỏ qua.  

Chưa có nguồn nào ở trên thì phần mềm mở hộp thoại cấu hình thay cho màn hình đăng nhập.  

## 6.2 Trên máy lập trình

Sao chép `.env.example` thành `.env`, điền `DB_SERVER`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`... Tệp `.env` đã nằm trong `.gitignore`.  
Không muốn mật khẩu nằm dạng thường trong `.env` thì mã hóa nó rồi dán chuỗi `dpapi:...` nhận được vào sau dấu `=`:  

```python
python src\utils\secret_box.py
```

## 6.3 Trên máy người dùng

Không chép `.env` hay bất kỳ tệp chứa mật khẩu nào theo bộ cài. Chọn một trong các cách:  

- **Đăng nhập bằng tài khoản Windows** (khuyến nghị khi máy thuộc domain): cấp quyền trên SQL Server cho nhóm người dùng Windows, rồi đóng gói kèm tệp `data/database.json` như ví dụ ở mục 6.1 (`"auth_mode": "windows"`). Không có mật khẩu nào để lộ.  
- **Hộp thoại cấu hình**: lần chạy đầu tiên phần mềm hỏi máy chủ, cơ sở dữ liệu, tài khoản, mật khẩu; bấm `Kiểm tra kết nối` rồi `Lưu và tiếp tục`. Thông số chỉ nằm trên máy đó, mật khẩu được mã hóa. Muốn đổi máy chủ/mật khẩu về sau: bấm `⚙ Cấu hình kết nối CSDL` trên màn hình đăng nhập (ẩn liên kết này bằng `ALLOW_DATABASE_SETUP_FROM_LOGIN = False` trong [constants](src/utils/constants.py)).  

- **Cấu hình chung cho cả máy, người dùng không cần biết mật khẩu** (nhiều người dùng, máy không thuộc domain): quản trị viên cấp cấu hình cho từng máy một lần, xem mục 6.3.1.  

Hộp thoại không bao giờ hiển thị lại mật khẩu đã lưu, và chỉ giữ mật khẩu cũ khi máy chủ lẫn tên đăng nhập không đổi.  

### 6.3.0 Hai tùy chọn không cần chạy gì trên máy client

Chọn lúc **đóng gói exe** trên máy lập trình, client chỉ tải exe về và mở:  

| | Tùy chọn 1 - hỏi người dùng | Tùy chọn 2 - nhúng sẵn trong exe |
|---|---|---|
| Cách bật | Mặc định (không có `src/core/_embedded_db.py`) | Chạy `tools/embed_db_config.py` với `ACTION = "create"` (bên dưới) trước khi đóng gói |
| Lần chạy đầu | Hộp thoại hỏi máy chủ, tài khoản, mật khẩu | Tự kết nối, không hỏi gì |
| Lưu ở đâu | `%APPDATA%\DucQuan\data\database.json`, mật khẩu mã hóa DPAPI theo tài khoản Windows | Bên trong exe, đã mã hóa |
| Đổi mật khẩu SQL | Người dùng nhập lại | Tạo lại, đóng gói, phát hành exe mới |

Bật tùy chọn 2: mở [tools/embed_db_config.py](tools/embed_db_config.py), sửa khối `THÔNG SỐ` ở đầu tệp rồi chạy tệp (nhấp đúp, nút Run của VS Code, hoặc `python tools\embed_db_config.py`). Không phải gõ tham số dòng lệnh; tệp tự chạy bằng Python của `.venv_source` (mã nguồn phần mã hóa: [db_embedded_config](src/services/db_embedded_config.py)):  

```python
ACTION = "create"                 # "create" = tạo src/core/_embedded_db.py | "show" = xem lại (che mật khẩu) | "remove" = xóa, quay về tùy chọn 1
SERVER = "MAYCHU\\SQL2022"        # mỗi dấu "\" viết thành "\\"
DATABASE = "DucQuanApp"
AUTH_MODE = "sql"                 # "sql" = tài khoản SQL | "windows" = tài khoản Windows, không có mật khẩu nào trong exe
USERNAME = "app_runtime"          # tài khoản SQL quyền tối thiểu; bỏ qua khi AUTH_MODE = "windows"
LOCKED = True                     # True = người dùng không tự cấu hình đè được
```

Mật khẩu **không** ghi vào tệp này, nên tệp đưa lên git được: với `AUTH_MODE = "sql"`, công cụ hỏi mật khẩu khi chạy (không hiện khi gõ), kiểm tra thông số giống hệt lúc phần mềm khởi động, mã hóa rồi ghi `src/core/_embedded_db.py` (đã nằm trong `.gitignore`). Lần đóng gói exe kế tiếp, PyInstaller tự đưa tệp đó vào exe. `LOCKED = True` ngăn người dùng tự cấu hình đè và ẩn liên kết `⚙ Cấu hình kết nối CSDL`; `LOCKED = False` thì người dùng vẫn có thể tự nhập cấu hình khác. Xem lại cấu hình đang nhúng (mật khẩu được che): đặt `ACTION = "show"` rồi chạy tệp; quay về tùy chọn 1: đặt `ACTION = "remove"` rồi chạy tệp.  
Hướng dẫn đầy đủ (chọn cách nào, tạo tài khoản SQL quyền tối thiểu, đổi và thu hồi mật khẩu): [docs/HUONG_DAN_KHOA_BI_MAT.md](docs/HUONG_DAN_KHOA_BI_MAT.md). Tài liệu đó cũng hướng dẫn nhúng mật khẩu email và các khóa bí mật khác bằng [tools/embed_secrets.py](tools/embed_secrets.py).  

> [!WARNING]  
> Ở tùy chọn 2, khóa giải mã buộc phải nằm trong exe, nên mật khẩu chỉ được **làm rối**: không lộ trên git, không tìm thấy bằng cách tìm chuỗi trong exe, người dùng không nhìn thấy; nhưng người biết dịch ngược exe Python vẫn lấy được. Tài khoản SQL nhúng vào exe **bắt buộc** là tài khoản quyền tối thiểu (mục 2.7). Máy thuộc domain thì đặt `AUTH_MODE = "windows"` để exe không chứa mật khẩu nào.  

### 6.3.1 Cấp cấu hình kết nối cho cả máy (`--provision-db`)

Cách này cần quản trị viên chạy lệnh trên từng máy client; không cần nếu dùng mục 6.3.0.  


Mã nguồn: [db_machine_config](src/services/db_machine_config.py).  

1. Quản trị viên tạo tệp nguồn `db_provision.json` (đã có trong `.gitignore`, **không** đóng gói theo bộ cài):  
```json
{ "server": "MAYCHU\\SQL2022", "database": "DucQuanApp", "auth_mode": "sql",
  "username": "app_runtime", "password": "..." }
```
   Không muốn ghi mật khẩu vào tệp thì bỏ trường `password` và đặt biến môi trường `DB_PROVISION_PASSWORD` cho tiến trình chạy lệnh.  
2. Trên mỗi máy, mở cmd/PowerShell bằng **Run as administrator** (hoặc chạy qua script triển khai/GPO bằng tài khoản SYSTEM):  
```python
DucQuan.exe --provision-db \\may-chu\trien-khai\db_provision.json --lock
# chạy mã nguồn: python src\main.py --provision-db D:\db_provision.json --lock
DucQuan.exe --show-machine-db       # xem lại (mật khẩu được che), không cần quyền Admin
DucQuan.exe --remove-machine-db     # gỡ cấu hình chung
```
3. Kết quả: `C:\ProgramData\DucQuan\database.json`
   - Mật khẩu được mã hóa bằng DPAPI **phạm vi máy**: mọi tài khoản Windows trên máy đó mở phần mềm là tự kết nối, không ai phải nhập mật khẩu. Chép tệp sang máy khác thì không giải mã được.
   - Thư mục được đặt quyền: chủ sở hữu và quyền ghi chỉ thuộc Administrators/SYSTEM, Users chỉ được đọc.
   - Phần mềm nhận biết tệp do quản trị viên tạo ra qua **chủ sở hữu** của tệp và thư mục. Tệp do một người dùng thường tự đặt sẵn trong `C:\ProgramData` thì bị ghi cảnh báo vào log (và bị bỏ qua nếu bật `IGNORE_UNTRUSTED_MACHINE_CONFIG`). Chi tiết: [HUONG_DAN_KHOA_BI_MAT.md mục 8.4](docs/HUONG_DAN_KHOA_BI_MAT.md#84-phần-mềm-chỉ-tin-tệp-do-quản-trị-viên-tạo-ra).
   - `--lock`: phần mềm bỏ qua cấu hình riêng của từng người dùng (`%APPDATA%`) và biến `DB_*`, đồng thời ẩn liên kết `⚙ Cấu hình kết nối CSDL`. Cấu hình hỏng thì phần mềm báo "liên hệ quản trị viên" thay vì mở hộp thoại.

Thứ tự ưu tiên khi không khóa: biến môi trường/`.env` > tệp của người dùng > **tệp chung của máy** > cấu hình nhúng trong exe (mục 6.3.0) > tệp `data/database.json` đi kèm.  

> [!IMPORTANT]  
> DPAPI bảo vệ mật khẩu khỏi việc tệp bị sao chép, sao lưu, đưa nhầm lên git hay bị tài khoản Windows khác đọc. Nó **không** chống được chính người đang đăng nhập máy đó (phần mềm chạy dưới quyền của họ thì giải mã được). Vì vậy tài khoản SQL cấp cho máy người dùng phải là tài khoản **quyền tối thiểu** (chỉ `EXECUTE` các procedure cần dùng - xem mục 2.7), không bao giờ là `sa`. Muốn người dùng hoàn toàn không cầm thông tin kết nối thì cần một máy chủ API đứng giữa phần mềm và CSDL.  

## 6.4 Trước khi đẩy mã nguồn lên git

```python
git status --short            # không được có .env, database.json, email.json, *.bak
git grep -n -i -E "password *= *['\"][^'\"]+['\"]|pwd=|secret" -- src    # không còn mật khẩu viết cứng
```

Tệp đã lỡ đưa lên git thì `.gitignore` không có tác dụng, phải gỡ hẳn khỏi kho mã. Ba tệp dưới đây là cấu hình theo máy của các bản cũ; phần mềm hiện tại không còn dùng tới bản nằm trong thư mục dự án (`app_config.json` và `login_information.json` là tệp cũ, cấu hình backup đã chuyển sang `%APPDATA%\DucQuan\data\backup\scheduler.json`):  

```python
# xóa các tệp khỏi github nhưng vẫn giữ tệp trên máy
git rm --cached -- app_config.json data/backup/scheduler.json src/config/login_information.json
# Tải lên .gitignore mới
git add .gitignore
# Commit và đẩy lên server
git commit -m "Gỡ các tệp cấu hình theo máy khỏi kho mã"
git push origin main
```

Mật khẩu từng xuất hiện trong lịch sử git phải coi là **đã lộ**: việc đầu tiên là **đổi mật khẩu đó**. Sau đó mới xóa khỏi lịch sử (cần cài `git-filter-repo`; lệnh này viết lại lịch sử nên mọi người phải clone lại kho mã):  

```python
git filter-repo --invert-paths --path app_config.json --path data/backup/scheduler.json --path src/config/login_information.json
git push --force --all
```

> [!WARNING]  
> Cách "giấu" mật khẩu bằng tệp `.pyc` (ghi trong `src/services/hide_password.txt`) **không an toàn**: tệp `.pyc` dịch ngược lại được trong vài giây. Hãy dùng `.env` hoặc hộp thoại cấu hình như trên.  

## 6.5 Khi đóng gói exe

Cấu hình đóng gói ([exe_config](assets/pyinstaller/exe_config.json)) chỉ thêm **một tệp** của thư mục `data` vào exe: `data/update_information.json`. Không thêm cả thư mục, vì trên máy lập trình thư mục này có thể có tệp chứa mật khẩu (ví dụ `db_provision.json`), dù chương trình không còn ghi gì vào đó (mọi thứ ghi ra nằm ở `%APPDATA%`). Cần đóng gói thêm một tệp mặc định thì khai báo riêng tệp đó trong `datas`. Bước kiểm tra trước khi phát hành (`update_app/tools/audit.py`) dừng lại nếu bản build chứa tệp cấu hình riêng của máy như `database.json`, `email.json`.  

## 6.6 Các nơi khác có thông tin nhạy cảm

- Trang `Cơ sở dữ liệu` dùng một phiên kết nối riêng ([sql_server_session](src/services/sql_server_session.py)) tới máy chủ do người dùng nhập ở mục `Kết nối`; mật khẩu chỉ nằm trong bộ nhớ.  
- Mật khẩu Windows/SQL của `Task Scheduler` (mục `Lịch Backup`) được mã hóa bằng DPAPI khi lưu vào `%APPDATA%\DucQuan\data\backup\scheduler.json`.  
- Tệp log không ghi mật khẩu, không ghi mã xác thực OAuth; dòng lệnh/câu SQL hiển thị ở mục `Giám sát` được che mật khẩu (`***`).  
- `OTP_HMAC_KEY` (khóa băm mã OTP) nên đặt trong `.env`, dùng cùng giá trị trên mọi máy chạy chung một CSDL.  

# 7. Màn hình có tỉ lệ hiển thị (DPI) khác nhau

Khi kéo cửa sổ giữa hai màn hình đặt tỉ lệ khác nhau (ví dụ 175% và 100%):  

- Giao diện chỉ được vẽ lại **một lần sau khi thả chuột**, không còn vẽ lại liên tục giữa lúc đang kéo.  
- Bảng (`Treeview`), thanh cuộn và biểu đồ tự co giãn theo màn hình hiện tại.  
- Chỉ phần đang hiển thị được vẽ lại ngay; các trang đang ẩn được xử lý dần ở nền.  

Khi tạo bảng mới hãy dùng `create_table()` trong [widgets](src/gui/widgets.py) để bảng tự co giãn theo DPI. Với `Canvas`/`Text` thuần Tk, dùng cỡ chữ theo điểm ảnh từ `table_font()` trong [theme](src/gui/theme.py).  

# 8. Kiểm thử

```python
python -m unittest discover -s tests -t . -v
```

- `tests/test_scheduler.py`, `tests/test_core.py`: logic lập lịch, đường dẫn, tệp `.env`, cấu hình kết nối CSDL (có mã hóa mật khẩu), CRON → schtasks... (không cần giao diện).  
- `tests/test_email_service.py`: gửi email với một máy chủ SMTP **giả** chạy ngay trong tiến trình kiểm thử (không cần mạng, không gửi thư thật).  
- `tests/test_sql_monitor.py`: lớp giám sát SQL Server với phiên kết nối **giả lập** (không cần SQL Server).  
- `tests/test_chatbot_client.py`, `tests/test_gui_chat.py`: client và trang Trò chuyện với Chatbot **giả lập** (không cần máy chủ Chatbot): mất kết nối, bấm Dừng, trả lời bị ngắt giữa chừng, thử lại...  
- `tests/test_gui_smoke.py`, `tests/test_app_smoke.py`: dựng giao diện với CSDL **giả lập** (không cần SQL Server, không đụng tới phiên đăng nhập đã lưu); các cửa sổ sẽ hiện lên vài giây rồi tự đóng.  

# 9. Gửi email

Cấu hình trong tệp `.env` (mẫu: [.env.example](.env.example)) hoặc trong tệp của máy `%APPDATA%\DucQuan\data\email.json`:  

| Biến | Ý nghĩa |
| --- | --- |
| `EMAIL_SERVICES` | `gmail`, `outlook` hoặc `internal` (máy chủ mail nội bộ) |
| `EMAIL_SENDER` | Địa chỉ gửi |
| `PASSWORD_EMAIL_SENDER` | Mật khẩu. Gmail: **Mật khẩu ứng dụng** 16 ký tự, không phải mật khẩu đăng nhập |
| `SMTP_HOST`, `SMTP_PORT` | Bắt buộc với `internal`; `gmail`/`outlook` đã có sẵn giá trị chuẩn |
| `SMTP_SECURITY` | `auto` (mặc định: cổng 465 dùng SSL, còn lại STARTTLS nếu máy chủ hỗ trợ), `starttls`, `ssl`, `none` |
| `SMTP_VERIFY_TLS` | `0` để chấp nhận chứng chỉ tự ký của máy chủ nội bộ |

Kiểm tra cấu hình mà không cần mở phần mềm:  

```python
cd src
python -m services.email_service                      # thử kết nối + đăng nhập
python -m services.email_service --to ban@congty.com  # gửi một thư thử
```

Cách dùng trong mã nguồn ([email_service](src/services/email_service.py)):  

```python
sender = InternalEmailSender()
result = sender.deliver("a@congty.com; b@congty.com", "Tiêu đề", "<p>Nội dung HTML</p>",
                        attachment_path=["bao_cao.xlsx"], cc_email="sep@congty.com")
if not result:
    print(result.error)        # lý do cụ thể: sai mật khẩu, không kết nối được, người nhận bị từ chối...

sender.send_email_async("a@congty.com", "Tiêu đề", "<p>...</p>", callback=lambda to, ok: ...)   # không chặn giao diện
```

- `deliver()`/`send_email()` chạy ngay trong luồng đang gọi (không gọi trên luồng giao diện); `send_email_async()` xếp thư vào hàng đợi của một luồng gửi mail duy nhất.  
- Chỉ lỗi tạm thời (mất kết nối, máy chủ bận) mới được thử lại; sai mật khẩu hay sai địa chỉ thì dừng ngay.  
- Chưa cấu hình thì các hàm gửi trả về thất bại **ngay lập tức** kèm tên biến còn thiếu (chức năng `Quên mật khẩu` cũng báo cho người dùng thay vì nói "đã gửi").  

## 9.1 Không dùng `.env`: cấp thông tin gửi mail mà không lộ mật khẩu

Mật khẩu email nằm trên máy người dùng thì luôn có thể bị lấy ra (kể cả khi đã mã hóa), và bị lộ là người khác gửi được thư mạo danh công ty. Hướng dẫn chi tiết: [docs/HUONG_DAN_GUI_EMAIL.md](docs/HUONG_DAN_GUI_EMAIL.md).  

| Cách | Mật khẩu email nằm ở đâu | Ghi chú |
| --- | --- | --- |
| 1. Máy chủ mail nội bộ không cần mật khẩu (SMTP relay) | Không có | Dùng được ngay: `data/email.json` với `service: internal`, không có `password`, đóng gói vào exe |
| 2. SQL Server gửi mail (Database Mail) | Chỉ trên máy chủ SQL | Phần mềm gọi procedure `usp_Mail_Send`; không dùng được với SQL Server Express |
| 3. Tệp của từng máy `%APPDATA%\DucQuan\data\email.json` | Từng máy, mã hóa DPAPI | Dùng được ngay; phải chép tệp lên từng máy |
| 4. Nhúng vào exe | Trong exe, chỉ làm rối | Chạy [tools/embed_secrets.py](tools/embed_secrets.py) trước khi đóng gói; chỉ dùng với hộp thư riêng chỉ để gửi. Xem [docs/HUONG_DAN_KHOA_BI_MAT.md](docs/HUONG_DAN_KHOA_BI_MAT.md) mục 5 |
| 5. Cấp cho từng máy | `%PROGRAMDATA%`, mã hóa DPAPI theo máy | Quản trị viên chạy `DucQuan.exe --provision-secrets <tệp>` một lần trên mỗi máy (cùng tài liệu, mục 8) |

# 10. Giám sát SQL Server

Trang `Cơ sở dữ liệu` → mục `Giám sát` (sau khi kết nối ở mục `Kết nối`). Mọi truy vấn đều **chỉ đọc**.  

| Thẻ | Trả lời câu hỏi |
| --- | --- |
| `Backup tự động` | Máy chủ có SQL Server Agent không, Agent có đang chạy không, job nào chứa lệnh sao lưu và lịch của nó; từng CSDL có đang được sao lưu theo lịch không (kể cả khi lịch nằm ở Windows Task Scheduler hay phần mềm ngoài); lịch nào **đã ngừng chạy**; tác vụ sao lưu trong Task Scheduler của máy này và kết quả lần chạy gần nhất. |
| `Lịch sử job` | Các lần chạy job của Agent, lọc theo job / chỉ lần lỗi. |
| `Nhật ký SQL Server` | Error log của SQL Server và của Agent: chọn tệp lưu trữ, lọc nhanh theo chủ đề (lỗi, sao lưu/khôi phục, đăng nhập thất bại...), tìm theo chữ, xuất CSV. |
| `Sức khỏe CSDL` | Trạng thái, dung lượng, mức dùng tệp log, DBCC CHECKDB gần nhất, trang hỏng, tùy chọn rủi ro (AUTO_CLOSE...), dung lượng trống của ổ đĩa. |
| `Đang chạy` | Các yêu cầu đang chạy, tiến độ BACKUP/RESTORE/DBCC, phiên nào đang bị chặn. |

Lưu ý:  

- **SQL Server Express không có SQL Server Agent.** Trên Express, sao lưu tự động phải dùng Windows Task Scheduler (mục `Lịch Backup`); thẻ `Backup tự động` vẫn nhận ra việc đó qua lịch sử sao lưu trong `msdb`.  
- Máy chủ **có** Agent (Standard/Enterprise/Developer): ở mục `Lịch Backup` xuất hiện nút gạt `Task Scheduler (Windows) | SQL Server Agent`; chọn `SQL Server Agent` rồi bấm `🧩 Tạo job SQL Agent` để tạo 3 job `BK_FULL/DIFF/LOG_<CSDL>` theo đúng 3 dòng CRON đã nhập (cần tài khoản sysadmin; mã nguồn ở [sql_agent_jobs](src/services/sql_agent_jobs.py)). Thẻ `Backup tự động` nhận ra các job này.  
- Một số thẻ cần quyền: `VIEW SERVER STATE` (dịch vụ, yêu cầu đang chạy), quyền đọc `msdb` (job, lịch sử sao lưu), `sysadmin`/`securityadmin` (nhật ký lỗi). Thiếu quyền ở phần nào thì phần đó hiện ghi chú, các phần khác vẫn hoạt động.  
- `Dashboard` hiển thị số liệu thật của máy chủ khi đã kết nối; chưa kết nối thì hiện dữ liệu minh họa và ghi rõ điều đó.  
- Các ngưỡng cảnh báo (số ngày không có bản FULL, số giờ không có bản LOG...) nằm ở đầu tệp [sql_server_monitor](src/services/sql_server_monitor.py).  

# 11. Chương trình chạy nền dưới khay hệ thống

Bấm nút `X` của cửa sổ chính **không thoát** phần mềm mà thu nó xuống khay hệ thống, để các tác vụ đã lập lịch tiếp tục chạy; tiến trình vì thế vẫn có trong Task Manager. Muốn thoát hẳn: bấm chuột phải vào biểu tượng ở khay → `Đóng chương trình`. Muốn nút `X` thoát hẳn luôn: đặt `CLOSE_BUTTON_ACTION = "exit"` trong tệp [constants](src/utils/constants.py).  

Khi lập trình bằng VS Code, mục `Python (n)` trong Task Manager thường **không phải** phần mềm này mà là máy chủ kiểm tra mã của extension Pylint (mỗi thư mục trong workspace chiếm 2 tiến trình, bộ nhớ tăng dần theo số tệp đã mở). Giải phóng bằng lệnh `Pylint: Restart Server` trong Command Palette.  

# 12. Đóng gói và cập nhật phần mềm tự động

Phần mềm tự tải ngầm bản mới và cài khi người dùng tắt phần mềm, người dùng không phải thao tác gì. Phần việc nặng do `Updater.exe` (mã nguồn ở [update_app](update_app/README.md)) đảm nhận: kiểm chữ ký số, kiểm SHA-256, thay tệp có nhật ký, chạy thử bản mới và tự quay về bản cũ khi lỗi.

Mỗi lần ra phiên bản mới:

1. Build `DucQuan.exe` bằng auto-py-to-exe (`assets/pyinstaller/exe_config.json`) → thư mục `output`.
2. Phát hành: mở [update_app/run_publish.py](update_app/run_publish.py), xem lại khối `THÔNG SỐ` ở đầu tệp rồi chạy tệp (nhấp đúp, nút Run của VS Code, hoặc `python update_app\run_publish.py`). Không phải gõ tham số dòng lệnh:

   ```python
   VERSION = ""                              # "" = tự tăng số cuối của bản đang phát hành (0.0.21 -> 0.0.22)
   BUILD_DIR = "../output"                   # thư mục chứa DucQuan.exe vừa build (tính từ thư mục update_app)
   RELEASE_ROOT = "//fileserver/releases"    # nơi phát hành nhìn từ máy này, tức nơi công cụ GHI tệp vào
   NOTES = ""                                # "" = được hỏi khi chạy
   FORCE_RESTART = False                     # True = bản vá khẩn: phần mềm đang mở tự khởi động lại để cài
   CONFIRM = True                            # True = in bảng tóm tắt rồi hỏi "Phát hành? [y/N]"
   ```

3. Máy mới: nhấp đúp `<nơi phát hành>\DucQuan\DucQuan-Setup.exe`.

Các công cụ khác dùng cùng một cách "sửa thông số ở đầu tệp rồi chạy": `update_app\run_keygen.py` (tạo khóa ký, một lần), `update_app\build_exe.py` (đóng gói `Updater.exe` và `DucQuan-Setup.exe`), `update_app\run_audit.py` (rà bản build tìm bí mật lọt vào), `update_server\server.py` (máy chủ cập nhật qua HTTP). Ý nghĩa từng thông số và ví dụ theo tình huống: [docs/HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md](docs/HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md).

Làm lần đầu, từng bước một (khóa ký, đưa bản cập nhật qua thư mục chung hoặc máy chủ nhỏ [update_server](update_server/README.md)): xem [docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md](docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md).

Bản vá khẩn, thu hồi bản lỗi, cài cho máy mới và xử lý sự cố: xem [docs/HUONG_DAN_CAP_NHAT_PHAN_MEM.md](docs/HUONG_DAN_CAP_NHAT_PHAN_MEM.md).

> [!QUESTION]  
> ❓ Các câu hỏi thường gặp  