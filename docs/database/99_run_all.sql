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

-- ===== THAM SỐ SQLCMD (sửa ở đây) ===================================================
:setvar ScriptDir "D:\Project\Window_App_Template\docs\database"
:setvar DatabaseName "DucQuanApp"
-- =====================================================================================

:on error exit

-- Báo cho các tệp con biết CSDL đích (đọc lại bằng SESSION_CONTEXT trong chốt an toàn).
EXEC sys.sp_set_session_context @key = N'TemplateApp.TargetDatabase', @value = N'$(DatabaseName)';
GO

PRINT N'===== 00 Tạo CSDL =====';
:r "$(ScriptDir)\00_create_database.sql"

-- USE chấp nhận biến SQLCMD (thay thế văn bản trước khi gửi tới SQL Server).
USE [$(DatabaseName)];
GO

PRINT N'===== 01-05, 07-08 Tạo bảng =====';
:r "$(ScriptDir)\01_table_users.sql"
:r "$(ScriptDir)\02_table_user_profiles.sql"
:r "$(ScriptDir)\03_table_auth_sessions.sql"
:r "$(ScriptDir)\04_table_user_otp.sql"
:r "$(ScriptDir)\05_table_user_external_login.sql"
:r "$(ScriptDir)\07_table_auth_session_activity.sql"
:r "$(ScriptDir)\08_table_user_notifications.sql"

PRINT N'===== 06 Tài khoản Admin ban đầu (tùy chọn) =====';
:r "$(ScriptDir)\06_seed_admin_user.sql"

PRINT N'===== 10-25 Stored procedure =====';
:r "$(ScriptDir)\10_proc_user_get.sql"
:r "$(ScriptDir)\11_proc_user_list.sql"
:r "$(ScriptDir)\12_proc_user_register_local.sql"
:r "$(ScriptDir)\13_proc_user_login_external.sql"
:r "$(ScriptDir)\14_proc_user_update_profile.sql"
:r "$(ScriptDir)\15_proc_user_delete.sql"
:r "$(ScriptDir)\16_proc_user_link_external.sql"
:r "$(ScriptDir)\17_proc_user_unlink_external.sql"
:r "$(ScriptDir)\18_proc_user_activate.sql"
:r "$(ScriptDir)\19_proc_user_set_status.sql"
:r "$(ScriptDir)\20_proc_user_change_email.sql"
:r "$(ScriptDir)\21_proc_user_get_local_credentials.sql"
:r "$(ScriptDir)\22_proc_user_record_local_login.sql"
:r "$(ScriptDir)\23_proc_user_set_password.sql"
:r "$(ScriptDir)\24_proc_user_deactivate.sql"
:r "$(ScriptDir)\25_proc_update_last_login_at.sql"

-- (Tùy chọn) tài khoản đăng nhập cho phần mềm - nhớ đổi @Password trong tệp trước:
-- :r "$(ScriptDir)\30_create_login_and_user.sql"

-- (Tùy chọn) module Chatbot, khi Chatbot dùng APP_AUTH_METHOD=procedure:
-- :r "$(ScriptDir)\40_table_app_schema_migrations.sql"
-- :r "$(ScriptDir)\41_proc_chatbot_resolve_session.sql"

-- Dọn SESSION_CONTEXT để các tệp chạy riêng sau đó trong cùng cửa sổ dùng lại @DatabaseName của chúng.
EXEC sys.sp_set_session_context @key = N'TemplateApp.TargetDatabase', @value = NULL;
GO
PRINT N'===== HOÀN TẤT =====';
GO
