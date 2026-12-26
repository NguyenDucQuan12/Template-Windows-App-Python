# Giải thích mã nguồn từng dòng

Bộ tài liệu này đi qua mã nguồn của dự án theo từng đoạn ngắn: mỗi đoạn được chép lại, kèm chú thích cho từng dòng
và một lời giải thích vì sao viết như vậy. Nó dành cho người muốn hiểu sâu trước khi sửa. Nếu bạn chỉ cần biết
"làm việc X thế nào", hãy đọc các hướng dẫn ở [`docs/`](../README.md) trước.

Bộ tài liệu gồm 41 tệp, khoảng 65,479 dòng, giải thích 142 tệp mã nguồn.

## Cách đọc một tài liệu

Mỗi tài liệu có cùng một khuôn:

1. **Bảng đầu tài liệu**: các tệp mã nguồn được nói tới và số dòng của từng tệp.
2. **Vai trò** và **Bản đồ tệp** của từng tệp: tệp làm gì, hàm nào nằm ở dòng nào.
3. **Các khối `Dòng A–B`**: đoạn mã đúng như trong tệp, thêm chú thích sau dấu `◄`. Phần văn bên dưới khối trả lời
   câu hỏi "vì sao", nêu ví dụ và các bẫy thường gặp.
4. **Tóm tắt luồng chạy** và **Lưu ý khi sửa tệp này** ở cuối mỗi tệp.

Ví dụ một khối:

````markdown
### Dòng 12–14 — `env_text()`: đọc một biến dạng chữ

```python
def env_text(name: str, default: str = "") -> str:
    value = os.environ.get(name)          # ◄ None nếu biến không tồn tại
    return default if value is None else value.strip()
```
````

Chú thích `# ◄ ...` (với SQL là `-- ◄ ...`, với JSON là `// ◄ ...`) **không có** trong mã nguồn thật; nó chỉ là lời
giải thích viết thêm trong tài liệu.

## Danh mục

Nên đọc theo thứ tự các nhóm dưới đây. Trong mỗi nhóm, tài liệu đứng trước là nền cho tài liệu đứng sau.

### Nền tảng và khởi động

| Tài liệu | Nội dung | Tệp được giải thích |
|---|---|---|
| [02_core.md](02_core.md) | Hạ tầng lõi (src/core) và ghi nhật ký | [`core/__init__.py`](../../src/core/__init__.py), [`core/paths.py`](../../src/core/paths.py), [`core/env.py`](../../src/core/env.py), [`core/context.py`](../../src/core/context.py), [`core/ui_dispatcher.py`](../../src/core/ui_dispatcher.py), [`core/background.py`](../../src/core/background.py), [`core/tk_finalizers.py`](../../src/core/tk_finalizers.py), [`logger/logger.py`](../../src/logger/logger.py) |
| [03_utils.md](03_utils.md) | Tiện ích dùng chung (src/utils) | [`utils/resource.py`](../../src/utils/resource.py), [`utils/utils.py`](../../src/utils/utils.py), [`utils/check_running.py`](../../src/utils/check_running.py), [`utils/secret_box.py`](../../src/utils/secret_box.py), [`utils/secure_session_store.py`](../../src/utils/secure_session_store.py), [`utils/device_info.py`](../../src/utils/device_info.py) |
| [05_main.md](05_main.md) | Điểm khởi động và cửa sổ chính (src/main.py) | [`main.py`](../../src/main.py) |

### Giao diện

| Tài liệu | Nội dung | Tệp được giải thích |
|---|---|---|
| [04_gui_ha_tang.md](04_gui_ha_tang.md) | Hạ tầng giao diện (BasePage, bảng, DPI, khay hệ thống, màn chờ) | [`gui/base_page.py`](../../src/gui/base_page.py), [`gui/widgets.py`](../../src/gui/widgets.py), [`gui/images.py`](../../src/gui/images.py), [`gui/theme.py`](../../src/gui/theme.py), [`gui/dpi.py`](../../src/gui/dpi.py), [`gui/app_toplevel.py`](../../src/gui/app_toplevel.py) |
| [04b_gui_khay_va_man_hinh_cho.md](04b_gui_khay_va_man_hinh_cho.md) | Biểu tượng khay hệ thống và màn hình chờ (src/gui/tray_icon.py, src/utils) | [`gui/tray_icon.py`](../../src/gui/tray_icon.py), [`utils/modal_loading.py`](../../src/utils/modal_loading.py), [`utils/loading_gif.py`](../../src/utils/loading_gif.py) |
| [06a_gui_dang_nhap.md](06a_gui_dang_nhap.md) | Giao diện đăng nhập (cửa sổ LoginWindow) | [`gui/login_gui.py`](../../src/gui/login_gui.py) |
| [06b_gui_trang_chu.md](06b_gui_trang_chu.md) | Trang chủ: quản lý tài khoản và phiên đăng nhập (src/gui/home_window.py, src/gui/home_sessions.py) | [`gui/home_window.py`](../../src/gui/home_window.py), [`gui/home_sessions.py`](../../src/gui/home_sessions.py) |
| [06c_gui_dieu_huong_thong_bao.md](06c_gui_dieu_huong_thong_bao.md) | Điều hướng, giao diện sáng/tối, thanh trên cùng và chuông thông báo (src/gui, src/utils/constants.py) | [`utils/constants.py`](../../src/utils/constants.py), [`gui/navigation.py`](../../src/gui/navigation.py), [`gui/appearance.py`](../../src/gui/appearance.py), [`gui/top_bar.py`](../../src/gui/top_bar.py), [`gui/notification_bell.py`](../../src/gui/notification_bell.py) |
| [07a_gui_cau_hinh_csdl_lap_lich.md](07a_gui_cau_hinh_csdl_lap_lich.md) | Hộp thoại cấu hình CSDL, trang Cơ sở dữ liệu, trang Lập lịch | [`gui/db_setup_dialog.py`](../../src/gui/db_setup_dialog.py), [`gui/database_window.py`](../../src/gui/database_window.py), [`gui/schedule_window.py`](../../src/gui/schedule_window.py) |
| [08a_gui_tro_chuyen.md](08a_gui_tro_chuyen.md) | Trang Trò chuyện (giao diện) | [`gui/chat_window.py`](../../src/gui/chat_window.py), [`gui/chat_widgets.py`](../../src/gui/chat_widgets.py) |
| [08b_markdown_va_chatbot_client.md](08b_markdown_va_chatbot_client.md) | Hiển thị Markdown và máy khách Chatbot | [`gui/markdown_view.py`](../../src/gui/markdown_view.py), [`services/chatbot_client.py`](../../src/services/chatbot_client.py) |

### Trang Cơ sở dữ liệu (sao lưu, giám sát SQL Server)

| Tài liệu | Nội dung | Tệp được giải thích |
|---|---|---|
| [07b_gui_backup_khung_nho.md](07b_gui_backup_khung_nho.md) | Trang backup: phần khung chung và các mục nhỏ | [`gui/backup_page/__init__.py`](../../src/gui/backup_page/__init__.py), [`gui/backup_page/base.py`](../../src/gui/backup_page/base.py), [`gui/backup_page/connection_frame.py`](../../src/gui/backup_page/connection_frame.py), [`gui/backup_page/databases_frame.py`](../../src/gui/backup_page/databases_frame.py), [`gui/backup_page/logs_frame.py`](../../src/gui/backup_page/logs_frame.py), [`utils/app_config.py`](../../src/utils/app_config.py) |
| [09a_backup_schedule_frame.md](09a_backup_schedule_frame.md) | Trang backup: mục Lịch Backup | [`gui/backup_page/schedule_frame.py`](../../src/gui/backup_page/schedule_frame.py) |
| [09b_backup_dashboard_frame.md](09b_backup_dashboard_frame.md) | Trang backup: mục Tổng quan | [`gui/backup_page/dashboard_frame.py`](../../src/gui/backup_page/dashboard_frame.py) |
| [10a_backup_monitor_frame.md](10a_backup_monitor_frame.md) | Trang backup: mục Giám sát SQL Server | [`gui/backup_page/monitor_frame.py`](../../src/gui/backup_page/monitor_frame.py) |
| [10b_backup_restore_frame.md](10b_backup_restore_frame.md) | Trang backup: mục Khôi phục | [`gui/backup_page/restore_frame.py`](../../src/gui/backup_page/restore_frame.py) |
| [11a_backup_database_admin_frame.md](11a_backup_database_admin_frame.md) | Trang backup: mục Quản trị CSDL | [`gui/backup_page/database_admin_frame.py`](../../src/gui/backup_page/database_admin_frame.py) |
| [11b_sql_agent_va_phien_sql.md](11b_sql_agent_va_phien_sql.md) | SQL Agent job, phiên kết nối quản trị và giới hạn kết nối | [`services/sql_agent_jobs.py`](../../src/services/sql_agent_jobs.py), [`services/sql_server_session.py`](../../src/services/sql_server_session.py), [`utils/db_concurrency.py`](../../src/utils/db_concurrency.py) |
| [13a_sql_server_monitor.md](13a_sql_server_monitor.md) | Giám sát SQL Server (thu thập số liệu) | [`services/sql_server_monitor.py`](../../src/services/sql_server_monitor.py) |

### Dịch vụ: CSDL, xác thực, khóa bí mật, email, thông báo

| Tài liệu | Nội dung | Tệp được giải thích |
|---|---|---|
| [12a_database_service.md](12a_database_service.md) | Lớp truy cập CSDL (MyDatabase) | [`services/database_service.py`](../../src/services/database_service.py) |
| [12b_xac_thuc.md](12b_xac_thuc.md) | Xác thực: bộ nối đăng nhập, băm mật khẩu và theo dõi phiên | [`services/auth_adapter.py`](../../src/services/auth_adapter.py), [`services/hash.py`](../../src/services/hash.py), [`services/session_watcher.py`](../../src/services/session_watcher.py) |
| [12c_dich_vu_thong_bao.md](12c_dich_vu_thong_bao.md) | Dịch vụ thông báo: kho dùng chung và nguồn từ Notification Server | [`services/notification_service.py`](../../src/services/notification_service.py) |
| [12d_khoa_bi_mat.md](12d_khoa_bi_mat.md) | Khóa bí mật: kho khóa, lệnh cấp khóa và cấu hình nhúng trong exe | [`services/secret_store.py`](../../src/services/secret_store.py), [`services/secret_cli.py`](../../src/services/secret_cli.py), [`services/db_embedded_config.py`](../../src/services/db_embedded_config.py), [`tools/_runner.py`](../../tools/_runner.py), [`tools/embed_secrets.py`](../../tools/embed_secrets.py), [`tools/embed_db_config.py`](../../tools/embed_db_config.py) |
| [12e_email_service.md](12e_email_service.md) | Dịch vụ gửi email (src/services/email_service.py) | `services/email_service.py` (giải thích theo từng hàm) |
| [12f_luu_thong_bao.md](12f_luu_thong_bao.md) | Lưu thông báo vào CSDL và các thông báo phần mềm tự tạo | [`services/notification_store.py`](../../src/services/notification_store.py), [`services/app_notices.py`](../../src/services/app_notices.py) |
| [14a_cau_hinh_csdl.md](14a_cau_hinh_csdl.md) | Cấu hình kết nối CSDL: theo người dùng và theo máy | [`services/db_config.py`](../../src/services/db_config.py), [`services/db_machine_config.py`](../../src/services/db_machine_config.py) |
| [14c_test_database_load.md](14c_test_database_load.md) | Công cụ đo tải tầng cơ sở dữ liệu (test_database_load.py) | [`services/test_database_load.py`](../../src/services/test_database_load.py) |

### Lập lịch

| Tài liệu | Nội dung | Tệp được giải thích |
|---|---|---|
| [15a_lap_lich.md](15a_lap_lich.md) | Bộ lập lịch và trình quản lý tác vụ | [`schedule_work/scheduler.py`](../../src/schedule_work/scheduler.py), [`schedule_work/tasks.py`](../../src/schedule_work/tasks.py) |
| [15b_tac_vu_va_oauth.md](15b_tac_vu_va_oauth.md) | Tác vụ dựng sẵn và đăng nhập Google/Facebook | [`schedule_work/builtin_tasks.py`](../../src/schedule_work/builtin_tasks.py), [`schedule_work/schedule_work.py`](../../src/schedule_work/schedule_work.py), [`auth/google_auth.py`](../../src/auth/google_auth.py), [`auth/facebook_auth.py`](../../src/auth/facebook_auth.py) |

### Cập nhật tự động và phát hành

| Tài liệu | Nội dung | Tệp được giải thích |
|---|---|---|
| [14b_update_service.md](14b_update_service.md) | Phía phần mềm chính của việc cập nhật tự động | [`services/update_service.py`](../../src/services/update_service.py) |
| [16a_updater_loi.md](16a_updater_loi.md) | Updater.exe: cấu hình, bản kê khai, chữ ký, nguồn tải, tiện ích tệp và Windows | [`update_app/updater/__init__.py`](../../update_app/updater/__init__.py), [`update_app/updater/__main__.py`](../../update_app/updater/__main__.py), [`update_app/updater_entry.py`](../../update_app/updater_entry.py), [`update_app/setup_entry.py`](../../update_app/setup_entry.py), [`update_app/updater/errors.py`](../../update_app/updater/errors.py), [`update_app/updater/config.py`](../../update_app/updater/config.py), [`update_app/updater/manifest.py`](../../update_app/updater/manifest.py), [`update_app/updater/signing.py`](../../update_app/updater/signing.py), [`update_app/updater/source.py`](../../update_app/updater/source.py), [`update_app/updater/fsutil.py`](../../update_app/updater/fsutil.py), [`update_app/updater/winapi.py`](../../update_app/updater/winapi.py) |
| [16b_updater_tai_cai_dat.md](16b_updater_tai_cai_dat.md) | Updater.exe: tải gói, cài đặt và khôi phục | [`update_app/updater/stage.py`](../../update_app/updater/stage.py), [`update_app/updater/apply.py`](../../update_app/updater/apply.py) |
| [16c_updater_cli_cai_dat_kiem_tra.md](16c_updater_cli_cai_dat_kiem_tra.md) | Updater.exe: dòng lệnh, trình cài lần đầu và công cụ soi bản build | [`update_app/updater/cli.py`](../../update_app/updater/cli.py), [`update_app/updater/install.py`](../../update_app/updater/install.py), [`update_app/tools/audit.py`](../../update_app/tools/audit.py) |
| [16d_phat_hanh_va_may_chu_cap_nhat.md](16d_phat_hanh_va_may_chu_cap_nhat.md) | Phát hành phiên bản và máy chủ cập nhật (update_app, update_server) | [`update_app/run_keygen.py`](../../update_app/run_keygen.py), [`update_app/run_audit.py`](../../update_app/run_audit.py), [`update_app/run_publish.py`](../../update_app/run_publish.py), [`update_app/launcher.py`](../../update_app/launcher.py), [`update_app/build_exe.py`](../../update_app/build_exe.py), [`update_app/tools/keygen.py`](../../update_app/tools/keygen.py), [`update_app/tools/publish.py`](../../update_app/tools/publish.py), [`update_server/server.py`](../../update_server/server.py) |

### Công cụ, kiểm thử và SQL

| Tài liệu | Nội dung | Tệp được giải thích |
|---|---|---|
| [17a_cong_cu_skill.md](17a_cong_cu_skill.md) | Công cụ của skill Claude (.claude/skills/python-windows-app-template/scripts) | [`new_app.py`](../../.claude/skills/python-windows-app-template/scripts/new_app.py), [`run_checks.py`](../../.claude/skills/python-windows-app-template/scripts/run_checks.py), [`check_sql_conflicts.py`](../../.claude/skills/python-windows-app-template/scripts/check_sql_conflicts.py), [`template_changes.py`](../../.claude/skills/python-windows-app-template/scripts/template_changes.py) |
| [17b_cong_cu_tai_lieu_va_dong_goi.md](17b_cong_cu_tai_lieu_va_dong_goi.md) | Công cụ tài liệu, cấu hình đóng gói và mã ví dụ | [`docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py`](../../docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py), [`assets/pyinstaller/exe_config.json`](../../assets/pyinstaller/exe_config.json), [`assets/pyinstaller/exe_config_updater.json`](../../assets/pyinstaller/exe_config_updater.json), [`docs/vi_du/them_trang/report_window.py`](../../docs/vi_du/them_trang/report_window.py), [`docs/vi_du/them_trang/test_gui_report.py`](../../docs/vi_du/them_trang/test_gui_report.py) |
| [18_kiem_thu.md](18_kiem_thu.md) | Bộ kiểm thử (tests/, update_app/tests/) | `tests/`, `update_app/tests/` (tóm tắt theo tệp, không chép từng dòng) |
| [19a_sql_co_so_va_bang.md](19a_sql_co_so_va_bang.md) | Script SQL (1): tạo CSDL, các bảng, tài khoản quản trị đầu tiên, chạy tất cả | [`00_create_database.sql`](../../docs/database/00_create_database.sql), [`01_table_users.sql`](../../docs/database/01_table_users.sql), [`02_table_user_profiles.sql`](../../docs/database/02_table_user_profiles.sql), [`03_table_auth_sessions.sql`](../../docs/database/03_table_auth_sessions.sql), [`04_table_user_otp.sql`](../../docs/database/04_table_user_otp.sql), [`05_table_user_external_login.sql`](../../docs/database/05_table_user_external_login.sql), [`06_seed_admin_user.sql`](../../docs/database/06_seed_admin_user.sql), [`07_table_auth_session_activity.sql`](../../docs/database/07_table_auth_session_activity.sql), [`08_table_user_notifications.sql`](../../docs/database/08_table_user_notifications.sql), [`40_table_app_schema_migrations.sql`](../../docs/database/40_table_app_schema_migrations.sql), [`99_run_all.sql`](../../docs/database/99_run_all.sql) |
| [19b_sql_thu_tuc_tai_khoan_1.md](19b_sql_thu_tuc_tai_khoan_1.md) | Script SQL (2): thủ tục đọc tài khoản, đăng ký, đăng nhập bằng tài khoản ngoài, sửa hồ sơ | [`10_proc_user_get.sql`](../../docs/database/10_proc_user_get.sql), [`11_proc_user_list.sql`](../../docs/database/11_proc_user_list.sql), [`12_proc_user_register_local.sql`](../../docs/database/12_proc_user_register_local.sql), [`13_proc_user_login_external.sql`](../../docs/database/13_proc_user_login_external.sql), [`14_proc_user_update_profile.sql`](../../docs/database/14_proc_user_update_profile.sql) |
| [19c_sql_thu_tuc_tai_khoan_2.md](19c_sql_thu_tuc_tai_khoan_2.md) | Script SQL (3): thủ tục xóa tài khoản, liên kết/gỡ tài khoản ngoài, kích hoạt, đổi trạng thái, đổi email | [`15_proc_user_delete.sql`](../../docs/database/15_proc_user_delete.sql), [`16_proc_user_link_external.sql`](../../docs/database/16_proc_user_link_external.sql), [`17_proc_user_unlink_external.sql`](../../docs/database/17_proc_user_unlink_external.sql), [`18_proc_user_activate.sql`](../../docs/database/18_proc_user_activate.sql), [`19_proc_user_set_status.sql`](../../docs/database/19_proc_user_set_status.sql), [`20_proc_user_change_email.sql`](../../docs/database/20_proc_user_change_email.sql) |
| [19d_sql_thu_tuc_tai_khoan_3_va_phan_quyen.md](19d_sql_thu_tuc_tai_khoan_3_va_phan_quyen.md) | Script SQL (4): thủ tục mật khẩu và đăng nhập, khóa tài khoản, phiên Chatbot, tài khoản SQL và phân quyền | [`21_proc_user_get_local_credentials.sql`](../../docs/database/21_proc_user_get_local_credentials.sql), [`22_proc_user_record_local_login.sql`](../../docs/database/22_proc_user_record_local_login.sql), [`23_proc_user_set_password.sql`](../../docs/database/23_proc_user_set_password.sql), [`24_proc_user_deactivate.sql`](../../docs/database/24_proc_user_deactivate.sql), [`25_proc_update_last_login_at.sql`](../../docs/database/25_proc_update_last_login_at.sql), [`41_proc_chatbot_resolve_session.sql`](../../docs/database/41_proc_chatbot_resolve_session.sql), [`30_create_login_and_user.sql`](../../docs/database/30_create_login_and_user.sql), [`31_permissions_grant_deny_revoke.sql`](../../docs/database/31_permissions_grant_deny_revoke.sql), [`32_query_permissions.sql`](../../docs/database/32_query_permissions.sql) |

### Mức độ chi tiết

| Loại | Cách giải thích |
|---|---|
| Mã Python của phần mềm, của Updater, công cụ phát hành, công cụ của skill | Từng dòng, theo khối `Dòng A–B` |
| Script SQL trong `docs/database/` (30 tệp) | Từng dòng (`19a`–`19d`) |
| Hai tệp cấu hình đóng gói `assets/pyinstaller/*.json` | Từng dòng (`17b`) |
| `src/services/email_service.py` | Theo từng hàm (`12e`); máy kiểm tra không so tự động tệp này |
| Bộ kiểm thử (`tests/`, `update_app/tests/`) | Tóm tắt theo tệp: bảo vệ điều gì, dựng thế nào, ca nào đáng chú ý (`18`) |

Tệp không có trong bộ tài liệu: ảnh, tệp dữ liệu mặc định trong `data/`, và các hướng dẫn `.md` khác.

## Giữ tài liệu khớp với mã nguồn

Tài liệu chép lại mã, nên mỗi lần sửa mã thì đoạn chép sẽ cũ đi. Tệp
[`kiem_tra_tai_lieu.py`](kiem_tra_tai_lieu.py) so từng khối với mã nguồn hiện tại:

```powershell
python docs\giai_thich_ma_nguon\kiem_tra_tai_lieu.py                      # kiểm tra mọi tài liệu
python docs\giai_thich_ma_nguon\kiem_tra_tai_lieu.py 12a_database_service.md   # chỉ một tài liệu
```

Kết quả `KHỚP HẾT.` và mã thoát 0 nghĩa là mọi khối còn đúng. Các lời báo khác:

| Lời báo | Ý nghĩa | Cách xử lý |
|---|---|---|
| `[LỆCH SỐ DÒNG]` | Nội dung khối còn đúng, nhưng đoạn mã đã chuyển sang dòng khác (do thêm/bớt dòng ở chỗ khác) | Đặt `TU_SUA_SO_DONG = True` ở đầu `kiem_tra_tai_lieu.py`, chạy lại, rồi đặt về `False` |
| `[KHÁC NỘI DUNG]` | Mã trong khối không còn giống mã nguồn; lời báo chỉ ra dòng khác nhau đầu tiên | Sửa khối cho khớp và viết lại chú thích, phần văn cho đúng hành vi mới |
| `[CHƯA GIẢI THÍCH]` | Có dòng mã chưa nằm trong khối nào (thường là hàm mới) | Thêm khối cho các dòng đó |
| `[THIẾU TỆP]` | Tiêu đề cấp 2 nêu một tệp không còn trong dự án (đã đổi tên hoặc xóa) | Sửa đường dẫn ở tiêu đề, hoặc bỏ phần đó khỏi tài liệu |
| `[GHI CHÚ]` | Tài liệu không có khối `Dòng A–B` nào (`12e`, `18`) | Không phải lỗi |

Ba thông số ở đầu tệp kiểm tra (sửa trong tệp rồi chạy, không có tham số dòng lệnh ngoài tên tài liệu):

| Thông số | Mặc định | Tác dụng |
|---|---|---|
| `TU_SUA_SO_DONG` | `False` | `True`: tự ghi lại số dòng mới vào tiêu đề của các khối chỉ lệch số dòng |
| `KIEM_TRA_DO_PHU` | `True` | Báo cả những dòng mã chưa có khối nào giải thích |
| `TEP_KHONG_DOC` | `email_service.py` | Các tệp không được mở để so |

`run_checks.py` của skill cũng chạy máy kiểm tra này và **nhắc** khi có đoạn lệch; lời nhắc không làm bước kiểm tra
bị tính là lỗi.

### Quy ước khi viết thêm

- Tiêu đề cấp 2 chứa đường dẫn tệp tính từ gốc dự án, đặt trong dấu `` ` ``: ``## `src/core/env.py` ``.
- Tiêu đề cấp 3 bắt đầu bằng `Dòng A–B`, ngay sau đó là một khối mã đúng bằng các dòng A..B của tệp.
- Chú thích đặt sau `# ◄` ở cuối dòng, hoặc thành một dòng riêng chỉ có chú thích. Không sửa chữ nào của mã.
- Mỗi khối khoảng 40 dòng trở xuống; hàm dài thì chia thành nhiều phần.
- Phần văn nói về hành vi hiện tại của mã. Điều gì đã chạy thử thật thì ghi là đã thử; điều gì chỉ suy ra từ mã thì
  ghi rõ là chưa thử.

Giới hạn của máy kiểm tra: nó chỉ so **mã trong khối**, không đọc được phần văn. Sau khi sửa hành vi của một hàm, hãy
đọc lại cả đoạn giải thích bên dưới khối đó. Một tệp nằm ngay ở gốc dự án (không có thư mục) bị đổi tên cũng không
được báo `[THIẾU TỆP]`.
