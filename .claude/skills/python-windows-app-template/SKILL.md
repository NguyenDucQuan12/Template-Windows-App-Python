---
name: python-windows-app-template
description: Dùng khi tạo hoặc mở rộng phần mềm Windows Python (CustomTkinter + SQL Server) theo mẫu Template-Windows-App-Python: thêm trang, nghiệp vụ, bảng/procedure CSDL, script SQL cho SSMS, test, đóng gói exe, phát hành phiên bản và cập nhật tự động (Updater.exe, update_app), cập nhật app theo mẫu, cập nhật skill.
---

# Xây dựng app Windows theo dự án mẫu Template-Windows-App-Python

Dự án mẫu: https://github.com/NguyenDucQuan12/Template-Windows-App-Python (nhánh `main`)
Bản sao trên máy người dùng: `D:\Project\Window_App_Template` (máy khác có thể là `D:\8. Project\Template-Windows-App-Python`)
Skill nằm trong repo mẫu tại `.claude/skills/python-windows-app-template/` (Claude Code tự nạp);
bản `.zip` của cùng thư mục được tải lên Claude app. Hướng dẫn cho người: `docs/HUONG_DAN_CLAUDE.md`.

**Skill này được tóm tắt từ commit: `b1570110c6d1624d6f9dd2dcad5b58734a1ebe60` (2026-12-25).**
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
  `docs/HUONG_DAN_CLAUDE.md`, `update_app/README.md`.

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
   README dài + ảnh minh họa của mẫu (giữ bằng `--keep-readme`); ghi `TEMPLATE_VERSION.txt` (commit mẫu);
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
│  ├─ chat_window.py, chat_widgets.py (trang Trò chuyện), markdown_view.py (hiển thị Markdown, dùng lại được)
│  └─ <trang>_window.py, <trang_lớn>_page/ (thư mục các frame con, ví dụ backup_page/)
├─ services/          database_service.py (MyDatabase), db_config.py, email_service.py,
│                     auth_adapter.py, update_service.py, sql_server_session.py,
│                     chatbot_client.py (gọi máy chủ Chatbot, địa chỉ CHATBOT_API_URL trong .env) ...
├─ schedule_work/     scheduler.py, tasks.py (TaskDefinition...), builtin_tasks.py (thêm tác vụ ở đây)
├─ utils/             constants.py (tên, quyền, ảnh, đường dẫn, màu), modal_loading, secret_box...
└─ logger/logger.py   setup_logging() gọi 1 lần trong main.py
tests/                unittest; CSDL giả lập (FakeDatabase) – không cần SQL Server
assets/sql/migrations/ Script SQL của nghiệp vụ mới (NNN_<module>_<mô tả>.sql)
docs/database/        SQL tạo CSDL GỐC của mẫu (bảng Users..., usp_User_*), chạy bằng SSMS, tham số DECLARE đầu tệp
update_app/           Updater.exe (venv riêng .venv_update, pytest) + tools/publish.py, keygen.py; build_exe.py
                      (đóng gói Updater.exe + <app>-Setup.exe), publish_settings.json + run_publish.py (nhấp đúp phát hành)
                      keys/ = khóa ký BÍ MẬT, không bao giờ commit
update_server/        server.py: máy chủ HTTP nhỏ chỉ cho tải bản phát hành (chỉ dùng thư viện chuẩn, chép riêng được)
data/                 Giá trị MẶC ĐỊNH đi kèm phần mềm (chỉ đọc, được đóng gói vào exe)
assets/images/...     Ảnh; icon navigation có 2 bản *_light.png / *_dark.png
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

**Tác vụ tự động**
- Tác vụ để Admin bật/tắt ở trang "Lập lịch": thêm `TaskDefinition` vào `builtin_task_definitions()`
  (`schedule_work/builtin_tasks.py`) hoặc `self.context.task_manager.register(...)`. Hàm nhận `ctx`,
  chạy luồng nền, trả chuỗi kết quả, ném lỗi = thất bại. `key` cố định sau khi phát hành.
- Việc cố định trong code: `self.context.scheduler.add_daily_job/add_weekly_job/add_monthly_job/add_interval_job`.
- Giờ mặc định đặt trong `SCHEDULE` ở `constants.py`.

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
  `UserOTP`, `UserExternalLogin`, `usp_User_*`, `usp_UpdateLastLoginAt`, `usp_BackupDatabase`, `usp_Chatbot_ResolveSession`.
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
- Phát hành: nhấp đúp `update_app\run_publish.py` (đọc `update_app\publish_settings.json`: `build_dir`, `release_root`,
  `notes`; thiếu `--version` = tự tăng số cuối) hoặc gõ đủ `publish.py --version X --build-dir ..\output --release-root <nơi>`.
  Phiên bản luôn tăng; thu hồi bản lỗi = phát hành lại mã cũ với số cao hơn.
- Cài máy mới: `publish.py` chép `<app_name>-Setup.exe` (đóng gói từ `updater/install.py`, đóng sẵn nơi tải + khóa công khai)
  ra nơi phát hành; người dùng nhấp đúp → cài vào `%LOCALAPPDATA%\Programs\<app_name>` (không admin).

## Kiểm thử (chi tiết: `references/testing.md`)

- Một chức năng chỉ "xong" khi có: test service (không cần SQL Server), test giao diện cho trang mới,
  test tác vụ (nếu có), test tích hợp `*_integration.py` (nếu có procedure mới), và
  `python "${CLAUDE_SKILL_DIR}/scripts/run_checks.py"` ĐẠT (Windows: `full`; Claude app/Linux: `quick`).
- `run_checks.py` cũng chạy `pytest update_app/tests` nếu có `update_app/.venv_update`.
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
   Ngoài `src/` còn phải mang theo: `tests/`, `update_app/`, `update_server/`, `.env.example`, `docs/HUONG_DAN_*` (đổi tên
   như `new_app.py`), thư viện mới trong `requirements.txt`, procedure đổi trong `docs/database/`.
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
