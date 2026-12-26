---
name: python-windows-app-template
description: Dùng khi tạo hoặc mở rộng phần mềm Windows Python (CustomTkinter + SQL Server) theo mẫu Template-Windows-App-Python: thêm trang, nghiệp vụ, bảng/procedure CSDL, script SQL cho SSMS, test, đóng gói exe, phát hành phiên bản và cập nhật tự động (Updater.exe, update_app), cập nhật app theo mẫu, cập nhật skill.
---

# Xây dựng app Windows theo dự án mẫu Template-Windows-App-Python

Dự án mẫu: https://github.com/NguyenDucQuan12/Template-Windows-App-Python (nhánh `main`)
Bản sao trên máy người dùng: `D:\Project\Window_App_Template` (máy khác có thể là `D:\8. Project\Template-Windows-App-Python`)
Skill nằm trong repo mẫu tại `.claude/skills/python-windows-app-template/` (Claude Code tự nạp);
bản `.zip` của cùng thư mục được tải lên Claude app. Hướng dẫn cho người: `docs/HUONG_DAN_CLAUDE.md`.

**Skill này được tóm tắt từ commit: `ef95f20ad4389db28e9d05d19bb1155ca6ac114f` (2026-12-26).**
Dòng trên là mốc để biết mẫu đã thay đổi gì kể từ lần tóm tắt (xem mục "Cập nhật skill").

Đường dẫn script: `${CLAUDE_SKILL_DIR}/scripts/...` (trong Claude Code, biến trỏ tới thư mục chứa SKILL.md;
trong Claude app, dùng thư mục `scripts/` nằm cạnh SKILL.md).

## Nguyên tắc tiết kiệm token

- **KHÔNG đọc lại toàn bộ dự án mẫu.** Mọi quy ước cần biết nằm trong tệp này và `references/`.
- Lấy bộ khung bằng `new_app.py` (sao chép bằng git/copy, không đọc nội dung).
- Chỉ mở một tệp cụ thể khi cần sửa chính tệp đó; đọc đúng đoạn cần (grep/đọc theo dòng). Tệp lớn:
  `main.py`, `database_service.py`, `sql_server_monitor.py`, `schedule_frame.py`, `README.md`.
- Đọc thêm khi cần: `references/patterns.md` (mẫu code trang/CSDL/tác vụ/cấu hình),
  `references/database.md` (bảng & procedure mới), `references/testing.md` (quy trình test),
  `references/release.md` (đóng gói, phát hành, Updater/cập nhật tự động).
- Tài liệu cho người trong repo (chỉ trỏ người dùng tới, không cần đọc): `docs/database/` (SQL tạo CSDL gốc),
  `docs/HUONG_DAN_CAP_NHAT_PHAN_MEM.md`, `docs/HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md`, `docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md`, `docs/HUONG_DAN_CHATBOT.md`,
  `docs/HUONG_DAN_KHOA_BI_MAT.md` (nhúng/cấp mật khẩu SQL, Gmail, API key), `docs/HUONG_DAN_GUI_EMAIL.md`,
  `docs/HUONG_DAN_CO_SO_DU_LIEU.md` (sơ đồ CSDL, luồng đăng nhập), `docs/HUONG_DAN_THONG_BAO.md` (chuông, Notification Server),
  `docs/HUONG_DAN_PHIEN_DANG_NHAP.md` (xem ai đang đăng nhập ở đâu, đăng xuất từ xa),
  `docs/HUONG_DAN_THEM_TRANG_DIEU_HUONG.md` (thêm trang, có ảnh + mã mẫu ở `docs/vi_du/`), `docs/BAO_CAO_RA_SOAT_LOI_VAN_HANH.md`
  (lỗi đã sửa / chưa sửa / nghi vấn), `docs/HUONG_DAN_CLAUDE.md`, `update_app/README.md`.
- **KHÔNG đọc `docs/giai_thich_ma_nguon/`** (giải thích từng dòng cho người, hàng chục nghìn dòng): mã nguồn mới là
  nguồn đúng. Chỉ repo MẪU có thư mục này. Sau khi sửa mã của mẫu: `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py`
  liệt kê khối nào lệch (`run_checks.py` cũng nhắc); sửa đúng các khối đó (khối mã khớp từng ký tự, chú thích `# ◄`),
  lệch số dòng thì đặt `TU_SUA_SO_DONG = True` ở đầu tệp kiểm tra rồi chạy lại.

## Quy trình tạo app mới

1. Hỏi (nếu người dùng chưa nói): tên app, tên hiển thị, tên CSDL, các trang/chức năng cần có,
   có giữ các trang demo không (Cơ sở dữ liệu/backup SQL, Trò chuyện).
2. Tạo khung:
   ```bash
   python "${CLAUDE_SKILL_DIR}/scripts/new_app.py" --name QLKho --title "Quản lý kho" --db QLKhoDB --out ./QLKho
   # Nguồn mặc định: git clone mẫu từ GitHub (luôn là bản mới nhất).
   # Không có mạng / repo riêng tư: --source "D:/8. Project/Template-Windows-App-Python"
   # Bỏ trang demo khỏi thanh điều hướng (mã nguồn trang vẫn giữ): --hide-nav database,chat
   ```
   Script đổi tên app trong `utils/constants.py`, tên CSDL mặc định, tên exe, `update_information.json`
   (xóa `public_key` của mẫu – app mới phải tự tạo khóa ký); `--source` là repo git thì clone (chỉ tệp đã
   commit, không chép khóa/.env/cấu hình nhúng); bỏ `.git` cũ, `__pycache__`,
   README dài + ảnh minh họa + tài liệu chỉ đúng với mẫu (`docs/giai_thich_ma_nguon/`, báo cáo rà soát; liên kết tới
   chúng trong `docs/*.md` được trỏ sang GitHub của mẫu) — giữ tất cả bằng `--keep-readme`; ghi `TEMPLATE_VERSION.txt` (commit mẫu);
   `git init`. Cần `git` và Python 3.9+. Không xóa module demo (`database_window`, `backup_page/`,
   `sql_server_*`): `db_config`, `db_setup_dialog` và tests có tham chiếu. Ẩn bằng `--hide-nav` là đủ.
3. Viết chức năng theo quy ước dưới đây; nghiệp vụ cần bảng mới → mục "Nghiệp vụ & CSDL mới".
4. Test theo mục "Kiểm thử".
5. Giao kết quả: trong Claude Code tệp đã nằm trên máy; trong Claude app ghi vào thư mục người dùng đã kết nối,
   nếu không có thì nén `.zip` và gửi.

## Công nghệ

- Python ≥ 3.12, Windows. GUI: **customtkinter** (+ `ttk.Treeview` cho bảng). CSDL: **SQL Server qua pyodbc**
  (ODBC Driver 17/18). Lập lịch: bộ lập lịch riêng trong `schedule_work/`. Khay hệ thống: `pystray`.
  Đóng gói: PyInstaller/auto-py-to-exe (`assets/pyinstaller/exe_config.json`, onefile, không console;
  `Updater.exe`: `exe_config_updater.json` hoặc `update_app/build_exe.py` — xem `references/release.md`).
- Môi trường ảo: `python -m venv .venv_source`; chạy: `python src/main.py`.
- Import tính từ gốc `src/` (`from gui.base_page import BasePage`, `from utils.constants import ...`).
  `.pylintrc` đã thêm `src` vào `sys.path`.

## Cấu trúc thư mục (chỉ phần cần nhớ)

```
src/
├─ main.py            App (ctk.CTk): đăng nhập/đăng xuất, khay hệ thống, ghép thành phần. HIẾM KHI cần sửa.
├─ core/              Hạ tầng, không nghiệp vụ: paths, env (.env + dpapi:), ui_dispatcher, background,
│                     tk_finalizers, context (AppContext)
├─ gui/
│  ├─ navigation.py   build_nav_items(): NƠI DUY NHẤT khai báo các trang
│  ├─ base_page.py    BasePage: lớp cơ sở của mọi trang
│  ├─ widgets.py      create_table(), replace_rows(), LogBox
│  ├─ theme.py        table_font(), scaled() – co giãn theo DPI
│  ├─ dpi.py          hide_grid_widget()/show_grid_widget()
│  ├─ images.py       load_ctk_image(light, dark, size)
│  ├─ app_toplevel.py AppToplevel: lớp cha của mọi cửa sổ phụ/hộp thoại có thanh tiêu đề (present() ở dòng cuối __init__);
│  │                  AppInputDialog(...).get_input(): hỏi một dòng chữ
│  ├─ top_bar.py      Thanh trên cùng (tên trang, tài khoản, chuông) do main.py tạo; notification_bell.py = chuông +
│  │                  bảng thông báo; appearance.py = nhớ giao diện sáng/tối. Trang mới KHÔNG cần làm gì để có chúng.
│  ├─ home_window.py  Trang chủ = quản lý tài khoản (tìm, lọc, xuất CSV, tạo/khóa/đổi quyền...) – trang mẫu đầy đủ nhất
│  ├─ home_sessions.py SessionsPanel (CTkFrame đặt trong trang chủ, mượn run_async/later của trang): ai đang đăng nhập ở
│  │                  máy nào, lịch sử đăng nhập, "Đăng xuất thiết bị đã chọn"
│  ├─ chat_window.py, chat_widgets.py (trang Trò chuyện), markdown_view.py (hiển thị Markdown, dùng lại được)
│  └─ <trang>_window.py, <trang_lớn>_page/ (thư mục các frame con, ví dụ backup_page/)
├─ services/          database_service.py (MyDatabase), db_config.py, email_service.py,
│                     auth_adapter.py, update_service.py, sql_server_session.py,
│                     chatbot_client.py (gọi máy chủ Chatbot, địa chỉ CHATBOT_API_URL trong .env),
│                     secret_store.py (get_secret: kho khóa bí mật 4 nguồn), secret_cli.py (--provision-secrets),
│                     db_embedded_config.py / db_machine_config.py (cấu hình CSDL nhúng trong exe / của cả máy),
│                     notification_service.py (NotificationCenter + nguồn Notification Server),
│                     notification_store.py (NotificationStore: lưu/nạp thông báo với dbo.UserNotifications, do main.py chạy),
│                     app_notices.py (các thông báo do phần mềm tự tạo: đã cập nhật, tài khoản chờ kích hoạt, thiết bị mới...),
│                     session_watcher.py (SessionWatcher: phần mềm đang mở tự kiểm tra phiên, do main.py chạy) ...
├─ schedule_work/     scheduler.py, tasks.py (TaskDefinition...), builtin_tasks.py (thêm tác vụ ở đây)
├─ utils/             constants.py (tên, quyền, ảnh, đường dẫn, màu, chu kỳ SESSION_*), modal_loading, secret_box,
│                     device_info.py (mô tả máy ghi vào AuthSessions.DeviceInfo)...
└─ logger/logger.py   setup_logging() gọi 1 lần trong main.py
tests/                unittest; CSDL giả lập (FakeDatabase) – không cần SQL Server
assets/sql/migrations/ Script SQL của nghiệp vụ mới (NNN_<module>_<mô tả>.sql)
docs/database/        SQL tạo CSDL GỐC của mẫu (bảng Users..., usp_User_*), chạy bằng SSMS, tham số DECLARE đầu tệp
tools/                Công cụ của máy lập trình, "sửa khối THÔNG SỐ ở đầu tệp rồi chạy": embed_db_config.py (nhúng cấu
                      hình CSDL vào exe), embed_secrets.py (nhúng khóa bí mật), _runner.py (khung chạy dùng chung)
update_app/           Updater.exe (venv riêng .venv_update, pytest). Người dùng chạy 4 tệp "sửa THÔNG SỐ rồi chạy":
                      run_keygen.py (tạo khóa ký), build_exe.py (Updater.exe + <app>-Setup.exe), run_publish.py (phát hành),
                      run_audit.py (soi bản build); chúng gọi tools/keygen.py, publish.py, audit.py bằng .venv_update.
                      keys/ = khóa ký BÍ MẬT, không bao giờ commit
update_server/        server.py: máy chủ HTTP nhỏ chỉ cho tải bản phát hành (thư viện chuẩn, chép riêng được);
                      HOST/PORT/RELEASE_ROOT/LOG_DIR là hằng số ở đầu tệp, không có tham số dòng lệnh
data/                 Giá trị MẶC ĐỊNH đi kèm phần mềm (chỉ đọc). Exe chỉ đóng gói data/update_information.json
assets/images/...     Ảnh; icon navigation có 2 bản *_light.png (nét đen, cho nền sáng) / *_dark.png (nét trắng, cho nền tối)
docs/images/, docs/vi_du/  Ảnh và mã ví dụ của tài liệu (docs/vi_du/them_trang/ được tests/test_gui_doc_examples.py chạy thử)
```

## Quy ước bắt buộc

**Trang giao diện**
- Mỗi trang là lớp kế thừa `BasePage`, chữ ký `__init__(self, parent, database_service, app_context=None)`,
  gọi `super().__init__(parent, database_service, app_context=app_context)`. Dùng `self.db`, `self.context`.
- Thêm trang = 3 bước, **không sửa main.py**: (1) tên + 2 khóa ảnh trong `utils/constants.py`
  (`XXX_NAV`, `IMAGE["XXX_NAVIGATION_LIGHT_IMG"/"..._DARK_IMG"]`), (2) tệp `gui/xxx_window.py`,
  (3) thêm `NavItem(...)` vào `build_nav_items()` trong `gui/navigation.py`.
  Trang nặng (matplotlib, pandas…) dùng `frame_loader=` để import khi mở trang.
- Quyền: `required_permissions=(PERMISSION["ADMIN"], PERMISSION["USER"], PERMISSION["GUEST"])`.
- Trang lớn có nhiều mục con: thư mục `gui/<ten>_page/` với các `*_frame.py`, sidebar trái và
  tạo frame con khi mở lần đầu (xem `gui/database_window.py`, `_PAGE_CLASSES`).

**Luồng (quan trọng nhất)**
- Truy vấn CSDL, gọi mạng, đọc tệp lớn → `self.run_async(func, *args, on_success=..., on_error=..., on_done=..., loading=True)`.
- Cập nhật widget từ luồng nền → `self.ui(func, ...)`. **Không** gọi `configure`, `messagebox`, `after` từ luồng nền.
- Hẹn giờ → `self.later(ms, f)`, sự kiện dồn dập → `self.debounce(key, ms, f)`. Không dùng `after()` trần.
- Hộp thoại → `self.show_info/show_warning/show_error/ask_yes_no/ask_ok_cancel`.
- Ghi đè `on_show()`/`on_hide()` khi cần; ghi đè `cleanup()` thì phải gọi `super().cleanup()`.

**Widget / DPI**
- Bảng: `tree, sb = create_table(parent, [(key, tiêu_đề, rộng, "w"|"center"|"e"), ...])`, đổ dữ liệu bằng `replace_rows(tree, rows)`.
- Ẩn/hiện widget CTk: `hide_grid_widget()`/`show_grid_widget()` hoặc `grid_forget()`. **Không** dùng `grid_remove()`.
- Canvas/Text thuần Tk: cỡ chữ từ `table_font()`; kích thước theo `scaled()`.
- Ảnh: `load_ctk_image(IMAGE["..."], IMAGE["..."], (w, h))`, bọc try/except `(OSError, ValueError)`.
- Cửa sổ phụ/hộp thoại riêng (có thanh tiêu đề): kế thừa `gui.app_toplevel.AppToplevel`, dựng xong nội dung rồi gọi
  `self.present(center_on=master, modal=True, focus=<ô đầu>)` ở **dòng cuối** `__init__`. **Không** dùng thẳng
  `ctk.CTkToplevel` (cửa sổ nháy: hiện–ẩn–hiện, đổi icon ba lần), không tự `after()` để đặt icon/vị trí/`grab_set`.
  Hỏi một dòng chữ: `AppInputDialog(self, title=..., text=..., initial_value=...).get_input()` (None = hủy), không
  dùng `ctk.CTkInputDialog`. Mẫu: `references/patterns.md` mục 7.

**CSDL (phía Python)**
- Chỉ **một** instance `MyDatabase` (tạo trong main.py, truyền xuống trang) vì có semaphore giới hạn kết nối.
- Chỉ gọi **stored procedure đã whitelist** trong dict `PROCEDURES` (đầu `services/database_service.py`)
  qua `self._call('khóa', *giá_trị)`; không nối chuỗi SQL. Truy vấn tự do hiếm hoi: `_execute_query(sql, params)` với `?`.
- Mọi hàm trả **dict chuẩn**: `{'success', 'code', 'message', 'data', 'columns', 'records', 'result_sets'}`;
  lỗi: `success=False`, `code`, `message` tiếng Việt (ánh xạ từ mã THROW qua dict `ERRORS`).
  Không log `str(exc)` của ODBC (có thể chứa SQL/PII).
- Kiểm tra đầu vào bằng các helper `_text`, `_optional`, `_email`, `_user_id`, `_positive`... ở đầu tệp.

**Cấu hình & bí mật**
- Không viết cứng mật khẩu. Đọc bằng `core.env.env_text()/env_secret()/env_flag()`; biến mới thêm vào `.env.example`.
- Ghi dữ liệu runtime: `core.paths.data_path("ten.json", for_write=True)` → `%APPDATA%\<APP_FOLDER_DATA>\data\`.
  Thư mục `data/` của dự án chỉ chứa giá trị mặc định, chỉ đọc. Đọc bằng `data_path("ten.json")`
  (tự lấy bản người dùng đã lưu, nếu chưa có thì bản mặc định). Ghi JSON nguyên tử bằng
  `utils.secure_session_store.atomic_write(Path, bytes)`. (`utils.app_config` là cấu hình riêng của trang backup, không dùng chung.)
  Giá trị bí mật trong tệp: mã hóa DPAPI bằng `utils.secret_box.protect_text/unprotect_text`.
- Tên tệp cấu hình mới khai báo trong `FILE_PATH` ở `constants.py`.
- **Khóa bí mật dùng chung** (mật khẩu hộp thư, tài khoản dịch vụ, API key... người dùng cuối không cần biết):
  `from services.secret_store import get_secret` → `get_secret("TEN_KHOA")` (trả `""` nếu chưa cấp ở đâu; tên chỉ gồm
  chữ IN HOA, số, gạch dưới). Thứ tự tìm: biến môi trường/`.env` → kho của người dùng (`%APPDATA%`, DPAPI) → kho của máy
  (`%PROGRAMDATA%`, do `<exe> --provision-secrets <tệp>` ghi, chỉ dùng khi tệp do quản trị viên tạo ra) → nhúng trong exe
  (`src/core/_embedded_secrets.py`, sinh bởi `tools/embed_secrets.py`, chỉ là làm rối → tài khoản quyền tối thiểu).
  Thêm khóa mới: KHÔNG sửa `secret_store.py`; thêm tên vào `.env.example` và vào `SECRET_NAMES` (không bắt buộc thì cả
  `OPTIONAL_NAMES`) của `tools/embed_secrets.py`, rồi gọi `get_secret()`. Mật khẩu CSDL đi đường riêng: `tools/embed_db_config.py`
  hoặc `<exe> --provision-db`. Không commit `src/core/_embedded_db.py`, `_embedded_secrets.py`, `*_provision.json`.
- **Công cụ chạy trên máy lập trình** (`tools/*.py`, `update_app/run_*.py`, `build_exe.py`, `update_server/server.py`):
  thông số là hằng số IN HOA trong khối `THÔNG SỐ` ở đầu tệp, người dùng sửa rồi chạy tệp (nhấp đúp / nút Run).
  **Không thêm tham số dòng lệnh cho công cụ mới**; mật khẩu thì hỏi lúc chạy (không ghi vào tệp). Khung có sẵn:
  `tools/_runner.py` (`run(main, __file__)`: tự chạy lại bằng `.venv_source`, in tiếng Việt UTF-8, chờ Enter) và
  `update_app/launcher.py` (`run`, `call_venv`). Chỉ lệnh chạy bằng exe trên máy người dùng mới dùng cờ
  (`--provision-db`, `--provision-secrets`, `--update-self-test`...).

**Tác vụ tự động**
- Tác vụ để Admin bật/tắt ở trang "Lập lịch": thêm `TaskDefinition` vào `builtin_task_definitions()`
  (`schedule_work/builtin_tasks.py`) hoặc `self.context.task_manager.register(...)`. Hàm nhận `ctx`,
  chạy luồng nền, trả chuỗi kết quả, ném lỗi = thất bại. `key` cố định sau khi phát hành.
- Việc cố định trong code: `self.context.scheduler.add_daily_job/add_weekly_job/add_monthly_job/add_interval_job`.
- Giờ mặc định đặt trong `SCHEDULE` ở `constants.py`.

**Thông báo (chuông trên thanh trên cùng)**
- Trang/tác vụ muốn báo cho người dùng: `self.context.notifications.add("Tiêu đề", "Nội dung", severity="info")`
  (`severity`: info/success/warning/error/critical; gọi được từ mọi luồng; trùng `notification_id` thì cập nhật). Không tự
  vẽ chuông, không tạo `NotificationCenter` thứ hai.
- Thông báo được LƯU theo tài khoản trong `dbo.UserNotifications` (script `08_`) tối đa `NOTIFICATION_KEEP_DAYS` = 30 ngày:
  `main.py` chạy `NotificationStore` sau khi đăng nhập (nạp lại lịch sử, ghi thông báo mới + trạng thái đã đọc, nhận thông báo
  máy khác ghi mỗi `NOTIFICATION_DB_POLL_SECONDS`, tự xóa dòng quá hạn). Trang KHÔNG gọi lớp này, cứ `notifications.add(...)`.
  Tin chỉ có nghĩa trong lần chạy này: `add(..., persist=False)`. Bảng là tùy chọn: thiếu bảng thì chuông chạy trong bộ nhớ.
- Sự việc có thể lặp lại (tác vụ lỗi, cảnh báo định kỳ) PHẢI truyền `notification_id` cố định (ví dụ `"kho.het_hang.<mã>.<ngày>"`)
  để không sinh thông báo trùng; mã tự sinh thì mỗi lần gọi là một thông báo mới.
- Báo cho tài khoản KHÁC (kể cả người chưa mở phần mềm): `self.db.send_notification("Tiêu đề", "Nội dung", email=... |
  permission=PERMISSION["ADMIN"] | everyone=True, source_id="<mã cố định>")` trong `run_async`; việc đã xong thì
  `self.db.resolve_notifications("<mã cố định>")` để đánh dấu đã đọc cho mọi người nhận.
- Thông báo dựng sẵn nằm ở `services/app_notices.py` (mỗi loại một hàm `*_notice()` trả `Notice`). Chỉ thêm thông báo khi
  người nhận sẽ làm gì đó khác đi sau khi đọc; không báo việc chạy thành công, không báo mỗi lần đăng nhập.
- Nối Notification Server: đặt `NOTIFICATION_API_URL`, `NOTIFICATION_WS_URL`, `NOTIFICATION_USERNAME`, `NOTIFICATION_PASSWORD`
  (`.env` hoặc kho khóa bí mật); để trống = chuông chỉ hiện thông báo nội bộ. Nguồn khác: viết lớp giống
  `NotificationServerSource` rồi `center.replace_source(..., keep_missing=True)` – xem `docs/HUONG_DAN_THONG_BAO.md`.
- Quyền chỉ nhận giá trị trong `LIST_PERMISSION`; trang chủ chặn Admin tự khóa/xóa/hạ quyền chính mình – giữ các chốt này.

**Phiên đăng nhập (đăng xuất từ xa có tác dụng ngay)**
- `main.py` chạy `SessionWatcher` sau khi đăng nhập: `db.check_session(token)` mỗi `SESSION_CHECK_SECONDS` (5 giây),
  `db.touch_session(token)` mỗi 30 giây. Phiên bị thu hồi / tài khoản bị khóa / đổi mật khẩu-quyền (`AuthVersion` lệch) →
  phần mềm tự về màn hình đăng nhập kèm lý do (`App.logout(confirm=False)`). Trang mới KHÔNG cần làm gì.
- Mất kết nối CSDL KHÔNG được coi là hết phiên (`check_session` thất bại → thử lại thưa dần). Đừng thêm chỗ nào tự
  đăng xuất khi truy vấn lỗi. Hộp thoại đang mở thì chờ đóng rồi mới đăng xuất.
- Thao tác làm tăng `AuthVersion` của CHÍNH tài khoản đang đăng nhập sẽ đưa người đó ra: hộp xác nhận phải báo trước
  (xem `HomePage._relogin_note()`).
- `dbo.AuthSessionActivity` (script `07_`) là tùy chọn: thiếu bảng thì `touch_session`/`list_login_sessions` tự lùi về,
  ghi một cảnh báo rồi thử lại sau 10 phút. Chi tiết: `docs/HUONG_DAN_PHIEN_DANG_NHAP.md`.

**Phong cách code**
- Docstring và chú thích **tiếng Việt**; `logger = logging.getLogger(__name__)` ở mỗi tệp; type hint.
- Hằng số, tên hiển thị, màu (`COLOR[...]`), quyền, đường dẫn ảnh → `utils/constants.py`.
- Bắt lỗi cụ thể; `except Exception` chỉ khi có `# pylint: disable=broad-except` và ghi log.
- Gửi email: `services.email_service` (`deliver()` đồng bộ trong luồng nền, `send_email_async()`).
  Không đưa mật khẩu email vào exe hay `data/email.json` đi kèm; triển khai không dùng `.env` → xem
  `docs/HUONG_DAN_GUI_EMAIL.md` (ưu tiên relay nội bộ không mật khẩu, rồi SQL Server Database Mail).

## Nghiệp vụ & CSDL mới (chi tiết: `references/database.md`)

SQL tạo CSDL gốc của mẫu nằm ở `docs/database/NN_*.sql` (không còn trong README). Script SQL viết cho người
chạy bằng SSMS: tham số (tên CSDL, login, mật khẩu, giá trị thử) khai báo bằng `DECLARE` ở đầu tệp, có chốt
`IF DB_NAME() <> @DatabaseName ... SET NOEXEC ON`, chạy lại được; mật khẩu chỉ là chuỗi giữ chỗ.

Claude **tự thiết kế và tạo** bảng/procedure cho nghiệp vụ mới, không cần hỏi, với điều kiện:
- **Không tạo trùng, không ALTER/DROP** đối tượng có sẵn: `dbo.Users`, `UserProfiles`, `AuthSessions`,
  `AuthSessionActivity`, `UserOTP`, `UserExternalLogin`, `UserNotifications`, `usp_User_*`, `usp_UpdateLastLoginAt`, `usp_BackupDatabase`, `usp_Chatbot_ResolveSession`.
  Cũng không `TRUNCATE`, không tạo/xóa chỉ mục trên các bảng đó, không `sp_rename`, không sửa dữ liệu của chúng trong
  migration. Cần thêm thông tin cho người dùng → bảng riêng của module có khóa ngoại tới `dbo.Users`.
- Đặt tên theo module: bảng `dbo.<Module><Thực thể>`, procedure `dbo.usp_<Module>_<Hành động>`,
  ràng buộc `PK_/FK_/UQ_/DF_/CK_<Bảng>...`, applock `<Module>.Write`. Module không được là `User/Auth/App`.
- Mã lỗi: mỗi module một khối 100 mã từ **52100**; dải 50000–52099 là của mẫu, 52000–52099 của Chatbot (chỉ tái dùng 51101/51102/51103).
- SQL nằm trong `assets/sql/migrations/NNN_<module>_<mô tả>.sql`, chạy lại được, ghi vào `dbo.AppSchemaMigrations`.
- Bắt buộc chạy `python "${CLAUDE_SKILL_DIR}/scripts/check_sql_conflicts.py"` → `OK` trước khi báo xong.
- Không tự chạy migration lên CSDL thật; chỉ lên CSDL thử nghiệm (`..._Test`) khi người dùng đồng ý.

## Đóng gói & cập nhật tự động (chi tiết: `references/release.md`)

- Phần mềm tự tải ngầm bản mới (`Updater.exe stage`) và cài khi thoát; người dùng không thao tác.
  Đừng thêm hộp thoại "Cập nhật ngay?" hay gọi API phiên bản – cơ chế cũ đã bỏ.
- Tài nguyên mới: khai báo trong `constants.py` **và** thêm `datas` vào `assets/pyinstaller/exe_config.json`.
  Chỉ đóng gói `data/update_information.json`, không đóng gói cả thư mục `data/`.
- `publish.py` chạy `<exe> --update-self-test` trước khi phát hành (kiểm tra ảnh trong `IMAGE` + mọi `frame_loader`);
  Updater chạy lại bước đó trên máy người dùng, lỗi thì trả bản cũ.
- Phát hành: sửa khối `THÔNG SỐ` ở đầu `update_app\run_publish.py` (`VERSION` – để `""` = tự tăng số cuối, `BUILD_DIR`,
  `RELEASE_ROOT`, `NOTES`, `FORCE_RESTART`, `CONFIRM`...) rồi chạy tệp. Tương tự: `run_keygen.py` (một lần), `build_exe.py`
  (`TARGET = "all" | "updater" | "setup"`), `run_audit.py`. `publish_settings.json` và `server_settings.json` đã BỎ.
  Phiên bản luôn tăng; thu hồi bản lỗi = phát hành lại mã cũ với số cao hơn.
- Cài máy mới: `publish.py` chép `<app_name>-Setup.exe` (đóng gói từ `updater/install.py`, đóng sẵn nơi tải + khóa công khai)
  ra nơi phát hành; người dùng nhấp đúp → cài vào `%LOCALAPPDATA%\Programs\<app_name>` (không admin).

## Kiểm thử (chi tiết: `references/testing.md`)

- Một chức năng chỉ "xong" khi có: test service (không cần SQL Server), test giao diện cho trang mới,
  test tác vụ (nếu có), test tích hợp `*_integration.py` (nếu có procedure mới), và
  `python "${CLAUDE_SKILL_DIR}/scripts/run_checks.py"` ĐẠT (Windows: `full`; Claude app/Linux: `quick`).
- `run_checks.py` cũng chạy `pytest update_app/tests` nếu có `update_app/.venv_update`; biên dịch và quét mật khẩu
  cả `tools/`; ở repo mẫu còn NHẮC (không làm hỏng kết quả) khi `docs/giai_thich_ma_nguon` lệch mã nguồn.
- Tên tệp quyết định cấp chạy: chứa `gui` (hoặc là `test_app_smoke`) = **full**, chứa `integration` = **db**, còn lại = **quick**.
  Test tạo widget phải đặt tên `test_gui_*.py`. `--only` gõ sai tên module là LỖI (mã thoát 1), không bị bỏ qua.
- `test_app_smoke` tự mở **mọi trang** khai báo trong `build_nav_items()` bằng từng quyền (ẩn/thêm trang không phải sửa
  kịch bản). Trang mới gọi CSDL ngay khi mở → thêm phương thức giả tương ứng vào `FakeDatabase` của `tests/app_smoke_harness.py`.
- Test đụng tới `get_secret`/email/thông báo phải cô lập kho khóa (máy lập trình có `.env`, có thể có tệp nhúng): xem
  `references/testing.md` mục 3 (`StoreTestCase` trong `tests/test_secret_store.py`).
- Test đụng tới `DatabaseSettings.load*` hoặc luồng cấu hình CSDL của `App` phải cô lập khỏi cấu hình nhúng
  (`src/core/_embedded_db.py`, bị .gitignore, có thể tồn tại trên máy lập trình) và cấu hình chung của máy
  (`%PROGRAMDATA%`): patch `db_embedded_config._embedded_module` → `None` và
  `db_machine_config.machine_config_path` → tệp tạm (xem `references/testing.md` mục 3).
- Báo người dùng lệnh đã chạy, kết quả, và phần nào cần họ tự chạy (giao diện, CSDL thử nghiệm, kiểm tra thủ công).

## Cập nhật app đã tạo khi mẫu có code mới

1. Đọc `TEMPLATE_VERSION.txt` của app (commit mẫu áp dụng gần nhất). App cũ không có tệp này: lấy ngày commit đầu của app,
   thử các commit mẫu ngay trước ngày đó, `git archive <commit> src` ra thư mục tạm rồi `diff -rq --strip-trailing-cr` với
   `src/` của app; commit đúng là commit chỉ còn khác ở các tệp app đã tùy biến. App có thể nằm trong thư mục con của repo.
2. `python "${CLAUDE_SKILL_DIR}/scripts/template_changes.py" --since <commit>` → danh sách thay đổi + diff.
3. Áp dụng có chọn lọc: tệp hạ tầng ít bị sửa (`core/`, `gui/base_page.py`, `dpi.py`, `theme.py`, `widgets.py`,
   `images.py`, `logger/`, `utils/` trừ `constants.py`, `schedule_work/scheduler.py|tasks.py`) thường áp nguyên diff;
   tệp app đã tùy biến (`constants.py`, `navigation.py`, `database_service.py`, `main.py`, `builtin_tasks.py`)
   gộp ba chiều bằng `git merge-file -p <app> <mẫu cũ> <mẫu mới>` (đổi về LF trước, ghi lại đúng kiểu xuống dòng cũ), rồi
   sửa tay chỗ xung đột, giữ phần của app. Không đè tên app/CSDL, không đụng thư mục trang riêng của app.
   Ngoài `src/` còn phải mang theo: `tests/`, `tools/`, `update_app/`, `update_server/`, `.env.example`, `docs/HUONG_DAN_*`
   (đổi tên như `new_app.py`) kèm `docs/images/`, `docs/vi_du/`, ảnh mới trong `assets/images/`, thư viện mới trong
   `requirements.txt`, procedure đổi trong `docs/database/` (nhắc người dùng chạy lại bằng SSMS, không tự chạy).
   App tạo trước khi mẫu bỏ tệp cài đặt JSON: chép giá trị của `update_app/publish_settings.json` (`build_dir`, `release_root`,
   `notes`) vào `BUILD_DIR`/`RELEASE_ROOT`/`NOTES` ở đầu `run_publish.py`, của `update_server/server_settings.json` vào
   `HOST`/`PORT`/`RELEASE_ROOT` ở đầu `server.py`, rồi xóa hai tệp JSON đó. Giữ nguyên `update_app/keys/` của app.
   App có trang đang chạy việc dài (`confirm_close()`): hỏi các trang TRƯỚC `spawn_apply()` trong `restart_for_update()`.
4. Chạy `run_checks.py`, rồi cập nhật `commit=` trong `TEMPLATE_VERSION.txt`. Tóm tắt cho người dùng.

## Cập nhật skill khi dự án mẫu thay đổi

Khi người dùng nói đã cập nhật mẫu ("cập nhật skill template", "mẫu đã đổi cách làm X"…):

1. `python "${CLAUDE_SKILL_DIR}/scripts/template_changes.py" --since <commit ở đầu tệp này>`
   (trong repo mẫu trên máy: thêm `--source .` sau khi `git pull`). Script bỏ qua `.claude/`, ảnh, pycache.
2. Chỉ đọc diff đó; mở thêm tệp nào thì đọc đúng đoạn liên quan. Không đọc lại cả dự án.
3. Sửa những mục bị ảnh hưởng trong `SKILL.md` / `references/*.md`. Nếu diff có SQL mới (`docs/database/`, `.sql`):
   chạy `check_sql_conflicts.py --dump-baseline` ở thư mục mẫu và cập nhật `BASELINE*` trong script đó
   cùng bảng ở `references/database.md`. Cập nhật dòng "Skill này được tóm tắt từ commit" thành commit mới nhất.
4. Trong Claude Code (repo mẫu): sửa trực tiếp `.claude/skills/python-windows-app-template/`, cho người dùng xem
   diff để commit cùng thay đổi của mẫu. Trong Claude app: chép cả thư mục skill, sửa, nén thành
   `python-windows-app-template.skill` (zip chứa thư mục skill) và gửi. Claude app KHÔNG ghi được vào `.claude/`
   trên máy người dùng: nếu thư mục mẫu đã kết nối, ghi bản mới vào `_claude_skill_setup/python-windows-app-template/`
   rồi đưa người dùng lệnh PowerShell (chạy ở thư mục mẫu):
   `robocopy "_claude_skill_setup\python-windows-app-template" ".claude\skills\python-windows-app-template" /MIR; Remove-Item -Recurse -Force _claude_skill_setup`
5. Tóm tắt ngắn cho người dùng những quy ước đã thay đổi và nhắc tải lại bản zip lên Claude app.
