# Bộ kiểm thử (tests/, update_app/tests/)

Dự án có hai bộ kiểm thử. `tests/` kiểm phần mềm chính, các công cụ trong `tools/` và máy chủ cập nhật, viết bằng
`unittest`. `update_app/tests/` kiểm trình cập nhật (`Updater.exe`, trình cài đặt, công cụ phát hành), viết bằng
`pytest` và chạy trong môi trường ảo riêng. Không ca nào cần SQL Server, máy chủ Chatbot hay máy chủ thông báo thật: mỗi
thứ đó được thay bằng một lớp giả lập. Tài liệu này tóm tắt **mỗi tệp bảo vệ hành vi nào**, cách chạy, và cách viết ca
mới theo đúng khuôn của dự án. Nó không giải thích từng dòng mã như các tài liệu khác trong thư mục.

Các nguyên tắc chung, đọc được ngay trong mã:

| Nguyên tắc | Thấy ở đâu |
|---|---|
| Không cần SQL Server | `FakeDatabase`, `FakeSqlSession`, `FakeSession` trả sẵn kết quả đúng cấu trúc của bản thật |
| Không ghi vào `%APPDATA%`, `%PROGRAMDATA%`, `src/core` | Các hàm trả đường dẫn được thay để trỏ vào `tempfile.TemporaryDirectory()` |
| Không đụng phiên đăng nhập đã lưu | `FakeSessionStore` thay cho `SessionStore`; ca nào thử `SessionStore` thật thì đổi `LOCALAPPDATA` |
| Không gửi thư, không mở trình duyệt | `FakeEmailSender`, `FailingOAuthService` trong `tests/test_gui_login_flows.py` |
| Không ra mạng ngoài | HTTP giả, hoặc một máy chủ nhỏ trên `127.0.0.1` với cổng ngẫu nhiên |
| Không bật hộp thoại thật | `messagebox`, `show_info`, `show_error`... được thay bằng hàm ghi vào danh sách |
| Không đóng gói, không phát hành thật | Kiểm thử của `update_app` dùng "tệp exe" chỉ chứa chữ và thư mục phát hành tạm |

Một số ca cố ý chạy **đồ thật nhưng vô hại**: mã hóa DPAPI của Windows, `cmd.exe` với tệp `.cmd` tạm, `icacls` trên
thư mục tạm, mutex có tên riêng. Vì vậy bộ kiểm thử cần Windows mới chạy được đầy đủ.

---

## Chạy kiểm thử

Mọi lệnh cho `tests/` chạy ở **thư mục gốc dự án**, bằng Python của `.venv_source`. Luôn gọi qua `-m unittest`: các tệp
giao diện có dòng `from tests.test_gui_smoke import ...`, chỉ tìm thấy gói `tests` khi đứng ở thư mục gốc.

### Một tệp, một lớp, một ca

```powershell
.venv_source\Scripts\activate

# Một tệp (lệnh này ghi sẵn trong docstring đầu mỗi tệp)
python -m unittest tests.test_secret_store -v

# Một lớp trong tệp
python -m unittest tests.test_secret_store.LookupTests -v

# Đúng một ca
python -m unittest tests.test_secret_store.LookupTests.test_missing_everywhere_returns_default -v
```

Bỏ `-v` thì chỉ in dấu chấm cho mỗi ca đạt. Chữ `s` (skipped) nghĩa là ca tự bỏ qua, thường vì không phải Windows.

Chạy mọi tệp trong `tests/` bằng lệnh gốc của `unittest`:

```powershell
python -m unittest discover -s tests -t . -v
```

Giữ nguyên `-t .` để module mang tên `tests.test_...`, đúng với tên mà các tệp giao diện dùng khi nhập lẫn nhau.

### Chạy tất cả bằng `run_checks.py`

[`run_checks.py`](../../.claude/skills/python-windows-app-template/scripts/run_checks.py) chạy kiểm thử kèm vài bước kiểm
tra khác rồi in bảng tổng kết.

```powershell
python .claude\skills\python-windows-app-template\scripts\run_checks.py                  # Windows: full
python .claude\skills\python-windows-app-template\scripts\run_checks.py --level quick
python .claude\skills\python-windows-app-template\scripts\run_checks.py --level full
python .claude\skills\python-windows-app-template\scripts\run_checks.py --level db
python .claude\skills\python-windows-app-template\scripts\run_checks.py --level quick --lint
python .claude\skills\python-windows-app-template\scripts\run_checks.py --only test_core test_scheduler
```

| Mức | Tệp trong `tests/` được chạy | `pytest` của `update_app` | Cần gì |
|---|---|---|---|
| `quick` | Các tệp loại quick | Có | Python và thư viện của dự án |
| `full` | Loại quick và loại full | Có | Windows có màn hình |
| `db` | Chỉ loại db | Không | CSDL thử nghiệm, biến `APP_TEST_DB_SERVER` và `APP_TEST_DB_NAME` |

Không ghi `--level` thì mức mặc định là `full` trên Windows, `quick` trên hệ điều hành khác.

Script xếp loại **chỉ dựa vào tên tệp**, theo đúng thứ tự trong hàm `classify()`:

```python
def classify(name: str) -> str:
    if "integration" in name:
        return "db"
    if "gui" in name or name == "test_app_smoke":
        return "full"
    return "quick"
```

Hiện dự án chưa có tệp `*integration*` nào, nên `--level db` in "Không có test tích hợp nào
(tests/test_*integration*.py): cấp db không chạy test nào."

Các bước theo thứ tự:

1. Biên dịch thử `src`, `tests`, `tools` bằng `compileall`.
2. Chạy `check_sql_conflicts.py` nếu có thư mục `assets/sql/migrations`.
3. Tìm mật khẩu viết cứng trong `src`, `tools` và tệp cấu hình theo máy lỡ nằm trong git.
4. Chạy `pylint -E` nếu có `--lint` và đã cài `pylint`.
5. Chạy `unittest` cho các tệp được chọn, **trong cùng một tiến trình**.
6. Chạy `pytest` cho `update_app/tests`, bằng Python của `update_app/.venv_update`.
7. Đối chiếu bộ tài liệu này với mã nguồn. Bước này chỉ nhắc, không làm hỏng kết quả.

Vài điều dễ nhầm:

- `--only` nhận tên module. Các cách gõ `test_core`, `tests.test_core`, `tests/test_core.py` đều được hiểu như nhau. Nó bỏ
  qua phân loại, bỏ qua bước 6 và 7.
- Gõ sai tên sau `--only` thì bảng tổng kết có dòng `[LỖI ] --only: không tìm thấy module ...` và mã thoát là 1. Các tên
  đúng gõ cùng lệnh vẫn được chạy.
- Chưa có `update_app/.venv_update` thì bước 6 bị bỏ qua kèm một dòng thông báo, không tính là lỗi.

### Kiểm thử của `update_app`

Trình cập nhật có bộ thư viện riêng, nên dùng môi trường ảo riêng. Tạo môi trường (làm một lần) rồi chạy:

```powershell
cd update_app
py -3 -m venv .venv_update
.venv_update\Scripts\activate
python -m pip install -r requirements.txt

python -m pytest -q tests
```

Chạy một tệp, hoặc đúng một ca:

```powershell
python -m pytest -q tests/test_updater.py
python -m pytest -q tests/test_updater.py::test_zip_slip_is_blocked
```

---

## Bản đồ bộ kiểm thử

Tổng cộng 743 ca, chưa kể tệp kiểm thử dịch vụ gửi email. "Số ca" đếm hàm `test_...`: một hàm có nhiều bộ dữ liệu
(`subTest`, `parametrize`) vẫn tính là một.

| Tệp | Số dòng | Số ca | Loại | Phần mềm được kiểm |
|---|---|---|---|---|
| [`tests/test_app_notices.py`](../../tests/test_app_notices.py) | 328 | 36 | quick | [`src/services/app_notices.py`](../../src/services/app_notices.py) |
| [`tests/test_app_smoke.py`](../../tests/test_app_smoke.py) | 59 | 8 | full | [`src/main.py`](../../src/main.py) |
| [`tests/app_smoke_harness.py`](../../tests/app_smoke_harness.py) | 1052 | 0 | (do tệp trên gọi) | [`src/main.py`](../../src/main.py) |
| [`tests/test_appearance.py`](../../tests/test_appearance.py) | 119 | 12 | quick | [`src/gui/appearance.py`](../../src/gui/appearance.py) |
| [`tests/test_auth_adapter.py`](../../tests/test_auth_adapter.py) | 149 | 10 | quick | [`src/services/auth_adapter.py`](../../src/services/auth_adapter.py) |
| [`tests/test_chatbot_client.py`](../../tests/test_chatbot_client.py) | 409 | 34 | quick | [`src/services/chatbot_client.py`](../../src/services/chatbot_client.py), [`src/services/auth_adapter.py`](../../src/services/auth_adapter.py) |
| [`tests/test_core.py`](../../tests/test_core.py) | 703 | 42 | quick | [`src/core/paths.py`](../../src/core/paths.py), [`src/core/env.py`](../../src/core/env.py), [`src/utils/secret_box.py`](../../src/utils/secret_box.py), [`src/utils/app_config.py`](../../src/utils/app_config.py), [`src/utils/secure_session_store.py`](../../src/utils/secure_session_store.py), [`src/services/db_config.py`](../../src/services/db_config.py), [`src/services/sql_server_session.py`](../../src/services/sql_server_session.py), [`src/gui/backup_page/schedule_frame.py`](../../src/gui/backup_page/schedule_frame.py), [`src/schedule_work/tasks.py`](../../src/schedule_work/tasks.py), [`src/schedule_work/builtin_tasks.py`](../../src/schedule_work/builtin_tasks.py) |
| [`tests/test_db_embedded_config.py`](../../tests/test_db_embedded_config.py) | 118 | 7 | quick | [`src/services/db_embedded_config.py`](../../src/services/db_embedded_config.py) |
| [`tests/test_db_machine_config.py`](../../tests/test_db_machine_config.py) | 480 | 26 | quick | [`src/services/db_machine_config.py`](../../src/services/db_machine_config.py) |
| [`tests/test_email_service.py`](../../tests/test_email_service.py) | — | — | quick | [`src/services/email_service.py`](../../src/services/email_service.py) |
| [`tests/test_gui_app_toplevel.py`](../../tests/test_gui_app_toplevel.py) | 217 | 12 | full | [`src/gui/app_toplevel.py`](../../src/gui/app_toplevel.py) |
| [`tests/test_gui_chat.py`](../../tests/test_gui_chat.py) | 609 | 26 | full | [`src/gui/chat_window.py`](../../src/gui/chat_window.py), [`src/gui/chat_widgets.py`](../../src/gui/chat_widgets.py) |
| [`tests/test_gui_doc_examples.py`](../../tests/test_gui_doc_examples.py) | 56 | 1 (và 3 ca của ví dụ) | full | [`docs/vi_du/them_trang/report_window.py`](../vi_du/them_trang/report_window.py) |
| [`tests/test_gui_home.py`](../../tests/test_gui_home.py) | 561 | 27 | full | [`src/gui/home_window.py`](../../src/gui/home_window.py) |
| [`tests/test_gui_home_sessions.py`](../../tests/test_gui_home_sessions.py) | 558 | 29 | full | [`src/gui/home_sessions.py`](../../src/gui/home_sessions.py), [`src/gui/home_window.py`](../../src/gui/home_window.py) |
| [`tests/test_gui_login_flows.py`](../../tests/test_gui_login_flows.py) | 253 | 6 | full | [`src/gui/login_gui.py`](../../src/gui/login_gui.py) |
| [`tests/test_gui_notifications.py`](../../tests/test_gui_notifications.py) | 232 | 11 | full | [`src/gui/notification_bell.py`](../../src/gui/notification_bell.py), [`src/gui/top_bar.py`](../../src/gui/top_bar.py) |
| [`tests/test_gui_smoke.py`](../../tests/test_gui_smoke.py) | 1062 | 22 | full | [`src/gui/home_window.py`](../../src/gui/home_window.py), [`src/gui/database_window.py`](../../src/gui/database_window.py), [`src/gui/schedule_window.py`](../../src/gui/schedule_window.py), [`src/gui/login_gui.py`](../../src/gui/login_gui.py), [`src/gui/markdown_view.py`](../../src/gui/markdown_view.py), [`src/gui/dpi.py`](../../src/gui/dpi.py), [`src/core/tk_finalizers.py`](../../src/core/tk_finalizers.py), [`src/gui/backup_page/monitor_frame.py`](../../src/gui/backup_page/monitor_frame.py), [`src/gui/db_setup_dialog.py`](../../src/gui/db_setup_dialog.py) |
| [`tests/test_home_helpers.py`](../../tests/test_home_helpers.py) | 163 | 15 | quick | [`src/gui/home_window.py`](../../src/gui/home_window.py) (hàm thuần) |
| [`tests/test_login_sessions.py`](../../tests/test_login_sessions.py) | 638 | 50 | quick | [`src/utils/device_info.py`](../../src/utils/device_info.py), [`src/services/database_service.py`](../../src/services/database_service.py) (phiên đăng nhập), [`src/services/session_watcher.py`](../../src/services/session_watcher.py), [`src/gui/home_sessions.py`](../../src/gui/home_sessions.py) (hàm thuần) |
| [`tests/test_markdown_view.py`](../../tests/test_markdown_view.py) | 57 | 5 | quick | [`src/gui/markdown_view.py`](../../src/gui/markdown_view.py) (hàm thuần) |
| [`tests/test_notification_service.py`](../../tests/test_notification_service.py) | 1019 | 68 | quick | [`src/services/notification_service.py`](../../src/services/notification_service.py), [`src/gui/notification_bell.py`](../../src/gui/notification_bell.py) (hàm thuần) |
| [`tests/test_notification_store.py`](../../tests/test_notification_store.py) | 609 | 41 | quick | [`src/services/notification_store.py`](../../src/services/notification_store.py), [`src/services/database_service.py`](../../src/services/database_service.py) (thông báo, lịch sử đăng nhập của chính mình) |
| [`tests/test_safety_guards.py`](../../tests/test_safety_guards.py) | 283 | 22 | quick | [`src/gui/backup_page/database_admin_frame.py`](../../src/gui/backup_page/database_admin_frame.py), [`src/gui/backup_page/schedule_frame.py`](../../src/gui/backup_page/schedule_frame.py), [`src/services/database_service.py`](../../src/services/database_service.py), [`src/utils/check_running.py`](../../src/utils/check_running.py), [`src/utils/secure_session_store.py`](../../src/utils/secure_session_store.py) |
| [`tests/test_scheduler.py`](../../tests/test_scheduler.py) | 424 | 23 | quick | [`src/schedule_work/scheduler.py`](../../src/schedule_work/scheduler.py), [`src/schedule_work/schedule_work.py`](../../src/schedule_work/schedule_work.py) |
| [`tests/test_secret_store.py`](../../tests/test_secret_store.py) | 589 | 46 | quick | [`src/services/secret_store.py`](../../src/services/secret_store.py), [`src/services/secret_cli.py`](../../src/services/secret_cli.py) |
| [`tests/test_secret_tools.py`](../../tests/test_secret_tools.py) | 356 | 20 | quick | [`tools/embed_secrets.py`](../../tools/embed_secrets.py), [`tools/embed_db_config.py`](../../tools/embed_db_config.py), [`tools/_runner.py`](../../tools/_runner.py) |
| [`tests/test_sql_agent_jobs.py`](../../tests/test_sql_agent_jobs.py) | 195 | 9 | quick | [`src/services/sql_agent_jobs.py`](../../src/services/sql_agent_jobs.py) |
| [`tests/test_sql_monitor.py`](../../tests/test_sql_monitor.py) | 605 | 33 | quick | [`src/services/sql_server_monitor.py`](../../src/services/sql_server_monitor.py) |
| [`tests/test_update_server.py`](../../tests/test_update_server.py) | 171 | 12 | quick | [`update_server/server.py`](../../update_server/server.py) |
| [`tests/test_update_service.py`](../../tests/test_update_service.py) | 108 | 8 | quick | [`src/services/update_service.py`](../../src/services/update_service.py) |
| [`update_app/tests/conftest.py`](../../update_app/tests/conftest.py) | 83 | 0 | pytest (fixture) | Dùng chung cho năm tệp dưới |
| [`update_app/tests/test_audit.py`](../../update_app/tests/test_audit.py) | 83 | 7 | pytest | [`update_app/tools/audit.py`](../../update_app/tools/audit.py) |
| [`update_app/tests/test_install.py`](../../update_app/tests/test_install.py) | 125 | 9 | pytest | [`update_app/updater/install.py`](../../update_app/updater/install.py) |
| [`update_app/tests/test_publish_cli.py`](../../update_app/tests/test_publish_cli.py) | 193 | 20 | pytest | [`update_app/tools/publish.py`](../../update_app/tools/publish.py), [`update_app/updater/signing.py`](../../update_app/updater/signing.py) |
| [`update_app/tests/test_run_scripts.py`](../../update_app/tests/test_run_scripts.py) | 275 | 22 | pytest | [`update_app/run_publish.py`](../../update_app/run_publish.py), [`update_app/run_keygen.py`](../../update_app/run_keygen.py), [`update_app/run_audit.py`](../../update_app/run_audit.py), [`update_app/build_exe.py`](../../update_app/build_exe.py), [`update_app/launcher.py`](../../update_app/launcher.py) |
| [`update_app/tests/test_updater.py`](../../update_app/tests/test_updater.py) | 288 | 21 | pytest | [`update_app/updater/stage.py`](../../update_app/updater/stage.py), [`update_app/updater/apply.py`](../../update_app/updater/apply.py), [`update_app/updater/signing.py`](../../update_app/updater/signing.py), [`update_app/updater/cli.py`](../../update_app/updater/cli.py) |
| [`docs/vi_du/them_trang/test_gui_report.py`](../vi_du/them_trang/test_gui_report.py) | 73 | 3 | full (qua `test_gui_doc_examples`) | [`docs/vi_du/them_trang/report_window.py`](../vi_du/them_trang/report_window.py) |

---

## Hạ tầng dùng chung

### `FakeDatabase` — CSDL giả lập (`tests/test_gui_smoke.py`)

**Giả lập cái gì.** Lớp `MyDatabase` của `src/services/database_service.py`. Mỗi hàm trả một dict có đủ khóa như bản
thật: `success`, `code`, `message`, `data`, `columns`, `records`, `result_sets`.

**Vì sao cần.** Trang giao diện chỉ gọi hàm rồi đọc dict, không biết phía sau có SQL Server hay không. Thay đối tượng
này là đủ để thử trang trên máy không cài gì.

```python
    @staticmethod
    def _ok(data=None):
        return {"success": True, "code": "OK", "message": "Thành công.", "data": data or [],
                "columns": [], "records": [], "result_sets": []}

    def get_information_all_user(self):
        self.calls.append("get_information_all_user")
        time.sleep(0.05)     # giả lập độ trễ mạng
        return self._ok(list(self.users))

    def activate_user(self, email=None, activate=True, *, user_id=None):
        self.calls.append(("activate_user", email, activate, user_id))
        return self._ok([(user_id,)])
```

**Dùng thế nào.**

- `database.users` là hai tài khoản mẫu: `admin@example.com` (đã kích hoạt) và `user@example.com` (chưa kích hoạt).
- `database.calls` ghi lại mọi lời gọi. Ca kiểm thử nhìn vào đây để biết trang có gọi đúng hàm, đúng tham số không.
- Muốn giả lập lỗi thì gán đè một hàm trên đối tượng: `database.get_information_all_user = lambda: {...}`.
- Trang mới gọi một hàm mới của `MyDatabase` thì thêm hàm cùng tên vào đây, hoặc viết lớp con như `HomeDatabase`
  (`tests/test_gui_home.py`) và `FlowDatabase` (`tests/test_gui_login_flows.py`).

Lớp con `FakeAuthDatabase` thêm phần đăng nhập: nó băm một mật khẩu thật bằng `Hash.scrypt()`, nên màn hình đăng nhập
kiểm mật khẩu bằng đúng thuật toán thật. `FakeSessionStore` cùng tệp thay `SessionStore`, chỉ đếm số lần lưu và xóa.

Hai tệp khác có lớp cùng tên `FakeDatabase` nhưng độc lập: `tests/app_smoke_harness.py` (bản tối thiểu) và
`tests/test_auth_adapter.py` (chỉ phần đăng nhập Google/Facebook). Khi viết kiểm thử giao diện, hãy nhập bản của
`tests.test_gui_smoke`.

### `GuiTestCase` — lớp cơ sở của mọi kiểm thử giao diện (`tests/test_gui_smoke.py`)

**Làm gì.** Dựng **một cửa sổ gốc duy nhất** cho cả lượt chạy, đặt trong `self.root`. Hàm `_shared_root()` tạo cửa sổ ở
lần gọi đầu; các lớp sau dùng lại.

**Vì sao chỉ một cửa sổ.** Docstring của `_shared_root()` nêu lý do: hủy rồi tạo lại cửa sổ gốc CustomTkinter trong cùng
tiến trình làm các lệnh `after` nội bộ của thư viện báo lỗi "invalid command name", vô hại nhưng gây nhiễu.

```python
    def pump(self, condition=None, timeout: float = 5.0) -> bool:
        """Chạy vòng lặp sự kiện tới khi condition() đúng (hoặc hết thời gian)."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.root.update()
            if condition is not None and condition():
                return True
            time.sleep(0.01)
        return condition() if condition is not None else True

    def settle(self, seconds: float = 0.3):
        """Cho giao diện xử lý nốt các việc đang chờ."""
        self.pump(timeout=seconds)

    def assert_no_tk_errors(self):
        self.assertEqual(self.errors, [], f"Có lỗi trong callback giao diện: {self.errors}")
```

| Hàm | Dùng khi | Lưu ý |
|---|---|---|
| `pump(điều_kiện, timeout=5.0)` | Chờ kết quả từ luồng nền | Hết giờ thì trả `False`, **không** tự báo lỗi. Luôn bọc trong `self.assertTrue(...)` |
| `settle(giây)` | Muốn giao diện chạy thêm một lúc, hoặc chứng minh **không** có gì xảy ra | Luôn chờ đủ thời gian, nên đừng dùng thay `pump` khi đã biết điều kiện |
| `assert_no_tk_errors()` | Cuối mỗi ca | Bắt lỗi ném ra trong callback Tk, thứ mà Tkinter thường chỉ in ra màn hình |

Không dùng `time.sleep()` để chờ trang tải xong: `sleep` chặn luồng giao diện, nên kết quả từ luồng nền không bao giờ
được xử lý. `pump` gọi `self.root.update()` liên tục nên giao diện vẫn chạy.

**Giới hạn cần nhớ.** `assert_no_tk_errors()` chỉ thấy lỗi đi qua `report_callback_exception` của cửa sổ gốc. Lỗi trong
callback của `run_async` được `core.ui_dispatcher` ghi vào nhật ký, không tới đó. `ChatTestCase` xử lý việc này bằng cách
gắn thêm một bộ nghe nhật ký; cách làm đáng chép lại cho trang có nhiều tác vụ nền:

```python
        # Lỗi trong callback của run_async/ui chỉ được ghi nhật ký (không tới report_callback_exception)
        handler = logging.Handler(logging.ERROR)
        handler.emit = lambda record: self.errors.append(record.getMessage())
        dispatcher = logging.getLogger("core.ui_dispatcher")
        dispatcher.addHandler(handler)
        self.addCleanup(dispatcher.removeHandler, handler)
```

### `tests/app_smoke_harness.py` — chạy cả ứng dụng trong tiến trình riêng

**Giả lập cái gì.** Tệp nhập `main` thật rồi thay từng phần chạm ra ngoài trước khi tạo `main.App`:

| Lớp / tên bị thay | Thay cho | Lý do |
|---|---|---|
| `FakeDatabase` | `MyDatabase` | Không cần SQL Server |
| `FakeSessionStore` | `main.SessionStore` | Không đọc, không xóa phiên đã lưu trên máy |
| `FakeTray` | `main.TrayIcon` | Không có biểu tượng nhấp nháy ở khay |
| `NoNotificationServer` | `main.NotificationServerSettings` | Không nối máy chủ thông báo thật, kể cả khi `.env` có khai báo |
| `main.user_data_dir`, `main.data_path` | Thư mục dữ liệu | Mọi tệp trạng thái nằm trong thư mục tạm |
| `main.messagebox.*` | Hộp thoại | Trả lời "Có" cho câu hỏi, im lặng với thông báo |

Hai kịch bản có thêm lớp riêng, khai báo ngay trong hàm. Kịch bản `setup` dùng `HarnessDialog` (hộp thoại cấu hình thật,
chỉ thay phần thử kết nối và nơi lưu tệp) và `FakeDatabaseFactory` (thay `MyDatabase.from_settings`). Kịch bản
`locked-config`, `broken-start` dùng `FakeActivationSignal` (thay tín hiệu đánh thức bản đang chạy) và `BrokenApp` (cửa sổ
chính cố ý lỗi khi dựng thanh điều hướng).

`ErrorCollector` là một bộ nghe nhật ký gom mọi bản ghi từ mức ERROR. Cuối kịch bản, có một lỗi trong nhật ký cũng làm
kịch bản trượt.

**Vì sao cần tiến trình riêng.** `main.App` chính là cửa sổ gốc Tk, không dùng chung tiến trình với `GuiTestCase` được.

**Cách một kịch bản được viết.** Không có `pump`: kịch bản nối các bước bằng `app.after(...)` rồi chạy `app.mainloop()`
thật. Hàm `check()` chỉ ghi lại lỗi, không dừng, nên một lần chạy báo được nhiều chỗ sai:

```python
        def check(condition, message):
            if not condition:
                failures.append(message)

        def login(permission):
            app._on_login_result(  # pylint: disable=protected-access
                app._login_generation,  # pylint: disable=protected-access
                AuthSession("admin@example.com", permission))
```

Đạt thì in `APP_SMOKE_OK` và thoát mã 0; trượt thì in `APP_SMOKE_FAILED` kèm danh sách. Sau 30 giây chưa xong thì tự
đóng và tính là trượt. Kịch bản được chọn bằng tham số đầu tiên:

| Tham số | Hàm | Tình huống |
|---|---|---|
| (không có) | `run()` | Admin đăng nhập, mở mọi trang, đăng xuất, một quyền khác đăng nhập, thoát |
| `setup` | `run_database_setup()` | Máy chưa có cấu hình CSDL: nhập, lưu, đăng nhập, cấu hình lại |
| `setup-cancel` | `run_database_setup(cancel_first_run=True)` | Hủy ngay ở lần cấu hình đầu thì chương trình thoát |
| `restart-notice` | `run_restart_notice()` | Bản vá khẩn tải xong khi còn ở màn hình đăng nhập |
| `locked-config` | `run_startup_failure()` | Cấu hình CSDL bị khóa mà không dùng được |
| `broken-start` | `run_startup_failure()` | Dựng cửa sổ chính bị lỗi giữa chừng |
| `remote-logout` | `run_remote_logout()` | Phiên bị thu hồi từ máy khác trong lúc phần mềm đang mở |
| `notifications` | `run_saved_notifications()` | Thông báo được lưu vào CSDL và nạp lại; thông báo "đã cập nhật", "thiết bị mới" chỉ báo một lần |

Kịch bản `remote-logout` có hai lớp riêng: `WatchedDatabase` (CSDL giả có `check_session()` trả trạng thái do kịch bản
đặt, hoặc báo mất kết nối) và `FastWatcher` (bộ theo dõi phiên thật, chỉ rút chu kỳ xuống vài phần trăm giây).

Kịch bản `notifications` cũng có hai lớp riêng: `SavingDatabase` (CSDL giả có thêm bảng thông báo trong bộ nhớ và lịch sử
đăng nhập của tài khoản) và `FastStore` (`NotificationStore` thật, chỉ rút chu kỳ). Trước khi tạo `main.App`, kịch bản
ghi sẵn tệp `update_journal.json` với một phiên bản cũ hơn bản đang chạy, để phần mềm tin rằng mình vừa được cập nhật.

**Kịch bản `run()` không viết cứng tên trang.** Nó đọc `app.nav_items`, tức những gì `build_nav_items()` trong
`src/gui/navigation.py` khai báo, qua ba hàm phụ:

| Hàm | Trả về | Dùng để |
|---|---|---|
| `pages_for(quyền)` | Tên các trang quyền đó mở được, theo thứ tự khai báo | Biết trang đầu tiên phải hiện, các trang phải mở thử, số trang phải được tạo |
| `other_role()` | Một quyền khác Admin có ít nhất một trang, hoặc `None` | Chọn quyền cho lần đăng nhập thứ hai |
| `manages_schedule(quyền)` | Quyền đó có được báo khi tác vụ tự động lỗi không | Kiểm chuông thông báo của quyền thứ hai |

Hệ quả: ứng dụng tạo bằng `new_app.py --hide-nav ...` vẫn chạy được kịch bản này, và trang mới thêm vào
`build_nav_items()` tự được mở thử. Nếu mọi trang chỉ dành cho Admin thì `other_role()` trả `None` và kịch bản bỏ qua lần
đăng nhập thứ hai.

Muốn xem trực tiếp một kịch bản: `python tests/app_smoke_harness.py setup`.

### `StoreTestCase` — ba kho khóa trong thư mục tạm (`tests/test_secret_store.py`)

**Giả lập cái gì.** Kho khóa bí mật có bốn nguồn: biến môi trường, kho người dùng, kho của máy, kho nhúng trong exe. Lớp
này chuyển cả bốn sang nơi an toàn:

```python
        for module, target, replacement in (
                (secret_store, "user_store_path", lambda: self.user_file),
                (secret_store, "machine_store_path", lambda: self.machine_file),
                (secret_store, "_embedded_module", lambda: self.embedded_module),
                (secret_store, "env_secret", lambda name, default=None: self.environment.get(name, default)),
                # Không đổi chủ sở hữu của tệp trong thư mục tạm (việc đó cần quyền Administrator)
                (secret_store, "set_admin_owner", self.owner_calls.append),
                (db_machine_config, "is_trusted", lambda path: self.trusted),
                (db_machine_config, "_warned_untrusted", set())):
            patcher = mock.patch.object(module, target, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)
```

**Vì sao cần.** Máy lập trình có thể đã có `.env`, kho của máy hoặc tệp nhúng. Không tách ra thì kết quả thay đổi theo
máy, và tệ hơn, ca kiểm thử có thể ghi đè khóa thật.

**Dùng thế nào.** Đặt `self.environment["TEN_KHOA"]` để giả biến môi trường; gọi `self.embed({...})` để tạo kho nhúng,
`self.write_machine({...})` để tạo kho của máy; đặt `self.trusted = False` để giả lập kho do người dùng thường cài sẵn.
Vòng lặp `mock.patch.object` + `addCleanup(patcher.stop)` là khuôn được dùng lại ở nhiều tệp khác.

### `FakeSqlSession` — phiên SQL Server giả (`tests/test_sql_monitor.py`)

**Giả lập cái gì.** `SqlServerSession`, phiên kết nối mà mục quản trị CSDL dùng. Mỗi câu truy vấn được nhận ra bằng một
**đoạn chữ** nằm trong nó.

```python
    def rows_for(self, statement, params=()):
        self.statements.append((statement, tuple(params)))
        for marker, result in self.responses:
            if marker in statement:
                if isinstance(result, BaseException):
                    raise result
                return result(statement, params) if callable(result) else result
        raise AssertionError(f"Câu truy vấn chưa được giả lập: {statement[:120]}")
```

**Dùng thế nào.** Truyền danh sách `(đoạn chữ, kết quả)`. Kết quả là danh sách dòng, một ngoại lệ để giả lập lỗi, hoặc
một hàm tính kết quả. Đoạn đầu tiên khớp sẽ thắng, nên mục riêng phải đứng trước mục chung. Câu truy vấn lạ làm ca trượt
ngay, nhờ vậy thêm truy vấn mới vào phần mềm mà quên cập nhật kiểm thử sẽ lộ ra. Hàm `standard_edition_responses()` cho
sẵn một máy chủ bản Standard có Agent; `tests/test_gui_smoke.py` dùng lại nó qua `monitoring_responses()`.

`tests/test_sql_agent_jobs.py` có bộ `FakeSession` và `FakeCursor` riêng, tập trung vào giao dịch
(`committed`, `rolled_back`).

### `FakeClock` và `wait_until` — thời gian và luồng nền

`FakeClock` (`tests/test_scheduler.py`) là đồng hồ chỉnh bằng tay. Bộ lập lịch nhận nó qua tham số `clock`, nên thử lịch
"7 giờ sáng mai" mà không phải chờ:

```python
    def set(self, moment: datetime) -> None:
        with self._lock:
            self._now = moment

    def advance(self, **kwargs) -> None:
        with self._lock:
            self._now += timedelta(**kwargs)
```

`wait_until(điều_kiện, timeout)` có trong `tests/test_scheduler.py`, `tests/test_core.py` và
`tests/test_notification_service.py` (tệp `tests/test_notification_store.py` nhập lại bản này). Nó giống `pump` nhưng không có giao diện: chờ luồng nền làm xong, tối đa vài giây.

### `keypair`, `env` và lớp `Env` — máy cài đặt giả (`update_app/tests/conftest.py`)

`pytest` tự nạp `conftest.py`. Ca kiểm thử chỉ cần khai báo tham số tên `env` là nhận được một "máy" hoàn chỉnh trong
thư mục tạm.

| Thuộc tính / hàm | Ý nghĩa |
|---|---|
| `env.install` | Thư mục cài đặt, đang có `TestApp.exe` nội dung `"v1"`, phiên bản `1.0.0` |
| `env.releases` | Nơi phát hành giả |
| `env.key_file`, `env.public_key` | Cặp khóa ký tạo riêng cho lượt chạy (fixture `keypair`, dùng chung cả phiên) |
| `env.publish(version, files, ...)` | Phát hành bằng mã **thật** của `tools/publish.py` |
| `env.context()` | Đọc cấu hình của máy giả, đúng kiểu mà các hàm của `updater` cần |
| `env.read(rel)`, `env.installed_version()` | Xem kết quả sau khi cài |
| `env.write_config(...)`, `env.write_files(...)` | Đổi cấu hình hoặc tạo tệp |

```python
@pytest.fixture
def env(tmp_path, keypair, monkeypatch):
    # Thử lại nhanh để kiểm thử lỗi khóa tệp không phải chờ lâu
    monkeypatch.setattr("updater.fsutil.time.sleep", lambda _s: None)
    return Env(tmp_path, keypair)
```

"Tệp exe" ở đây chỉ là tệp chữ. Ca kiểm thử so nội dung `"v1"` hay `"v2"` để biết bản nào đang được cài.

---

## Từng tệp kiểm thử

Thứ tự: dịch vụ và cấu hình, phần lõi, hàm thuần của giao diện, giao diện, cập nhật tự động.

### `tests/test_email_service.py`

Tệp kiểm thử dịch vụ gửi email ([`src/services/email_service.py`](../../src/services/email_service.py)). Chạy bằng:

```powershell
python -m unittest tests.test_email_service -v
```

Tệp này không được tóm tắt chi tiết trong tài liệu. Phần mã của dịch vụ được giải thích ở
[12e_email_service.md](12e_email_service.md).

### `tests/test_secret_store.py`

**Bảo vệ điều gì.** Khóa bí mật được tìm đúng thứ tự nguồn, luôn được mã hóa trên đĩa, không lộ ra thông báo hay nhật
ký, và kho do người dùng thường cài sẵn không được tin. Mã được giải thích ở [12d_khoa_bi_mat.md](12d_khoa_bi_mat.md).

**Cách dựng.** `StoreTestCase` (xem [Hạ tầng dùng chung](#hạ-tầng-dùng-chung)). Tên khóa dùng trong kiểm thử là
`UNITTEST_SECRET_ALPHA` và `UNITTEST_SECRET_BETA`, chắc chắn không có trong `.env` của máy. Lớp nào mã hóa bằng DPAPI
thì bỏ qua khi không phải Windows.

| Lớp | Hành vi được chốt |
|---|---|
| `NameTests` | Tên khóa hợp lệ và không hợp lệ; tra tên sai thì ném lỗi thay vì trả rỗng |
| `LookupTests` | Thứ tự ưu tiên biến môi trường → người dùng → máy → nhúng (`test_priority_env_then_user_then_machine_then_embedded`); `describe()` không chứa giá trị |
| `UserStoreTests` | Giá trị mã hóa trên đĩa; thêm/xóa một khóa không đụng khóa khác; tệp hỏng không bị ghi đè (`test_broken_file_is_never_overwritten_by_a_save`); Windows không mã hóa được thì không lưu dạng thường |
| `MachineStoreTests` | Gộp mặc định, thay hết khi yêu cầu; kho do người thường cài sẵn bị bỏ qua, không gộp, không sửa; chuẩn bị thư mục **trước** khi ghi và đặt chủ sở hữu **sau** khi ghi; lỗi thì không ghi gì |
| `EmbeddedStoreTests` | Tệp nhúng không chứa giá trị dạng đọc được; mỗi lần tạo một khóa mới; tệp bị sửa thì không dùng; tệp nhúng thật có tên trong `.gitignore` |
| `CommandLineTests` | Ba lệnh `--provision-secrets`, `--show-machine-secrets`, `--remove-machine-secrets`: mã thoát, lời báo, cần quyền Administrator; `src/main.py` gọi các lệnh này trước khi mở giao diện |
| `EmailFromSecretStoreTests` | Dịch vụ gửi email lấy thông số từ kho khóa; biến môi trường và tệp của máy thắng kho; truyền `config_path` thì không đụng tới kho |

**Khi nào phải sửa.**

- Đổi thứ tự nguồn hoặc thêm nguồn thứ năm: `LookupTests` đỏ, và `StoreTestCase` phải cô lập thêm nguồn mới.
- Đổi câu chữ của lệnh quản trị: `CommandLineTests` so một số đoạn chữ như "Nhớ xóa", "Đã xóa cả kho", "LỖI".
- `test_main_dispatches_secret_commands` đọc **chữ** trong `src/main.py`. Đổi cách viết lời gọi, dù chạy đúng, cũng đỏ.

### `tests/test_secret_tools.py`

**Bảo vệ điều gì.** Ba công cụ "sửa thông số rồi chạy" trong `tools/`: thông số sai được giải thích, mật khẩu không in ra
màn hình, tệp nhúng sinh ra đọc lại được. Mã được giải thích ở [12d_khoa_bi_mat.md](12d_khoa_bi_mat.md).

**Cách dựng.** `ToolTestCase` có thư mục tạm và hai hàm phụ. `settings(module, TEN=giá_trị)` thay tạm một thông số ở đầu
tệp công cụ, và trượt ngay nếu thông số đó không tồn tại. `run_quietly()` gom chữ in ra màn hình để kiểm. Việc hỏi mật
khẩu được thay bằng hàm truyền vào (`ask_hidden`, `ask_password`), không hỏi bàn phím thật.

| Lớp | Hành vi được chốt |
|---|---|
| `EmbedSecretsTests` | Lấy từ biến môi trường rồi mới hỏi; khóa tùy chọn được bỏ trống, khóa bắt buộc thì dừng; vòng tạo → xem → xóa (`test_create_show_remove_end_to_end`); báo tên khóa bị rơi so với lần trước |
| `EmbedDatabaseConfigTests` | Thông số thành giá trị cấu hình; xác thực Windows không hỏi mật khẩu; thiếu `SERVER`, `DATABASE`, `USERNAME` được nêu tên |
| `RunnerTests` | `_runner.py` tự chạy lại bằng `.venv_source`; mã thoát; lỗi ngoài dự kiến vẫn giữ cửa sổ chờ Enter |

**Khi nào phải sửa.** `test_shipped_settings_hold_no_server_or_account` đòi `SERVER = ""` và `USERNAME = ""` đúng như bản
mẫu. Khi bạn điền máy chủ thật vào `tools/embed_db_config.py` để đóng gói, ca này đỏ. Đó là lời nhắc đừng đưa giá trị
thật lên git, không phải lỗi của công cụ. Thêm một thông số mới vào `embed_db_config.py` thì bổ sung nó vào `setUp` của
`EmbedDatabaseConfigTests`.

### `tests/test_db_embedded_config.py`

**Bảo vệ điều gì.** Cấu hình kết nối CSDL nhúng sẵn trong exe ("tùy chọn 2"): kết nối được mà không hỏi người dùng, và
không lộ mật khẩu trong tệp sinh ra. Mã được giải thích ở [12d_khoa_bi_mat.md](12d_khoa_bi_mat.md).

**Cách dựng.** Không ghi vào `src/core/_embedded_db.py` thật. Tệp sinh vào thư mục tạm, rồi `module_from_file()` biên dịch
nó thành module. Hàm phụ `_load_draft()` gọi `DatabaseSettings.load_draft()` như lúc chạy thật nhưng cô lập khỏi máy.

| Lớp | Hành vi được chốt |
|---|---|
| `SealTests` | `seal()`/`unseal()` khứ hồi đúng; sai khóa hoặc sửa một bit thì báo lỗi; mỗi lần mã hóa ra kết quả khác nhau |
| `EmbeddedConfigTests` | Tệp sinh ra không chứa máy chủ, tài khoản, mật khẩu dạng thường; có nhúng thì không hỏi, không nhúng thì hỏi; không khóa thì người dùng ghi đè được, khóa thì không (`test_user_override_and_lock`); dữ liệu hỏng được báo rõ |

### `tests/test_db_machine_config.py`

**Bảo vệ điều gì.** Cấu hình CSDL dùng chung cho cả máy (`%PROGRAMDATA%`): mã hóa theo máy, thứ tự nạp, chế độ khóa, và
việc phân biệt tệp do quản trị viên tạo với tệp do người dùng thường đặt sẵn. Mã được giải thích ở
[14a_cau_hinh_csdl.md](14a_cau_hinh_csdl.md).

**Cách dựng.** Thư mục tạm thay cho `%PROGRAMDATA%`; phần lớn ca truyền `restrict_access=False` hoặc thay
`_restrict_access` để không đổi quyền NTFS. Chỉ `AccessCommandTests` chạy `icacls` thật. Trong `TrustTests`,
chủ sở hữu tệp được giả lập: `self.owners` ánh xạ đường dẫn sang SID, đường dẫn không nêu thì coi như của nhóm
Administrators.

```python
    def own(self, path, sid=SOMEONE):
        """Giả lập: `path` do tài khoản `sid` tạo ra."""
        self.owners[str(path)] = sid
```

| Lớp | Hành vi được chốt |
|---|---|
| `MachineConfigTests` | Mật khẩu mã hóa trên đĩa; xác thực Windows không lưu bí mật; không khóa thì tệp người dùng và biến môi trường ghi đè, khóa thì không (`test_load_order_and_lock`); mật khẩu chép từ máy khác được báo; lệnh dòng lệnh báo lỗi một dòng, không để lộ traceback |
| `TrustTests` | Chỉ tin tệp **và** thư mục do quản trị viên sở hữu; liên kết thư mục (junction) không bao giờ được tin; thư mục lạ bị đổi tên gạt sang bên, không xóa, và tên tệp bị bỏ lại được in ra; thư mục lạ không cho đọc bên trong vẫn được gạt đi và lệnh chạy tiếp, chỉ thiếu dòng nêu tên tệp (`test_a_set_aside_folder_that_cannot_be_read_does_not_stop_the_command`); bị tạo lại liên tục thì dừng và báo lỗi; bị tráo thành liên kết trong lúc đặt quyền thì từ chối, không ghi gì vào nơi liên kết trỏ tới (`test_a_folder_swapped_while_being_locked_down_is_refused`); `--show-machine-db` cảnh báo về chủ sở hữu trước cả khi báo tệp hỏng |
| `AccessCommandTests` | Đúng ba lệnh `icacls` theo thứ tự: đổi chủ sở hữu, `/reset`, đặt quyền; lệnh nào cũng có `/L`, không lệnh nào có `/T` hay `/C`; sau khi đặt quyền, người dùng thường chỉ đọc được; lệnh thất bại thì thành lỗi |

**Điều đáng lưu ý.** Mặc định, cấu hình CSDL cài sẵn **vẫn được dùng** và chỉ ghi một cảnh báo
(`test_planted_config_is_still_used_but_warns_once`). Đổi `IGNORE_UNTRUSTED_MACHINE_CONFIG` thành `True` thì ca đó đỏ;
hành vi khi bật đã có `test_planted_config_is_ignored_when_enforcement_is_on` chốt sẵn. Kho khóa bí mật thì ngược lại:
luôn bỏ qua kho không đáng tin.

`test_the_real_command_leaves_ordinary_users_read_only` chạy `icacls` thật trên thư mục tạm. Nó cấp sẵn toàn quyền cho mọi
người (`Everyone`), gọi `_restrict_access()`, rồi đòi thư mục còn đúng ba dòng quyền. Bỏ bước `/reset` trong mã thì ca này
đỏ. Bước đổi chủ sở hữu được thay bằng `mock` vì cần quyền Administrator. Ca tự bỏ qua khi đang chạy bằng quyền
Administrator.

### `tests/test_auth_adapter.py`

**Bảo vệ điều gì.** Đăng nhập bằng Google/Facebook sau khi nhà cung cấp đã trả thông tin: chọn đúng tài khoản liên kết và
từ chối mọi kết quả không rõ ràng. Mã được giải thích ở [12b_xac_thuc.md](12b_xac_thuc.md).

**Cách dựng.** `FakeDatabase` riêng của tệp nhận danh sách dòng mà procedure `usp_User_LoginExternal` sẽ trả.
`link_row()` dựng một dòng đủ 10 cột, `google_info()` dựng thông tin từ Google.

Chỉ có một lớp, `OAuthLoginTests`:

- Đăng nhập được, tạo phiên với đúng `expected_auth_version`; tài khoản liên kết cả hai nhà cung cấp dùng được cả hai.
- Dòng của liên kết khác, kết quả rỗng hoặc thiếu cột đều bị từ chối.
- Mỗi trạng thái CSDL trả về ra đúng một loại lỗi (`test_states_decided_by_the_database`).
- Dữ liệu sai của nhà cung cấp bị chặn **trước khi** gọi CSDL: ca kiểm `database.calls == []`.
- Tài khoản vừa được tạo và phải chờ duyệt (`CREATED_PENDING`): mọi quản trị viên được gửi đúng một thông báo, mã
  `account.pending.<UserId>`. Mọi kết quả đăng nhập khác không gửi thông báo nào.

**Khi nào phải sửa.** Đổi số cột hoặc thứ tự cột của procedure thì sửa `link_row()` cùng lúc.

### `tests/test_login_sessions.py`

**Bảo vệ điều gì.** Chuỗi "phiên đăng nhập" từ đầu tới cuối, không cần Tk và không cần SQL Server: mô tả thiết bị, ba hàm
CSDL mới của phiên, luồng nền tự kiểm tra phiên, và các hàm đổi một phiên thành chữ cho bảng ở trang chủ. Mã được giải
thích ở [03_utils.md](03_utils.md) (`device_info.py`), [12a_database_service.md](12a_database_service.md),
[12b_xac_thuc.md](12b_xac_thuc.md) (`session_watcher.py`) và [06b_gui_trang_chu.md](06b_gui_trang_chu.md)
(`home_sessions.py`).

**Cách dựng.** `MyDatabase.__new__(MyDatabase)` tạo đối tượng mà không mở kết nối, rồi `_execute_query` được thay bằng
một hàm ghi lại câu lệnh và trả kết quả dựng sẵn. `WatchedDatabase` là CSDL giả cho `SessionWatcher`: mỗi lần được hỏi
thì trả trạng thái kế tiếp trong một danh sách. Luồng nền chạy thật với chu kỳ vài phần trăm giây.

| Lớp | Hành vi được chốt |
|---|---|
| `DeviceInfoTests` | Chuỗi có đủ bốn phần; dấu `\|` và ký tự điều khiển trong tên máy không phá định dạng; luôn chừa chỗ cho địa chỉ IP trong 256 ký tự; chuỗi kiểu cũ và giá trị rỗng không ném lỗi |
| `CheckSessionTests` | `state` lấy từ dòng CSDL; không có dòng là `MISSING`; **không hỏi được thì không có `state`**; tài khoản bị khóa được ưu tiên báo trước |
| `TouchSessionTests` | Chỉ phiên còn hiệu lực được ghi nhịp; thiếu bảng thì nhớ lại thay vì hỏi liên tục, và thử lại sau; lỗi khác trả nguyên; mỗi đối tượng CSDL nhớ riêng |
| `ListLoginSessionsTests` | Lọc theo tài khoản và theo "còn hiệu lực"; giờ trả về có múi giờ UTC; giá trị không bao giờ nằm trong chữ của câu lệnh; thiếu bảng ghi nhịp thì lùi về câu lệnh không có bảng đó |
| `CreateSessionDeviceTests` | Có mô tả thiết bị thì máy chủ nối thêm địa chỉ IP; không có thì cột là `NULL` |
| `SessionWatcherTests` | Kiểm tra ngay lần đầu; phiên kết thúc được báo đúng một lần rồi luồng dừng; **mất kết nối CSDL không bao giờ đăng xuất người dùng** và các lần thử thưa dần; `stop()` chặn được kết quả đang trên đường về; ghi nhịp lỗi không dừng việc kiểm tra |
| `SessionRowTests` | "Đang mở phần mềm" cần cả phiên còn hiệu lực lẫn nhịp gần đây; dùng đồng hồ máy chủ CSDL, không dùng đồng hồ máy này; chữ trạng thái, "3 giờ trước", cách đăng nhập |

**Khi nào phải sửa.** Thêm trạng thái kết thúc phiên mới: thêm câu báo vào `SESSION_END_MESSAGES`, nếu không
`test_every_state_has_its_own_explanation` trượt. Đổi định dạng `DeviceInfo`: sửa `DeviceInfoTests` cùng lúc và giữ
`test_old_format_is_kept_as_the_app_part`, vì phiên cũ trong CSDL vẫn mang định dạng cũ.

### `tests/test_chatbot_client.py`

**Bảo vệ điều gì.** Phần mềm nói chuyện với máy chủ Chatbot: gửi token, đọc câu trả lời theo dòng (SSE), dịch lỗi HTTP
thành lỗi dễ hiểu, không gửi token sang địa chỉ khác. Thêm phần cấp token của bộ xác thực. Mã được giải thích ở
[08b_markdown_va_chatbot_client.md](08b_markdown_va_chatbot_client.md).

**Cách dựng.** `FakeHttp` thay `requests.Session`, trả lần lượt các `FakeResponse` đã chuẩn bị và ghi lại lời gọi. Hàm
`sse()` đổi danh sách sự kiện thành các dòng như máy chủ gửi. `RealSocketTests` mở máy chủ HTTP thật trên `127.0.0.1` để
thử những thứ HTTP giả không tái hiện được.

| Lớp | Hành vi được chốt |
|---|---|
| `ChatbotClientTests` | Gửi token, không gửi `user_id`; mỗi mã HTTP ra đúng loại lỗi; luồng thiếu `done` không được coi là xong; chỉ GET được thử lại, POST thì không (`test_only_reads_are_retried`); không đi theo chuyển hướng |
| `ServerAddressTests` | Các cách ghi `CHATBOT_API_URL` được chấp nhận và bị từ chối; máy chủ nội bộ không đi qua proxy Windows |
| `ConnectTests` | `connect()` phân biệt từng kiểu cấu hình sai và chỉ ra nơi cần sửa |
| `RealSocketTests` | Chữ tới ngay từng phần; `cancel()` ngắt được lượt đọc đang chờ; máy chủ đóng hoặc treo giữa chừng đều thành `ChatbotInterrupted` |
| `AuthAdapterSessionTests` | Không ghi nhớ vẫn có token ngắn hạn; ghi nhớ thì token dài; tạo phiên lỗi thì cảnh báo trang Trò chuyện không dùng được |

`FakeSessionDatabase` là CSDL giả chỉ có ba hàm về phiên, dùng cho lớp cuối.

### `tests/test_notification_service.py`

**Bảo vệ điều gì.** Toàn bộ phần thông báo không có giao diện: kho thông báo, đổi dữ liệu máy chủ, cấu hình, gọi API, và
luồng nền đồng bộ. Đây là tệp nhiều ca nhất. Mã được giải thích ở [12c_dich_vu_thong_bao.md](12c_dich_vu_thong_bao.md).

**Cách dựng.** Ba tầng giả lập, mỗi tầng cho một phần:

- `FakeNotificationApi`: máy chủ HTTP nhỏ chạy ngay trong tiến trình; đặt `login_status`, `fail_status`, `clock_skew` để
  giả lập lỗi và lệch đồng hồ.
- `FakeClient`: thay client khi thử luồng nền; `errors` và `read_errors` là hàng đợi lỗi sẽ ném lần lượt.
- `FakeConnection` và `ClosedByServer`: kết nối WebSocket giả và ngoại lệ mang mã đóng.

| Lớp | Hành vi được chốt |
|---|---|
| `NotificationCenterTests` | Thứ tự mới nhất trước; đếm chưa đọc; đồng bộ theo nguồn không dội thông báo cũ và báo tối đa ba cái mới; trạng thái đã đọc không bị kết quả cũ ghi đè (`test_read_state_survives_a_stale_sync`); giới hạn số lượng; nhiều luồng cùng thêm; mã tự sinh không trùng nhau; thông báo quá 30 ngày không hiện và không được đếm, kể cả khi quá hạn trong lúc phần mềm đang mở; `restore()` nạp lại mà không dội bong bóng và giữ trạng thái đã đọc trước lượt đồng bộ của máy chủ; `keep_missing=True` giữ thông báo máy chủ không còn trả về |
| `ConversionTests` | Đổi giờ, dòng `/feed` và sự kiện WebSocket; ngày trước 1970 không làm hỏng cả lượt tải; dòng thiếu mã bị bỏ |
| `BellTextTests` | Chữ trên huy hiệu ("99+") và chữ thời gian ("5 phút trước") |
| `SettingsTests` | Đọc cấu hình qua kho khóa; mật khẩu giữ nguyên khoảng trắng; số quá nhỏ bị nâng lên mức tối thiểu; nêu tên khóa còn thiếu |
| `ClientTests` | Đăng nhập bằng form; dùng lại token và gia hạn một lần khi hết hạn; sai tài khoản khác với lỗi máy chủ; học giờ máy chủ từ tiêu đề `Date` |
| `SourceTests` | Hỏi định kỳ, nhận tức thời, WebSocket hỏng thì lùi về hỏi định kỳ, sai tài khoản thì không thử dồn dập, dừng rồi thì bỏ kết quả về muộn, thao tác "đã đọc" không bị mất |

Các ca của kho dùng ngày tương đối (`RECENT`, cách hôm nay hai ngày), không dùng ngày cố định: thông báo mang ngày cố
định sẽ rơi ra ngoài hạn giữ 30 ngày sau một thời gian và ca kiểm thử tự trượt.

**Khi nào phải sửa.** Đổi tên trường của máy chủ: `ConversionTests` và `FakeNotificationApi`. Đổi thời gian chờ nối lại:
`test_retry_delay_follows_the_close_code` có các khoảng số cụ thể.

### `tests/test_notification_store.py`

**Bảo vệ điều gì.** Việc lưu thông báo vào CSDL, không cần Tk và không cần SQL Server: các hàm thông báo của `MyDatabase`
và luồng nền `NotificationStore`. Mã được giải thích ở [12a_database_service.md](12a_database_service.md) (dòng 1499–1782)
và [12f_luu_thong_bao.md](12f_luu_thong_bao.md).

**Cách dựng.** Hai tầng:

- Ba lớp đầu dùng `make_database()`, `ok()`, `failed()` của `tests/test_login_sessions.py`: `MyDatabase` không mở kết nối,
  `_execute_query` ghi lại câu lệnh và tham số. Ca kiểm thử soi chữ của câu lệnh và thứ tự tham số.
- `FakeNotificationDatabase` là một bảng `UserNotifications` trong bộ nhớ, có đủ bốn hàm mà `NotificationStore` gọi và
  một đồng hồ tự nhích một giây mỗi lần hỏi. `FastStore` là `NotificationStore` thật với các chu kỳ rút xuống vài phần
  trăm giây. Luồng nền chạy thật; ca kiểm thử chờ bằng `wait_until`.

| Lớp | Hành vi được chốt |
|---|---|
| `SaveNotificationTests` | Câu `MERGE` có `HOLDLOCK` và đúng thứ tự tham số; tiêu đề, nội dung dài bị cắt, mức độ lạ thành `info`; nhánh cập nhật không bao giờ ghi `ReadAt` về NULL; đầu vào sai bị chặn trước khi chạy câu lệnh; thiếu bảng thì ghi một cảnh báo và không hỏi lại trong 10 phút; lỗi khác trả nguyên |
| `ListNotificationsTests` | Chế độ lịch sử và chế độ thay đổi dựng đúng điều kiện; giá trị không bao giờ nằm trong chữ của câu lệnh; đầu vào sai bị từ chối |
| `MarkAndSendTests` | Đánh dấu tất cả, đánh dấu theo lô, danh sách rỗng không gửi gì, dừng ở lô lỗi đầu tiên; gửi theo quyền, theo email, cho mọi người; phải chỉ định đúng một nhóm người nhận; `resolve_notifications()`, `purge_notifications()`, `list_own_login_devices()` |
| `NotificationStoreTests` | Đăng nhập nạp lịch sử mà không dội bong bóng; thông báo mới, nội dung mới, trạng thái đã đọc được ghi; `persist=False` không được ghi; thông báo của máy khác tới và được báo; đọc ở máy khác được áp vào đây; thứ mình vừa ghi không bị báo lại; lượt đọc toàn bộ bù phần lượt hỏi nhanh bỏ sót; `stop()` ghi nốt rồi không ghi gì thêm; thiếu bảng thì chuông vẫn chạy và tự bật khi có bảng; mất mạng thì thử lại, không mất gì; lỗi bất ngờ không làm chết luồng; dòng quá hạn bị xóa lúc đăng nhập, và thông báo báo lại sau hạn giữ thành dòng mới |

**Khi nào phải sửa.** Thêm cột vào bảng: sửa `_NOTIFICATION_ROW`, `test_merge_statement_and_parameters` và
`FakeNotificationDatabase` cùng lúc. Đổi chu kỳ mặc định thì không phải sửa gì, vì `FastStore` ghi đè mọi chu kỳ.

### `tests/test_app_notices.py`

**Bảo vệ điều gì.** Năm thông báo do phần mềm tự tạo: nội dung, người nhận, và trên hết là việc **không báo lặp**. Mã được
giải thích ở [12f_luu_thong_bao.md](12f_luu_thong_bao.md).

**Cách dựng.** Các hàm `*_notice()` là hàm thuần nên ca kiểm thử gọi thẳng và soi `Notice` trả về. `UpdateJournalTests`
ghi tệp nhật ký vào thư mục tạm và truyền đồng hồ giả qua tham số `now`. Dịch vụ CSDL là `mock.Mock` hoặc một lớp vài
dòng.

| Lớp | Hành vi được chốt |
|---|---|
| `UpdateJournalTests` | Lần chạy đầu, chạy lại cùng bản, quay về bản cũ đều không báo; lên bản mới thì báo kèm ghi chú đã giữ; ghi chú của bản khác không bị dùng nhầm; mỗi tài khoản được báo một lần, và việc đó còn nguyên sau khi mở lại phần mềm; quá 7 ngày thì thôi báo; 1.0.10 lớn hơn 1.0.9; tệp hỏng, trường hỏng, thư mục không ghi được đều không ném lỗi |
| `UpdateNoticeTests` | Nội dung và mã của hai thông báo về cập nhật; thông báo "đang chờ cài" không được lưu; thêm hai lần vào kho vẫn là một dòng |
| `AccountNoticeTests` | Nội dung nêu tên, email và việc cần làm; không có `UserId` thì mã dựng từ email; gửi cho quyền Admin; lỗi khi gửi không bao giờ ném ra; kích hoạt xong thì dọn đúng mã |
| `NewDeviceNoticeTests` | Máy chưa từng thấy thì báo; máy đã biết, lần đăng nhập đầu tiên, lịch sử không có tên máy đều không báo; dòng thiếu hoặc hỏng không ném lỗi |
| `SchedulerNoticeTests` | Lỗi và lỡ giờ ra hai thông báo khác mức độ; chạy tốt và bỏ qua thì không báo; tác vụ lỗi cả ngày chỉ có một mã mỗi ngày; mã tác vụ rất dài vẫn vừa cột 128 ký tự |
| `NoticeSendTests` | `send()` chuyển đúng mã cố định xuống `send_notification()` |

**Khi nào phải sửa.** Thêm một hàm `*_notice()` mới: thêm ca kiểm cho nội dung, cho trường hợp KHÔNG báo, và cho mã
(hai sự việc khác nhau ra hai mã, một sự việc lặp lại ra một mã). Đổi câu chữ của thông báo: sửa chuỗi mong đợi ở đây
và ở `tests/test_auth_adapter.py`, `tests/test_gui_login_flows.py`.

### `tests/test_sql_agent_jobs.py`

**Bảo vệ điều gì.** Tạo và xóa job sao lưu trong SQL Server Agent: lịch CRON dịch đúng sang tham số của Agent, tên có dấu
nháy được thoát, và lỗi giữa chừng thì hoàn tác hết. Mã được giải thích ở
[11b_sql_agent_va_phien_sql.md](11b_sql_agent_va_phien_sql.md).

**Cách dựng.** `FakeSession` ghi lại mọi câu lệnh, giả được mô hình khôi phục (`recovery`), job đã có (`existing`) và câu
lệnh sẽ lỗi (`fail_on`). `FakeCursor` trả kết quả cho vài câu `SELECT` cần thiết.

| Lớp | Hành vi được chốt |
|---|---|
| `ScheduleTranslationTests` | Ba lịch mặc định của trang sao lưu; lịch ngày, tháng; biểu thức không hỗ trợ bị từ chối; lệnh của bước job |
| `JobCreationTests` | Ba job trong một giao dịch, job cũ cùng tên bị xóa trước; CSDL chế độ SIMPLE không có job LOG; lỗi thì `rollback` (`test_error_rolls_back_everything`); chỉ xóa job đang có |

### `tests/test_sql_monitor.py`

**Bảo vệ điều gì.** Các kết luận của mục Giám sát: CSDL nào đang được sao lưu tự động, CSDL nào có vấn đề, dòng nhật ký
nào nghiêm trọng. Đây là phần dễ sai âm thầm nhất, vì kết luận sai vẫn hiển thị bình thường. Mã được giải thích ở
[13a_sql_server_monitor.md](13a_sql_server_monitor.md).

**Cách dựng.** Phần lớn là hàm thuần với thời điểm cố định `NOW`. Hàm phụ `pattern()` dựng lịch sử sao lưu, `database()`
dựng một CSDL. Phần cần truy vấn dùng `FakeSqlSession` (kèm `FakeCursor`) và `standard_edition_responses()`.

| Lớp | Hành vi được chốt |
|---|---|
| `FormattingTests` | Ngày giờ và lịch của Agent thành chữ; khoảng thời gian, dung lượng; che mật khẩu trong lệnh (`test_passwords_are_masked`); phân loại dòng nhật ký |
| `BackupCommandDetectionTests` | Nhận ra lệnh sao lưu viết theo nhiều cách (T-SQL, Ola Hallengren, PowerShell); không nhận nhầm lệnh khác |
| `BackupAssessmentTests` | Phân biệt tự động, bấm tay, đã ngừng, chưa từng sao lưu |
| `HealthAssessmentTests` | Mỗi vấn đề của CSDL ra đúng lời báo và mức độ; `tempdb` không bị báo nhầm |
| `WindowsTaskParsingTests` | Chỉ giữ tác vụ Windows có sao lưu; che mật khẩu; chịu được BOM và đối tượng đơn lẻ |
| `BackupOverviewTests` | Ghép cả bức tranh: Agent dừng thì job không được tính là bảo vệ; bản Express không có Agent; thiếu quyền ở một phần thì thành ghi chú, không hỏng cả trang |
| `ErrorLogTests` | Câu đọc nhật ký ghép an toàn, dòng trùng chỉ giữ một, lọc ra bản sao lưu lỗi |
| `DashboardDataTests` | Dữ liệu trả về đúng cấu trúc mà Dashboard vẽ; không đọc được nhật ký lỗi thì ghi "?" |

**Khi nào phải sửa.** Đổi chữ trong câu truy vấn của `sql_server_monitor.py` có thể làm đoạn nhận diện không còn khớp:
lỗi hiện ra là "Câu truy vấn chưa được giả lập". Sửa `standard_edition_responses()`, và nhớ rằng
`tests/test_gui_smoke.py` cũng dùng nó.

### `tests/test_safety_guards.py`

**Bảo vệ điều gì.** Sáu chốt an toàn nằm rải rác ở nhiều tệp mã, gom về một chỗ.

**Cách dựng.** Không có lớp cơ sở. `ChangeRoleValidationTests` và `OtpExpiryTests` tạo `MyDatabase` bằng `__new__`, không
chạy `__init__` nên không mở kết nối. `OtpExpiryTests` thay `_transaction()` bằng một con trỏ giả ghi lại câu SQL và tham
số; hàm `clock(skew)` tạo một lớp `datetime` có `now()` chạy lệch, để giả lập máy sai giờ. Hai lớp chỉ chạy trên Windows.

| Lớp | Hành vi được chốt |
|---|---|
| `NormalizeExtensionsTests` | Đuôi tệp ở mục "Dọn tệp sao lưu cũ" luôn có dấu chấm; một mục sai thì từ chối cả danh sách; `bak` không còn khớp tệp `ghichu_bak` |
| `BatchSelfDeleteTests` | Tệp `.cmd` tạm (có thể chứa mật khẩu) tự xóa **trước** khi dừng chờ phím; chạy `cmd.exe` thật |
| `ChangeRoleValidationTests` | `change_role_user()` từ chối quyền không có trong `LIST_PERMISSION` trước khi chạm CSDL |
| `OtpExpiryTests` | Máy người dùng lệch giờ (nhanh 45 phút, chậm 30 phút, sai 400 ngày) vẫn gửi khoảng 600 giây, và không gửi mốc giờ nào cho máy chủ (`test_a_wrong_pc_clock_does_not_change_the_lifetime`); hạn đã qua hoặc quá xa được chặn thành `-1` hoặc `86400`; hạn không có múi giờ bị từ chối trước khi chạy SQL |
| `SingleInstanceTests` | Bản thứ hai bị từ chối; bản đang chạy có quyền quản trị cũng được nhận ra là "đã chạy" |
| `LegacyLoginConfigTests` | Dọn mật khẩu và token trong tệp cấu hình cũ; tệp hỏng thì báo lỗi, không ghi đè |

Tài liệu mã liên quan: [03_utils.md](03_utils.md), [11a_backup_database_admin_frame.md](11a_backup_database_admin_frame.md),
[12a_database_service.md](12a_database_service.md).

### `tests/test_core.py`

**Bảo vệ điều gì.** Phần logic nền mà mọi trang dựa vào: đường dẫn, `.env`, mã hóa cấu hình, thông số kết nối CSDL, dịch
CRON, ghép dòng lệnh Windows, và trình quản lý tác vụ tự động.

**Cách dựng.** Mỗi ca tự tạo thư mục tạm. Ca nào đụng tới biến môi trường thì dùng tên có tiền tố `UNITTEST_` hoặc truyền
`environ={...}` vào hàm, không sửa `os.environ` thật. Lỗi SQL được dựng bằng `pyodbc.Error`, không cần kết nối.

| Lớp | Hành vi được chốt |
|---|---|
| `PathsTests` | Tìm tài nguyên không phụ thuộc thư mục đang đứng; tệp ghi ra không bao giờ nằm trong thư mục dự án hay thư mục cài đặt |
| `EnvironmentTests` | `.env` không ghi đè biến thật; đọc được tệp có BOM; `decode_secret()`, `env_flag()` |
| `SecretAndConfigTests` | Mã hóa khứ hồi; sai mục đích thì không giải mã được; cấu hình sao lưu mã hóa mật khẩu trên đĩa, tệp cũ dạng thường vẫn đọc được |
| `ProtectedJsonTests` | Mật khẩu dạng thường được mã hóa ngay lần đọc đầu; tệp hỏng và tệp từ máy khác được phân biệt |
| `SessionStorePathTests` | Hai ứng dụng cùng mẫu không ghi đè, không xóa phiên của nhau |
| `DatabaseSettingsTests` | Mã nguồn không có tài khoản; tệp đi kèm chương trình không bao giờ cấp mật khẩu; biến môi trường thắng tệp; giá trị sai bị từ chối |
| `SqlServerSessionTests` | Thoát tên và chuỗi SQL; lỗi SQL dịch sang tiếng Việt; chuỗi kết nối; chưa kết nối thì báo `NotConnectedError` |
| `CronToSchtasksTests` | Biểu thức CRON được và không được hỗ trợ |
| `TaskXmlTests` | XML của tác vụ Windows: tham số dài, ký tự đặc biệt, lặp mỗi N phút, lịch tháng |
| `WindowsCommandLineTests` | Giữ tiền tố đường dẫn mạng `\\`; dòng lệnh trong tệp `.cmd` tới đích đúng từng tham số (chạy `cmd.exe` thật) |
| `ScheduleSpecTests` | Chuẩn hóa và mô tả lịch bằng chữ; lịch sai bị từ chối |
| `TaskManagerTests` | Bật tác vụ khi thiếu tham số bị từ chối; thiết lập còn nguyên sau khi mở lại; bật sau giờ hẹn thì không chạy ngay; mọi tác vụ có sẵn đều hợp lệ |

**Cô lập cấu hình CSDL.** `test_shipped_default_file_never_supplies_password` gọi `load_draft()` không kèm `config_path`,
nên phải tự giả lập máy sạch. Đây là khuôn để chép khi viết ca tương tự:

```python
            with mock.patch.object(db_config, "shipped_data_path", lambda _name: shipped), \
                    mock.patch.object(DatabaseSettings, "local_config_path", staticmethod(lambda: local)), \
                    mock.patch.object(db_config.db_embedded_config, "_embedded_module", lambda: None), \
                    mock.patch.object(db_config.db_machine_config, "machine_config_path",
                                      lambda: Path(folder, "machine", "database.json")):
```

**Khi nào phải sửa.** `test_unconfigured_machine_is_reported` so tên CSDL mặc định là `DucQuanApp`: đổi tên mặc định trong
`DatabaseSettings` thì sửa ca này. Thêm tác vụ vào `builtin_tasks.py` thì không phải sửa gì, trừ khi lịch mặc định sai.

Tài liệu mã liên quan: [02_core.md](02_core.md), [03_utils.md](03_utils.md), [14a_cau_hinh_csdl.md](14a_cau_hinh_csdl.md),
[09a_backup_schedule_frame.md](09a_backup_schedule_frame.md), [15a_lap_lich.md](15a_lap_lich.md).

### `tests/test_scheduler.py`

**Bảo vệ điều gì.** Bộ lập lịch chạy đúng giờ, chạy bù đúng một lần sau khi máy tắt, không chạy chồng, không chết vì một
tác vụ lỗi, và dừng nhanh. Mã được giải thích ở [15a_lap_lich.md](15a_lap_lich.md).

**Cách dựng.** `FakeClock` bắt đầu ở 06:00 ngày 10/03/2026. Hàm phụ `make()` tạo `JobScheduler` với
`max_wait_seconds=0.01` để luồng nền kiểm tra đồng hồ liên tục; `tearDown` dừng mọi bộ lập lịch đã tạo.

Một ca điển hình: chỉnh đồng hồ, rồi chờ luồng nền phản ứng.

```python
        self.clock.set(datetime(2026, 3, 10, 7, 0, 1))
        self.assertTrue(wait_until(lambda: len(runs) == 1))
        self.assertTrue(wait_until(lambda: job.last_status == "ok"))
        self.assertEqual(job.next_run, datetime(2026, 3, 11, 7, 0))
```

| Lớp | Hành vi được chốt |
|---|---|
| `ParseClockTests` | Các cách ghi giờ được chấp nhận và bị từ chối |
| `TriggerTests` | Lần chạy kế tiếp của lịch ngày, tuần, tháng, lặp; ngày 31 lùi về ngày cuối tháng |
| `SchedulerTests` | Chạy và lặp lại; lỗi không dừng lịch; thử lại sau lỗi; chạy bù khi mở lại (`test_catch_up_after_restart`); đăng ký lần đầu không chạy ngay; không chạy chồng; tạm dừng, đổi lịch, chạy ngay; tệp trạng thái là JSON hợp lệ; `shutdown()` không đứng chờ việc đang xếp hàng ở luồng giao diện |
| `LegacyApiTests` | Cách gọi cũ của `Schedule_Auto` vẫn chạy |

**Khi nào phải sửa.** Đổi quy tắc chạy bù là đổi hành vi có chủ đích: xem lại cả năm ca có chữ `catch_up`, `missed`,
`late`, `first_registration`.

### `tests/test_appearance.py`

**Bảo vệ điều gì.** Chế độ sáng/tối được nhớ giữa các lần mở, và tệp cài đặt hỏng không làm phần mềm dừng. Mã được giải
thích ở [06c_gui_dieu_huong_thong_bao.md](06c_gui_dieu_huong_thong_bao.md).

**Cách dựng.** Không dựng cửa sổ. Tệp cài đặt nằm trong thư mục tạm; `ctk.set_appearance_mode` được thay bằng `mock`.

| Lớp | Hành vi được chốt |
|---|---|
| `NormalizeTests` | Chữ hoa, khoảng trắng, giá trị lạ đều về một chế độ hợp lệ; nhãn trong ô chọn đổi ngược lại được |
| `StorageTests` | Lưu rồi đọc lại; giữ các cài đặt khác trong tệp; tệp hỏng dùng mặc định; không ghi được thì trả `False`, không ném lỗi |
| `ApplyTests` | Áp dụng và ghi nhớ; áp dụng mà không ghi nhớ; nơi lưu mặc định là thư mục dữ liệu của người dùng |

### `tests/test_home_helpers.py`

**Bảo vệ điều gì.** Các hàm thuần của trang chủ, tách riêng để chạy ở mức `quick`, không cần màn hình. Mã được giải thích
ở [06b_gui_trang_chu.md](06b_gui_trang_chu.md).

**Cách dựng.** `make_account(**overrides)` tạo một tài khoản mẫu; ca kiểm thử chỉ nêu trường cần đổi.

| Lớp | Hành vi được chốt |
|---|---|
| `TimeTests` | Giờ UTC của CSDL đổi sang giờ máy; ngày Windows không đổi được thì giữ nguyên, không ném lỗi |
| `FoldTextTests` | Bỏ dấu tiếng Việt và chữ hoa để tìm kiếm |
| `AccountTests` | Phân biệt "chờ kích hoạt" với "đã khóa"; ghép dữ liệu theo mã tài khoản; dòng thiếu cột bị bỏ kèm cảnh báo; số liệu tổng quan |
| `CsvSafeTests` | Giá trị giống công thức Excel (`=1+1`, `@SUM(A1)`) được thêm dấu nháy ở đầu |
| `EmailPatternTests` | Mẫu kiểm tra địa chỉ email của hộp thoại tạo tài khoản |

### `tests/test_markdown_view.py`

**Bảo vệ điều gì.** Phần không cần giao diện của bộ hiển thị Markdown. Phần vẽ lên màn hình nằm ở `MarkdownRendererTests`
trong `tests/test_gui_smoke.py`. Mã được giải thích ở
[08b_markdown_va_chatbot_client.md](08b_markdown_va_chatbot_client.md).

- `LatexToTextTests`: công thức LaTeX thành chữ Unicode (`\frac{1}{2}` → `1/2`); lệnh lạ không làm dừng; chữ không có dạng
  chỉ số trên thì viết `^(...)`.
- `HelperTests`: đổi dấu công thức nhưng bỏ qua đoạn mã; độ rộng hiển thị của chữ có dấu và chữ CJK.

Thêm một lệnh LaTeX mới thì thêm một dòng vào từ điển `cases` của `test_common_cases`.

### `tests/test_gui_smoke.py`

**Bảo vệ điều gì.** Mỗi trang chính dựng được, bấm được các nút chính và không ném lỗi. Tệp cũng chứa hạ tầng mà các tệp
`test_gui_*` khác nhập vào, nên **đừng đổi tên** `FakeDatabase`, `FakeAuthDatabase`, `FakeSessionStore`, `GuiTestCase`.

**Cách dựng.** Xem [Hạ tầng dùng chung](#hạ-tầng-dùng-chung). Trang cơ sở dữ liệu ghi tệp cấu hình qua
`database_window.data_path`, nên mọi ca dùng trang đó đều thay hàm này để trỏ vào thư mục tạm.

| Lớp | Hành vi được chốt |
|---|---|
| `HomePageTests` | Nạp danh sách, chọn, khóa tài khoản; hủy trang khi tác vụ nền còn chạy không gây lỗi (`test_destroy_while_task_running_is_safe`) |
| `DatabasePageTests` | Mở được mọi mục khi chưa kết nối; chỉ một trang con hiện tại một thời điểm |
| `SchedulePageTests` | Sửa lịch, thiếu tham số thì không lưu, chạy ngay và thấy kết quả trong bảng |
| `LoginWindowTests` | Sai và đúng mật khẩu; không ghi nhớ thì không lưu phiên ra đĩa; đóng cửa sổ báo cho nơi mở |
| `MarkdownRendererTests` | Dấu cú pháp Markdown không lọt ra màn hình; khối mã giữ nguyên |
| `AppearanceModeTests` | Đổi sáng/tối khi trang đang mở |
| `DpiHelperTests` | Vá lỗi rò rỉ của CustomTkinter 5.2.2; widget đã ẩn không tự hiện lại khi đổi tỉ lệ |
| `TkFinalizerTests` | Đối tượng Tk bị hủy ở luồng nền được dọn trên luồng giao diện, không treo |
| `MonitoringPageTests` | Dashboard có số liệu thật và lùi về dữ liệu minh họa; mọi thẻ giám sát nạp được, che mật khẩu, xuất CSV an toàn |
| `AgentJobPanelTests` | Khung SQL Server Agent chỉ hiện khi máy chủ có Agent |
| `DatabaseSetupDialogTests` | Hộp thoại cấu hình CSDL lưu có mã hóa, không hiện mật khẩu đã lưu, không gửi nó cho máy chủ khác |

**Khi nào phải sửa.**

- Thêm một thẻ giám sát hoặc truy vấn mới: bổ sung `monitoring_responses()`.
- Nâng cấp CustomTkinter: chạy `DpiHelperTests` đầu tiên, vì `src/gui/dpi.py` can thiệp vào phần bên trong thư viện.
- Các ca đọc thuộc tính riêng (`page._selected`, `dialog._save()`): đổi tên thuộc tính thì ca đỏ dù giao diện vẫn đúng.

Tài liệu mã liên quan: [04_gui_ha_tang.md](04_gui_ha_tang.md),
[07a_gui_cau_hinh_csdl_lap_lich.md](07a_gui_cau_hinh_csdl_lap_lich.md),
[10a_backup_monitor_frame.md](10a_backup_monitor_frame.md), [02_core.md](02_core.md).

### `tests/test_gui_home.py`

**Bảo vệ điều gì.** Chức năng đầy đủ của trang chủ, đặc biệt là chốt không cho quản trị viên tự khóa, xóa hay hạ quyền
chính mình. Mã được giải thích ở [06b_gui_trang_chu.md](06b_gui_trang_chu.md).

**Cách dựng.** `HomeDatabase` mở rộng `FakeDatabase` với bốn tài khoản đủ loại, và `failures` để buộc một hàm trả lỗi.
`HomePageTestCase` dựng trang với phiên đăng nhập `Admin@Example.com`, cố ý viết hoa khác đi để thử việc so khớp. Các hàm
phụ `load()`, `select()`, `emails()` giúp ca kiểm thử ngắn.

| Lớp | Hành vi được chốt |
|---|---|
| `SearchFilterSortTests` | Mở lần đầu tự nạp đúng một lần; ô số liệu lọc bảng; tìm không dấu; lọc kết hợp; sắp xếp ba trạng thái; dòng trống luôn nằm cuối |
| `ExportTests` | CSV có BOM, chặn công thức Excel, chỉ xuất dòng đang hiện; không có gì để xuất thì cảnh báo |
| `SelfProtectionTests` | Bốn thao tác lên chính mình bị chặn và **không gọi CSDL**; đổi mật khẩu hoặc đặt lại quyền của chính mình thì hộp xác nhận báo trước việc phải đăng nhập lại; tài khoản khác vẫn quản lý được; nút không kẹt khi lượt nạp lại lỗi; liên kết Google xong thì báo phiên đã cấp hết hiệu lực, lời báo khác nhau cho chính mình và cho người khác (`test_linking_google_says_that_saved_sessions_stop_working`); kích hoạt thành công thì thông báo "Tài khoản mới chờ kích hoạt" của mọi quản trị viên được đánh dấu đã xử lý, còn khóa tài khoản hoặc kích hoạt thất bại thì không đụng tới thông báo; dọn thông báo thất bại không làm việc kích hoạt bị báo lỗi |
| `CreateAccountTests` | Tạo → kích hoạt → cấp quyền đúng thứ tự; lỗi một phần thành cảnh báo; kết quả về muộn không đóng nhầm hộp thoại mới; hộp thoại kiểm biểu mẫu |

**Khi nào phải sửa.** Thêm cột vào bảng tài khoản: sửa tiêu đề trong
`test_visible_accounts_are_written_as_excel_safe_csv`. Thêm thao tác nguy hiểm mới lên tài khoản: thêm nó vào
`test_admin_cannot_lock_delete_demote_or_revoke_own_account`.

### `tests/test_gui_home_sessions.py`

**Bảo vệ điều gì.** Khung "Phiên đăng nhập" của trang chủ: ai đang đăng nhập ở máy nào, lịch sử, tự nạp lại, và nút đăng
xuất từng thiết bị. Mã được giải thích ở [06b_gui_trang_chu.md](06b_gui_trang_chu.md).

**Cách dựng.** `SessionsDatabase` mở rộng `HomeDatabase` với một danh sách phiên mẫu (đang mở phần mềm, đã tắt phần mềm,
phiên của máy này, phiên đã đăng xuất, phiên do bản cũ tạo) và hai hàm `list_login_sessions()`, `revoke_session_by_id()`
ghi lại lời gọi. `SessionsPanelTestCase` dựng trang chủ thật và lấy khung qua `page.sessions_panel`.

| Lớp | Hành vi được chốt |
|---|---|
| `ListingTests` | Mở trang là thấy tài khoản, máy, người dùng Windows, trạng thái; chọn một tài khoản thì chỉ còn phiên của tài khoản đó; chọn lại đúng tài khoản cũ không truy vấn lại; "Lịch sử" hiện cả phiên đã kết thúc; thiếu bảng ghi nhịp thì dòng trạng thái giải thích; bảng hẹp thì ẩn cột phụ |
| `LoadingTests` | Nút "Làm mới" của trang nạp lại cả phiên; dòng đang chọn và nút bấm còn nguyên sau khi nạp lại; **kết quả về muộn của tài khoản trước bị bỏ**; nạp lỗi thì giữ dòng cũ và báo ở dòng trạng thái, không bật hộp thoại |
| `AutoRefreshTests` | Chỉ tự nạp khi trang đang hiện; cửa sổ ẩn ở khay thì không nạp; không xếp lượt thứ hai khi lượt trước chưa xong; lỗi liên tiếp làm chu kỳ thưa dần |
| `RevokeDeviceTests` | Gọi `revoke_session_by_id()` đúng mã phiên và email; đăng xuất được phiên của chính mình ở máy khác; **phiên đang dùng trên máy này bị từ chối và không gọi CSDL**; từ chối xác nhận thì không làm gì; lỗi thì nút bấm mở lại |

**Khi nào phải sửa.** Thêm cột vào bảng phiên: sửa `_COLUMNS` và `_row_values()` rồi cập nhật
`test_first_show_lists_who_is_logged_in_and_where`. Trang giao diện giả lập CSDL khác cũng cần hai hàm
`list_login_sessions()` và `revoke_session_by_id()` nếu muốn khung hoạt động; thiếu thì khung chỉ hiện một dòng báo.

### `tests/test_gui_login_flows.py`

**Bảo vệ điều gì.** Các luồng phụ của màn hình đăng nhập. Theo docstring, mỗi ca giữ lại một lỗi vận hành đã từng xảy ra.
Mã được giải thích ở [06a_gui_dang_nhap.md](06a_gui_dang_nhap.md).

**Cách dựng.** `LoginFlowTestCase` mở cửa sổ đăng nhập thật với `FlowDatabase`, `FakeEmailSender` và
`FailingOAuthService`. Mọi hộp thoại được gom vào `self.warnings` và `self.infos`:

```python
        for name, target in (("showwarning", self.warnings), ("showinfo", self.infos)):
            patcher = mock.patch.object(
                login_gui.messagebox, name,
                lambda title, message, _target=target, **_options: _target.append((title, message)))
            patcher.start()
            self.addCleanup(patcher.stop)
```

| Lớp | Hành vi được chốt |
|---|---|
| `RegistrationTests` | Tài khoản chưa kích hoạt thì nhắc chờ, không mời "Hãy đăng nhập", và quản trị viên được gửi đúng một thông báo "chờ kích hoạt"; mật khẩu quá dài bị chặn ngay trên biểu mẫu |
| `PasswordResetTests` | Mật khẩu quá dài bị chặn **trước** khi mã OTP bị tiêu; email chưa đăng ký được giải thích; OTP gửi đúng người |
| `OAuthFailureTests` | Đăng nhập Google lỗi xong, lần đăng nhập bằng mật khẩu kế tiếp không bị hủy lặng lẽ |

### `tests/test_gui_app_toplevel.py`

**Bảo vệ điều gì.** Cửa sổ phụ của ứng dụng (đăng nhập, cấu hình CSDL, tạo tài khoản, đổi tên cuộc trò chuyện) hiện ra đúng một lần, đúng chỗ,
mang icon của ứng dụng, và ô được chọn giữ được con trỏ nhập liệu. Lỗi từng xảy ra: bấm "Thêm tài khoản" thì một cửa
sổ kiểu Tk hiện ra, biến mất, rồi hiện lại ở chỗ khác với icon khác. Mã được giải thích ở mục
`src/gui/app_toplevel.py` của [04_gui_ha_tang.md](04_gui_ha_tang.md).

**Cách dựng.** `SampleDialog` là một `AppToplevel` nhỏ (một ô nhập, một nút), dựng theo đúng thứ tự của hộp thoại
thật: `title()`, `resizable(False, False)`, các widget, rồi `present()`. Nó đếm số lần cửa sổ được hiện (`<Map>`) và
bị ẩn (`<Unmap>`), chỉ tính sự kiện của chính cửa sổ vì sự kiện của widget con cũng đi qua cửa sổ:

```python
    def _count(self, event, name):
        if event.widget is self:            # sự kiện của widget con cũng đi qua cửa sổ: không đếm
            setattr(self, name, getattr(self, name) + 1)
```

Lớp `AppToplevelTests`:

| Ca | Hành vi được chốt |
|---|---|
| `test_window_stays_hidden_until_present_is_called` | Dựng xong mà chưa gọi `present()` thì cửa sổ chưa hiện lần nào |
| `test_window_is_shown_exactly_once` | Số lần hiện, số lần ẩn đúng bằng (1, 0). Dùng thẳng `CTkToplevel` thì là (2, 1) |
| `test_window_is_transparent_until_its_content_has_been_painted` | Vừa `present()` xong cửa sổ còn trong suốt; vẽ xong thì đục hoàn toàn |
| `test_window_appears_even_when_no_paint_request_arrives` | Không có `<Expose>` nào thì hẹn giờ dự phòng vẫn cho cửa sổ hiện |
| `test_closing_before_the_reveal_cancels_the_pending_callbacks` | Đóng cửa sổ trước khi kịp hiện: không còn lệnh `after` nào bị bỏ lại |
| `test_application_icon_is_set_and_the_library_icon_is_refused` | Icon của ứng dụng được đặt; icon của CustomTkinter không tới được Tk |
| `test_dialog_sits_over_its_visible_owner` | Cửa sổ mốc đang hiện: hộp thoại là cửa sổ con và cân giữa theo chiều ngang |
| `test_hidden_owner_gives_a_standalone_window_in_the_middle_of_the_screen` | Cửa sổ mốc đang ẩn: cửa sổ độc lập ở giữa màn hình |
| `test_modal_dialog_keeps_the_grab_and_the_chosen_field_keeps_the_focus` | Hộp thoại giữ quyền nhập liệu; con trỏ nằm ở ô đã chọn, không bị thư viện trả về cửa sổ cũ |

Lớp `AppInputDialogTests` thử hộp hỏi một dòng chữ `AppInputDialog`. `get_input()` chờ tới khi hộp thoại đóng, nên
hàm phụ `ask()` hẹn sẵn thao tác của "người dùng" bằng `after(150, ...)` trước khi gọi nó, và hẹn thêm một lệnh tự
đóng sau 5 giây để một lỗi không làm treo cả bộ kiểm thử:

| Ca | Hành vi được chốt |
|---|---|
| `test_typed_text_is_returned_when_the_user_presses_enter` | Gõ chữ rồi nhấn Enter: `get_input()` trả đúng chữ đã gõ |
| `test_initial_value_is_prefilled_selected_and_the_dialog_is_modal` | Giá trị điền sẵn có trong ô và được bôi đen; hộp thoại giữ quyền nhập liệu, con trỏ ở ô nhập |
| `test_cancel_escape_and_the_close_button_all_return_none` | Nút "Hủy", phím Esc, nút X: đều trả `None` dù đã gõ chữ |

**Khi nào phải sửa.** Nâng phiên bản CustomTkinter: chạy tệp này trước tiên. Ca thứ hai đỏ nghĩa là thư viện đã đổi
cách hẹn giờ trong `CTkToplevel` và `AppToplevel` phải được chỉnh theo. Ca về icon thay `tkinter.Wm.wm_iconbitmap`
bằng hàm giả và chỉ xét lời gọi của chính hộp thoại, vì cửa sổ gốc dùng chung của bộ kiểm thử cũng tự đặt icon.

### `tests/test_gui_chat.py`

**Bảo vệ điều gì.** Trang Trò chuyện: nhận chữ dần dần, dừng, thử lại, mất kết nối, hết phiên, chế độ xem của quản trị
viên. Mã được giải thích ở [08a_gui_tro_chuyen.md](08a_gui_tro_chuyen.md).

**Cách dựng.** `FakeChatbotClient` thay client thật; gán đè `ask_stream` hoặc `connect` để tạo tình huống. `ChatTestCase`
có `open_page()` dựng trang, `ask()` gửi câu hỏi, `text()` đọc khung chat, `click()` bấm vào chữ bấm được bằng sự kiện
chuột thật. Sau mỗi ca, `_close_page()` tự gọi `assert_no_tk_errors()`.

| Lớp | Hành vi được chốt |
|---|---|
| `ChatConversationTests` | Mở, hỏi, đổi tên (hộp nhập được điền sẵn tiêu đề cũ, câu trả lời được bỏ khoảng trắng thừa, bấm Hủy thì không đổi), lưu trữ, sao chép; chữ hiện ra khi còn đang nhận; chuyển nhanh giữa hai cuộc chỉ hiện cuộc cuối |
| `ChatFailureTests` | Dừng thì mở khóa ngay và giữ phần đã có; đứt giữa chừng thử lại được trong cùng cuộc; lỗi lạ không khóa trang |
| `ChatConnectionTests` | Hết phiên thì mời đăng xuất; tự nối lại khi trang đang hiện, không thử khi trang ẩn; đóng trang thì hủy câu trả lời |
| `ChatAdminTests` | Hội thoại người khác chỉ đọc; tài khoản thường không thấy công tắc |
| `ChatWidgetTests` | Thanh thông báo đứng yên ở mọi bề rộng; tìm không dấu; ô nhập cao dần tới giới hạn; nhóm ngày |

**Khi nào phải sửa.** Đổi chữ trên các nút bấm trong khung chat ("Thử lại", "Sao chép", "Sửa câu hỏi"...): `click()` tìm
theo chữ, nên phải đổi cùng.

### `tests/test_gui_notifications.py`

**Bảo vệ điều gì.** Chuông thông báo và thanh trên cùng, phần nhìn thấy được của dịch vụ thông báo. Mã được giải thích ở
[06c_gui_dieu_huong_thong_bao.md](06c_gui_dieu_huong_thong_bao.md).

**Cách dựng.** `TopBarTestCase` dựng `TopBar` với một `NotificationCenter` thật, không cần máy chủ. `badge()` đọc chữ trên
huy hiệu, `panel_text()` đọc bảng thông báo.

| Lớp | Hành vi được chốt |
|---|---|
| `BadgeTests` | Huy hiệu theo số chưa đọc, tối đa "99+"; thông báo từ luồng nền được xử lý trên luồng giao diện; hàm gọi lại hỏng không làm hỏng chuông |
| `PanelTests` | Mở, đọc, đóng; tự cập nhật khi đang mở; danh sách dài chia lượt và không nhảy chỗ đang xem; hủy khi sự kiện còn chờ |
| `TitleAndUserTests` | Tên trang và tài khoản đang đăng nhập |

### `tests/test_gui_doc_examples.py`

**Bảo vệ điều gì.** Mã ví dụ trong [HUONG_DAN_THEM_TRANG_DIEU_HUONG.md](../HUONG_DAN_THEM_TRANG_DIEU_HUONG.md) luôn chạy
được với mã nguồn hiện tại.

**Cách dựng.** Hàm `load_tests()` được `unittest` tự gọi. Nó nạp `report_window.py` từ `docs/vi_du/them_trang/` dưới tên
`gui.report_window`, rồi thêm các ca của `test_gui_report.py` vào danh sách chạy. Không chép gì vào `src`.

- `ExampleFilesTests`: có đủ ảnh biểu tượng cho giao diện sáng và tối.
- Các ca của ví dụ tự bị bỏ khi thư mục ví dụ không còn, hoặc khi dự án đã có `src/gui/report_window.py` của riêng mình.

**Khi nào phải sửa.** Đổi `BasePage`, `create_table()` hoặc `replace_rows()` làm ca này đỏ thì sửa cả ví dụ lẫn tài liệu
hướng dẫn.

### `docs/vi_du/them_trang/test_gui_report.py`

**Bảo vệ điều gì.** Trang mẫu "Báo cáo". Đây cũng là tệp để bạn chép khi viết kiểm thử cho trang mới.

- `CountByRoleTests`: phần tính toán, một hàm thường, không cần cửa sổ.
- `ReportPageTests`: mở trang thì bảng được nạp ở luồng nền đúng một lần; CSDL lỗi thì người dùng thấy đúng câu báo và nút
  được mở lại.

Mã của ví dụ được trích ở mục [Viết một ca kiểm thử mới](#viết-một-ca-kiểm-thử-mới).

### `tests/test_app_smoke.py`

**Bảo vệ điều gì.** Cả ứng dụng từ lúc mở tới lúc thoát. Mã được giải thích ở [05_main.md](05_main.md).

**Cách dựng.** Một lớp duy nhất, `AppSmokeTest`. Hàm `run_harness()` mở `tests/app_smoke_harness.py` trong tiến trình con,
chờ tối đa 120 giây, rồi đòi mã thoát 0 và chữ `APP_SMOKE_OK`.

| Ca | Tham số | Điều được chốt |
|---|---|---|
| `test_login_navigate_logout_exit` | (không có) | Mọi trang của Admin mở được; quyền thứ hai chỉ thấy và chỉ vào được trang của mình; chuông; đăng xuất xóa sạch trang và thông báo; không còn luồng treo; không có lỗi trong nhật ký |
| `test_first_run_database_setup` | `setup` | Chưa có cấu hình thì hỏi trước, đăng nhập sau; mật khẩu được mã hóa |
| `test_cancelling_first_run_setup_exits` | `setup-cancel` | Hủy lần đầu thì thoát |
| `test_urgent_update_is_announced_even_on_the_login_screen` | `restart-notice` | Báo trước khi tự khởi động lại; không giao được cho Updater thì hẹn lại |
| `test_locked_but_broken_database_config_exits_cleanly` | `locked-config` | Báo rồi thoát mã 1, không `TclError` |
| `test_failure_while_building_the_main_window_is_shown` | `broken-start` | Có hộp thoại lỗi, không tắt im lặng |
| `test_notifications_are_saved_and_come_back_at_the_next_login` | `notifications` | Đăng nhập nạp lại thông báo đã lưu; "đã cập nhật" và "thiết bị mới" hiện một lần; đã đọc và thông báo mới được ghi xuống CSDL; thông báo máy khác ghi thì hiện lên; đăng xuất rồi đăng nhập lại vẫn còn nguyên, không báo lặp |
| `test_session_revoked_elsewhere_returns_to_the_login_screen` | `remote-logout` | Mất kết nối CSDL không đăng xuất; đang mở hộp thoại thì chờ; phiên bị thu hồi thì về màn hình đăng nhập kèm đúng một câu báo; tự đăng xuất thì không có câu báo; tài khoản bị khóa và kho phiên lỗi vẫn đăng xuất được |

**Khi nào phải sửa.** Thêm hay bỏ trang trong `build_nav_items()` thì không phải sửa danh sách trang. Trang mới gọi CSDL ngay
khi mở thì thêm hàm tương ứng vào `FakeDatabase` của `tests/app_smoke_harness.py`; thiếu hàm sẽ thành một dòng lỗi trong
nhật ký và kịch bản báo trượt.

### `tests/test_update_service.py`

**Bảo vệ điều gì.** Phía phần mềm chính của cập nhật tự động: khi nào được bật, khi nào giao việc cho `Updater.exe`. Mã
được giải thích ở [14b_update_service.md](14b_update_service.md).

**Cách dựng.** Một thư mục tạm đóng vai thư mục cài đặt, có `Updater.exe` rỗng. `is_frozen` được thay để trả `True` như
khi chạy từ exe. Hàm phụ `_stage()` viết tệp `staged.json`. Việc mở tiến trình được thay bằng `mock`.

Một lớp, `UpdateServiceTests`:

- Chỉ bật khi chạy từ exe, có `Updater.exe` và đúng tên ứng dụng.
- Chỉ cài bản mới hơn và chưa quá số lần thử; cờ bỏ qua cập nhật được tôn trọng.
- `test_self_test_flag_matches_updater` đọc `update_app/updater/apply.py` để chắc hai phía dùng cùng một cờ chạy thử.

### `tests/test_update_server.py`

**Bảo vệ điều gì.** Máy chủ cập nhật chỉ cho tải tệp phát hành: không lộ khóa ký, không cho đi ra ngoài thư mục, không cho
ghi. Mã được giải thích ở [16d_phat_hanh_va_may_chu_cap_nhat.md](16d_phat_hanh_va_may_chu_cap_nhat.md).

**Cách dựng.** Mở máy chủ thật trên `127.0.0.1`, cổng ngẫu nhiên, phục vụ một thư mục tạm có cả tệp được phép lẫn tệp bí
mật. `request()` gửi nguyên văn đường dẫn, không rút gọn `..`.

| Lớp | Hành vi được chốt |
|---|---|
| `UpdateServerTests` | Tải được tệp phát hành; 14 kiểu đường dẫn nguy hiểm đều trả 404 (`test_hides_everything_else`); chỉ đọc; trang chỉ mục thoát ký tự HTML; `latest.json` thay được khi máy khách đang đọc |
| `SettingsTests` | Khối thông số đầu tệp: giá trị mẫu hợp lệ, điền sai thì nêu tên thông số, cổng bận được giải thích |

**Khi nào phải sửa.** `test_shipped_settings_are_valid` so `HOST`, `PORT` với giá trị của mẫu (`0.0.0.0`, `3838`) và đòi
thư mục phát hành có thật. Khi bạn đổi cổng cho dự án của mình, sửa ca này theo.

### `update_app/tests/test_updater.py`

**Bảo vệ điều gì.** Vòng đời của một bản cập nhật trên máy người dùng: tải ngầm, kiểm chữ ký, cài, khôi phục. Mục tiêu:
dù bị giả mạo, khóa tệp hay mất điện, máy vẫn còn một bản chạy được. Mã được giải thích ở
[16a_updater_loi.md](16a_updater_loi.md) và [16b_updater_tai_cai_dat.md](16b_updater_tai_cai_dat.md).

**Cách dựng.** Fixture `env`. Tệp này viết theo hàm, không có lớp kiểm thử. Lớp duy nhất là `_PowerCut`, một ngoại lệ kế
thừa `BaseException` để giả lập mất điện: không khối `except Exception` nào bắt được nó.

Luồng chuẩn trông như sau:

```python
    env.publish("1.0.1", NEW_FILES)
    staging.stage(env.context())
    applying.apply_staged(env.context())
    applying.rollback(env.context())
    assert env.read(EXE) == "v1"
```

| Nhóm | Ca tiêu biểu | Hành vi được chốt |
|---|---|---|
| Luồng chuẩn | `test_stage_then_apply_installs_new_version`, `test_rollback_restores_previous_version` | Tải không đụng bản đang chạy; cài rồi khôi phục được, kể cả tệp mới thêm |
| Chống giả mạo | `test_tampered_package_is_rejected`, `test_unsigned_is_refused_by_default`, `test_zip_slip_is_blocked` | Gói, bản kê khai, khóa sai đều bị từ chối; gói bị sửa sau khi tải cũng vậy |
| Lỗi giữa chừng | `test_locked_file_rolls_back_and_counts_attempt`, `test_power_cut_mid_swap_is_recovered_next_run` | Trả lại bản cũ, đếm số lần thử, quá số lần thì bỏ bản đó |
| Chạy thử bản mới | `test_self_test_fail_restores_old_version_and_marks_bad` | Bản không tự chạy được thì khôi phục và không tải lại |
| Dòng lệnh | `test_cli_stage_apply_status` | Mã thoát: 10 khi có việc đã làm, 0 khi không có gì mới, 2 khi thiếu cấu hình |

### `update_app/tests/test_install.py`

**Bảo vệ điều gì.** Trình cài lần đầu (`<app>-Setup.exe`). Cài hỏng thì máy phải như trước khi cài. Mã được giải thích ở
[16c_updater_cli_cai_dat_kiem_tra.md](16c_updater_cli_cai_dat_kiem_tra.md).

**Cách dựng.** Fixture `env`, thêm hai hàm phụ `_config()` và `_install()`. Hai ca chỉ chạy trên Windows.

- Máy trống: cài được vào thư mục có dấu tiếng Việt, và không tạo "bản trước" giả.
- Cài đè sửa được bản cùng số phiên bản, kể cả khi bản đó từng bị đánh dấu hỏng.
- Chữ ký sai hoặc bản không chạy được: máy trống thì không để lại gì, cài đè thì trả lại tệp cũ
  (`test_broken_build_leaves_machine_as_before`).
- Phần mềm đang chạy thì báo và không đụng tới.
- Thứ tự chọn nguồn; tải qua HTTP từ `update_server/server.py` thật; lối tắt có đường dẫn tiếng Việt.

### `update_app/tests/test_audit.py`

**Bảo vệ điều gì.** Bản build chứa bí mật thì không phát hành được. Mã được giải thích ở
[16c_updater_cli_cai_dat_kiem_tra.md](16c_updater_cli_cai_dat_kiem_tra.md).

**Cách dựng.** Viết vài tệp vào `tmp_path` bằng `_write()` rồi gọi `audit_build()`, hàm trả `(lỗi, cảnh báo)`.

- Tên tệp nhạy cảm bị chặn: `.env`, `private_key.pem`, `db_provision.json`...
- Chứng chỉ công khai của thư viện `certifi` được phép, nhưng xét **nội dung** chứ không xét tên: khóa bí mật mang tên
  `cacert.pem` vẫn bị chặn (`test_pem_with_anything_but_certificates_is_blocked`).
- Trường mật khẩu có giá trị trong JSON bị chặn; trường trống thì không.
- `test_publish_refuses_build_with_secrets`: việc phát hành dừng hẳn, không có `latest.json`.
- Gõ sai thư mục build thì báo lỗi, không in như một bản sạch.

### `update_app/tests/test_publish_cli.py`

**Bảo vệ điều gì.** Phần dòng lệnh của `tools/publish.py`. Người phát hành không lỡ tay phát hành nhầm. Mã được giải thích
ở [16d_phat_hanh_va_may_chu_cap_nhat.md](16d_phat_hanh_va_may_chu_cap_nhat.md).

**Cách dựng.** `_run_main(monkeypatch, argv, answers)` chạy `main()` với câu trả lời bàn phím chuẩn bị sẵn;
`answers=None` nghĩa là không có bàn phím. `_common(env)` cho bộ tham số nền. `_setup_exe()` tạo trình cài đặt giả.

| Nhóm | Hành vi được chốt |
|---|---|
| Số phiên bản | Tự tăng số cuối (`1.0.9` → `1.0.10`); từ chối tự tăng bản thử nghiệm; không lớn hơn bản đang phát hành thì giải thích |
| Hỏi xác nhận | `--confirm` luôn hỏi; không có bàn phím thì dừng, không lặng lẽ phát hành; `--yes` không bao giờ hỏi |
| Tham số | Tham số đứng sau thắng; thiếu thư mục thì nêu tên |
| Trình cài đặt | Chép cạnh `latest.json`; bản cũ (khác máy chủ hoặc khóa) làm dừng trước khi phát hành bất cứ thứ gì |
| Khóa ký | Thiếu khóa, sai mật khẩu, khóa khác cấu hình đều được báo; mật khẩu có dấu tiếng Việt dùng được |

### `update_app/tests/test_run_scripts.py`

**Bảo vệ điều gì.** Các tệp "sửa thông số rồi chạy" gọi đúng công cụ với đúng tham số. Mã được giải thích ở
[16d_phat_hanh_va_may_chu_cap_nhat.md](16d_phat_hanh_va_may_chu_cap_nhat.md).

**Cách dựng.** Fixture `calls` thay `call_venv` bằng hàm ghi lại tham số, nên không công cụ nào chạy thật. Fixture `built`
thay hai hàm đóng gói. `_set()` đổi một thông số và trượt nếu thông số đó không tồn tại.

| Tệp được kiểm | Hành vi được chốt |
|---|---|
| `run_publish.py` | Mỗi thông số thành đúng một tham số; đường dẫn mạng giữ dạng `\\`; tham số gõ tay đứng sau để thắng |
| `run_keygen.py` | Mẫu để sẵn chế độ an toàn; từ chối ghi đè khóa; mật khẩu trống hoặc không khớp thì không ghi tệp |
| `launcher.py` | Lỗi ngoài dự kiến vẫn giữ cửa sổ chờ Enter; không có bàn phím thì không chờ |
| `run_audit.py` | Truyền đúng thư mục build; thư mục sai được giải thích |
| `build_exe.py` | `TARGET` chọn đúng phần cần đóng gói; giá trị gõ tay thắng thông số |

Hai ca `..._arguments_are_understood_by_the_real_tool` nối hai đầu: tham số sinh ra được đưa vào công cụ **thật**. Nhờ
vậy đổi tên tham số ở một phía mà quên phía kia sẽ bị phát hiện.

**Khi nào phải sửa.** Các ca `test_shipped_...` kiểm giá trị đi kèm mẫu. Để sẵn `FORCE_RESTART = True`, `CONFIRM = False`,
`KEY_FILE` khác rỗng hoặc `TARGET` khác `"all"` thì ca đỏ, dù công cụ vẫn chạy. Với ba thông số đầu, hãy trả lại giá trị
an toàn sau khi dùng xong thay vì sửa kiểm thử.

---

## Viết một ca kiểm thử mới

### Đặt tên tệp

Tên tệp quyết định `run_checks.py` có chạy nó hay không, và ở mức nào.

| Bạn viết | Đặt tên | Loại |
|---|---|---|
| Kiểm thử dịch vụ, hàm thuần | `tests/test_<ten_dich_vu>.py` | quick |
| Kiểm thử trang giao diện | `tests/test_gui_<ten_trang>.py` | full |
| Kiểm thử với CSDL thử nghiệm thật | `tests/test_<ten>_integration.py` | db |
| Kiểm thử trình cập nhật | `update_app/tests/test_<ten>.py` | pytest |

- Tên phải bắt đầu bằng `test_` và nằm **ngay trong** `tests/`; script không tìm ở thư mục con.
- Chữ `gui` ở **bất kỳ đâu** trong tên cũng khiến tệp thành loại full. Ví dụ `test_guide.py` bị xếp nhầm.
- Chữ `integration` được xét trước. Tệp `test_gui_x_integration.py` là loại db.
- Tệp có dựng cửa sổ mà quên chữ `gui` sẽ chạy ở mức quick và lỗi trên máy không có màn hình.

### Ví dụ: kiểm thử một dịch vụ

Mẫu lấy từ `tests/test_auth_adapter.py`. Phần đầu tệp thêm `src` vào đường tìm module, rồi mới nhập mã của dự án:

```python
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
```

Tiếp theo là một CSDL giả ghi lại lời gọi, và ca kiểm thử nhìn vào cả **kết quả** lẫn **lời gọi**:

```python
    def test_linked_account_logs_in(self):
        session, database = self.login([link_row("google", GOOGLE_ID)])
        self.assertEqual((session.email, session.permission, session.provider, session.token),
                         (EMAIL, "User", "google", "token-moi"))
        create = next(kwargs for name, kwargs in database.calls if name == "create_session")
        self.assertEqual(create["expected_auth_version"], 3)
```

Với hàm mới trong `MyDatabase`, bạn cần thử chính lớp đó: đúng procedure, đúng tham số. Tạo đối tượng mà không chạy
`__init__` (nên không cần driver ODBC), rồi thay `_execute_query`. Khuôn này nằm trong
[`references/testing.md`](../../.claude/skills/python-windows-app-template/references/testing.md) mục 3:

```python
def make_db(rows=None):
    """MyDatabase giả: không kết nối, ghi lại câu lệnh và tham số."""
    db = object.__new__(MyDatabase)
    db.calls = []

    def fake_execute(query, params=None, **_kwargs):
        db.calls.append((query, tuple(params or ())))
        columns = ["ItemCode", "Quantity"]
        data = rows or []
        return MyDatabase._success([{"columns": columns, "data": data,
                                     "records": [dict(zip(columns, r)) for r in data]}])

    db._execute_query = fake_execute
    return db
```

Mỗi hàm dịch vụ nên có ít nhất ba ca:

1. Đường thuận lợi: gọi đúng thứ, trả đúng kết quả.
2. Đầu vào sai bị chặn, và `calls` vẫn rỗng.
3. Lỗi từ tầng dưới thành thông báo dễ hiểu, không lộ mật khẩu.

### Ví dụ: kiểm thử một trang giao diện

Mẫu lấy từ [`docs/vi_du/them_trang/test_gui_report.py`](../vi_du/them_trang/test_gui_report.py). Nhập
`tests.test_gui_smoke` **trước** mọi thứ từ `gui`, vì tệp đó thêm `src` vào đường tìm module:

```python
# Nhập tests.test_gui_smoke trước: tệp đó thêm src vào sys.path và giữ cửa sổ gốc dùng chung
from tests.test_gui_smoke import FakeDatabase, GuiTestCase

# pylint: disable=wrong-import-position,wrong-import-order
from gui.report_window import NO_ROLE_TEXT, ReportPage, count_by_role
```

Một hàm phụ dựng trang, đăng ký dọn dẹp và chặn hộp thoại thật:

```python
    def make_page(self, database):
        page = ReportPage(self.root, database)
        page.pack(fill="both", expand=True)
        self.addCleanup(page.destroy)
        # Không bật hộp thoại thật trong lúc kiểm thử: ghi lại để kiểm tra
        self.dialogs = []
        page.show_error = lambda title, message: self.dialogs.append((title, message))
        return page
```

Ca kiểm thử thao tác, chờ bằng `pump`, rồi so điều người dùng nhìn thấy:

```python
    def test_first_show_loads_the_table_in_the_background(self):
        database = FakeDatabase()
        page = self.make_page(database)
        page.on_show()
        self.assertEqual(str(page.reload_button.cget("state")), "disabled", "đang tải thì khóa nút")
        self.assertTrue(self.pump(lambda: len(self.rows(page)) == 2))
        self.assertEqual(self.rows(page), [("Admin", "1", "1"), ("User", "1", "0")])
        self.assertTrue(self.pump(lambda: str(page.reload_button.cget("state")) == "normal"))
        self.assertEqual(page.status_label.cget("text"), "2 tài khoản")

        page.on_show()      # mở lại trang: không tải lần nữa
        self.settle(0.2)
        self.assertEqual(database.calls.count("get_information_all_user"), 1)
        self.assert_no_tk_errors()
```

Đường lỗi thay một hàm của CSDL giả bằng hàm trả `success=False`:

```python
        database = FakeDatabase()
        database.get_information_all_user = lambda: {
            "success": False, "code": "DB_ERROR", "message": "Không kết nối được cơ sở dữ liệu.",
            "data": [], "columns": [], "records": [], "result_sets": []}
```

Tách phần tính toán thành hàm thường, như `count_by_role()`, để thử nó bằng `unittest.TestCase` mà không cần cửa sổ.
Hướng dẫn thêm trang từ đầu nằm ở
[HUONG_DAN_THEM_TRANG_DIEU_HUONG.md](../HUONG_DAN_THEM_TRANG_DIEU_HUONG.md) mục 10.

### Cô lập khỏi máy đang chạy

Một ca đạt trên máy bạn nhưng trượt trên máy khác thường do đọc nhầm cấu hình thật. Các nguồn cần tách:

| Phần mềm đọc | Cách tách | Ví dụ để chép |
|---|---|---|
| Kho khóa bí mật | Thay `user_store_path`, `machine_store_path`, `_embedded_module`, `env_secret` của `secret_store` | `StoreTestCase` |
| Một dịch vụ lấy khóa qua `get_secret` | Thay hàm `get_secret` trong module dịch vụ đó | `SettingsTests.load()` ở `tests/test_notification_service.py` |
| Cấu hình CSDL nhúng (`src/core/_embedded_db.py`) | Thay `db_embedded_config._embedded_module` bằng hàm trả `None` | `DatabaseSettingsTests` |
| Cấu hình CSDL của máy (`%PROGRAMDATA%`) | Thay `db_machine_config.machine_config_path`, trỏ vào thư mục tạm | `DatabaseSettingsTests` |
| Biến môi trường | Truyền `environ={...}`, hoặc `mock.patch.dict(os.environ, {...})` | `tests/test_core.py` |
| Tệp ghi ra của trang CSDL | Thay `database_window.data_path` | `DatabasePageTests` |

Với `DatabaseSettings`, truyền `config_path` cho `load()` hoặc `load_draft()` thì cấu hình nhúng và cấu hình của máy đã
tự bị bỏ qua. Không truyền thì phải giả lập máy sạch, vì hai nguồn đó được ưu tiên hơn tệp đi kèm chương trình:

```python
with mock.patch.object(db_config.db_embedded_config, "_embedded_module", lambda: None), \
        mock.patch.object(db_config.db_machine_config, "machine_config_path",
                          lambda: Path(folder, "machine", "database.json")):
    settings, problem = DatabaseSettings.load_draft(environ={})
```

Các quy tắc còn lại:

- Luôn trả lại thứ đã thay: `self.addCleanup(patcher.stop)`, hoặc khối `with`. Mọi tệp `tests/` chạy chung một tiến
  trình, nên thứ bạn quên trả lại sẽ làm hỏng tệp chạy sau.
- `tests/app_smoke_harness.py` là ngoại lệ: nó gán thẳng vào `main`, vì mỗi kịch bản có tiến trình riêng.
- Dữ liệu giả dùng địa chỉ `example.com` và mật khẩu bịa. Không chép mật khẩu, khóa hay email thật vào kiểm thử.
- Kiểm cả điều **không** được xảy ra: giá trị bí mật không có trong chữ in ra, CSDL không bị gọi, tệp không bị ghi.

### Kiểm thử với CSDL thật

Chưa có tệp mẫu trong dự án. Khuôn nằm ở mục 5 của
[`references/testing.md`](../../.claude/skills/python-windows-app-template/references/testing.md). Điểm bắt buộc: ca tự bỏ
qua khi chưa đặt `APP_TEST_DB_SERVER` và `APP_TEST_DB_NAME`, và **từ chối chạy nếu tên CSDL không kết thúc bằng `_Test`**.

### Trước khi coi là xong

1. Thử làm hỏng phần mã vừa viết và xem ca có đỏ không. Ca luôn xanh thì không bảo vệ gì.
2. Chạy riêng tệp: `python -m unittest tests.test_<ten> -v`.
3. Chạy `run_checks.py` mức `full` trên Windows để chắc tệp mới không ảnh hưởng tệp khác.
