"""
Chạy thử TOÀN BỘ ứng dụng (main.App) với dịch vụ giả lập, trong một tiến trình riêng:
đăng nhập Admin -> mở lần lượt mọi trang -> đăng xuất -> đăng nhập bằng một quyền khác -> thoát.
Các kịch bản khác (tham số dòng lệnh): cấu hình CSDL lần đầu, bản vá khẩn, lỗi khởi động, và
"remote-logout" - phiên bị thu hồi từ máy khác trong lúc phần mềm đang mở.

Danh sách trang lấy từ gui/navigation.py (app.nav_items), không viết cứng ở đây: thêm hay bỏ trang trong
build_nav_items() thì kịch bản tự đi theo. Trang mới gọi CSDL ngay khi mở thì thêm hàm tương ứng vào FakeDatabase
bên dưới (thiếu hàm sẽ thành một dòng lỗi trong log và kịch bản báo hỏng).

Không cần SQL Server; không đụng tới phiên đăng nhập đã lưu, tệp cấu hình hay khay hệ thống thật.
Được gọi bởi tests/test_app_smoke.py (in ra "APP_SMOKE_OK" nếu mọi bước đều đạt).
"""
import contextlib
import logging
import os
import sys
import tempfile
import threading
import time
import tkinter
import traceback
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
import main
from services.auth_adapter import AuthSession
from services.notification_service import NotificationServerSettings
from utils.constants import LIST_PERMISSION, PERMISSION, SCHEDULE_NAV


class NoNotificationServer:
    """
    Thay NotificationServerSettings trong main: lúc kiểm thử KHÔNG được nối máy chủ thông báo thật,
    kể cả khi máy lập trình có khai báo NOTIFICATION_* trong .env.
    """

    @staticmethod
    def load():
        return NotificationServerSettings()     # Mọi trường để trống -> nguồn máy chủ không khởi động


class FakeDatabase:
    """Giả lập MyDatabase ở mức đủ cho các trang hiển thị."""

    @staticmethod
    def _ok(data=None):
        return {"success": True, "code": "OK", "message": "Thành công.", "data": data or [],
                "columns": [], "records": [], "result_sets": []}

    def get_information_all_user(self):
        return self._ok([("U001", "Quản trị", "admin@example.com", True,
                          datetime(2026, 1, 5, 8, 30), "Admin", 3)])

    def cleanup_expired_sessions(self):
        return self._ok([])

    def check_connection(self):
        return True

    def revoke_session(self, _token):
        return self._ok()


class FakeSessionStore:
    """Thay SessionStore thật để không đọc/xóa phiên đăng nhập đã lưu trên máy."""

    def load(self):
        return None

    def save(self, _record):
        return None

    def clear(self):
        return None


class FakeTray:
    """Thay biểu tượng khay hệ thống để lúc kiểm thử không có icon nhấp nháy ở khay."""

    def __init__(self, **_kwargs):
        self.ready = False

    def start(self):
        self.ready = True

    def stop(self, timeout: float = 2.0):  # pylint: disable=unused-argument
        self.ready = False

    def notify(self, message, title=None):  # pylint: disable=unused-argument
        if not self.ready:
            return False        # giống bản thật: chưa có biểu tượng khay (chưa đăng nhập) thì không báo được
        self.notifications = getattr(self, "notifications", 0) + 1
        return True


class ErrorCollector(logging.Handler):
    """Gom mọi bản ghi log mức ERROR trở lên (kể cả lỗi trong callback giao diện)."""

    def __init__(self):
        super().__init__(level=logging.ERROR)
        self.records = []

    def emit(self, record):
        self.records.append(self.format(record))


def run() -> int:
    """Chạy kịch bản; trả 0 nếu đạt."""
    collector = ErrorCollector()
    collector.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    logging.getLogger().addHandler(collector)
    logging.getLogger().setLevel(logging.INFO)
    failures = []

    with tempfile.TemporaryDirectory() as folder:
        # Chuyển mọi tệp trạng thái sang thư mục tạm
        main.SessionStore = FakeSessionStore
        main.TrayIcon = FakeTray
        main.NotificationServerSettings = NoNotificationServer
        main.user_data_dir = lambda: Path(folder)
        main.data_path = lambda relative, for_write=False: Path(folder) / Path(str(relative)).name
        # Không bật hộp thoại thật
        main.messagebox.askyesno = lambda *args, **kwargs: True
        main.messagebox.askokcancel = lambda *args, **kwargs: True
        for name in ("showinfo", "showwarning", "showerror"):
            setattr(main.messagebox, name, lambda *args, **kwargs: None)

        app = main.App(FakeDatabase())
        started = time.monotonic()

        def check(condition, message):
            if not condition:
                failures.append(message)

        def login(permission):
            app._on_login_result(  # pylint: disable=protected-access
                app._login_generation,  # pylint: disable=protected-access
                AuthSession("admin@example.com", permission))

        def pages_for(permission):
            """Tên các trang mà quyền này mở được, theo đúng thứ tự khai báo trong gui/navigation.py."""
            return [name for name, item in app.nav_items.items() if permission in item.required_permissions]

        def other_role():
            """Một quyền khác Admin có ít nhất một trang; None nếu mọi trang chỉ dành cho Admin."""
            return next((role for role in LIST_PERMISSION
                         if role != PERMISSION["ADMIN"] and pages_for(role)), None)

        def manages_schedule(permission):
            """Quyền này có được báo khi tác vụ tự động lỗi không (cùng quy tắc với main.App)."""
            item = app.nav_items.get(SCHEDULE_NAV)
            return permission in (item.required_permissions if item is not None else (PERMISSION["ADMIN"],))

        def scheduler_failure():
            # Bộ lập lịch báo một tác vụ tự động lỗi (trong thực tế được gọi từ luồng nền)
            app._on_scheduler_event(SimpleNamespace(  # pylint: disable=protected-access
                kind="error", name="Sao lưu CSDL", error="Không ghi được vào \\\\may-chu\\backup"))

        def step_login_admin():
            check(app._login_window is not None, "Chưa mở cửa sổ đăng nhập")  # pylint: disable=protected-access
            check(app.state() == "withdrawn", "Cửa sổ chính phải ẩn trước khi đăng nhập")
            scheduler_failure()
            check(not app.notifications.items(),
                  "Chưa ai đăng nhập thì lỗi tác vụ tự động không được nằm chờ trong chuông")
            login("Admin")
            app.after(500, step_after_admin_login)

        def step_after_admin_login():
            check(app.permission == "Admin", "Quyền sau đăng nhập không đúng")
            admin_pages = pages_for("Admin")
            check(admin_pages, "gui/navigation.py chưa khai báo trang nào cho quyền Admin")
            first = admin_pages[0] if admin_pages else None
            check(app.active_nav == first, f"Trang đầu tiên phải là {first}, đang là {app.active_nav}")
            check(app.tray.ready, "Biểu tượng khay chưa được tạo sau đăng nhập")
            check(app.scheduler.running, "Bộ lập lịch chưa chạy")
            check(len(app.task_manager.keys()) >= 4, "Chưa đăng ký các tác vụ tự động có sẵn")
            # Thanh trên cùng: tên trang, tài khoản đang đăng nhập, chuông thông báo
            check(app.top_bar.title_label.cget("text") == first, "Thanh trên cùng chưa hiện tên trang")
            check("admin@example.com" in app.top_bar.user_label.cget("text"),
                  "Thanh trên cùng chưa hiện tài khoản đang đăng nhập")
            check(app.context.notifications is app.notifications, "AppContext chưa có kho thông báo")
            check(app._notification_source is None,  # pylint: disable=protected-access
                  "Không được nối máy chủ thông báo khi chưa cấu hình")
            # Admin quản lý tác vụ tự động nên được báo khi tác vụ lỗi
            scheduler_failure()
            kinds = [item.kind for item in app.notifications.items()]
            check(kinds == ["scheduler"], f"Admin phải nhận thông báo tác vụ tự động lỗi, đang có {kinds}")
            app.notifications.clear()
            # Một trang bất kỳ (ở đây giả lập luồng nền) báo cho người dùng qua kho thông báo
            threading.Thread(target=lambda: app.notifications.add(
                "Xuất báo cáo xong", "Tệp nằm ở D:\\BaoCao", severity="success"), daemon=True).start()
            app.after(300, step_bell)

        def step_bell():
            bell = app.top_bar.bell
            check(bell.badge.cget("text") == "1", f"Huy hiệu chuông phải là 1, đang là {bell.badge.cget('text')!r}")
            check(bell.badge.winfo_manager() == "place", "Huy hiệu chuông chưa hiện khi có thông báo chưa đọc")
            bell.toggle_panel()
            check(bell.panel_open, "Bấm chuông chưa mở bảng thông báo")
            check("Xuất báo cáo xong" in bell.panel.text.get("1.0", "end"), "Bảng thông báo thiếu thông báo vừa thêm")
            app.notifications.mark_all_read()
            app.after(250, step_visit_pages)

        def step_visit_pages():
            bell = app.top_bar.bell
            check(bell.badge.winfo_manager() == "", "Đọc hết rồi thì huy hiệu chuông phải ẩn")
            # Mọi trang Admin mở được, kể cả trang app thêm sau này; trang đầu tiên (đang mở) để sau cùng
            admin_pages = pages_for("Admin")
            pages = admin_pages[1:] + admin_pages[:1]

            def visit(index=0):
                if index >= len(pages):
                    app.after(300, step_logout)
                    return
                app.show_nav(pages[index])
                check(app.active_nav == pages[index], f"Không mở được trang {pages[index]}")
                check(app.top_bar.title_label.cget("text") == pages[index], "Tên trang trên thanh trên cùng chưa đổi")
                check(not bell.panel_open, "Đổi trang phải đóng bảng thông báo")
                app.after(450, lambda: visit(index + 1))

            visit()

        def step_logout():
            frames_before = len(app.frames)
            expected = len(pages_for("Admin"))
            check(frames_before == expected, f"Phải có {expected} trang đã tạo, đang có {frames_before}")
            app.logout()
            check(app.permission is None, "Đăng xuất chưa xóa quyền")
            check(not app.frames, "Đăng xuất chưa hủy các trang")
            check(app._login_window is not None, "Đăng xuất chưa mở lại cửa sổ đăng nhập")  # pylint: disable=protected-access
            check(not app.notifications.items(), "Đăng xuất chưa xóa thông báo của phiên trước")
            check(app.top_bar.user_label.cget("text") == "", "Đăng xuất chưa xóa tài khoản trên thanh trên cùng")
            if other_role() is None:
                # Mọi trang chỉ dành cho Admin: quyền khác đăng nhập sẽ bị từ chối và phần mềm thoát, không thử tiếp
                app.after(300, lambda: app.on_closing(force_close=True))
                return
            app.after(500, step_login_user)

        def step_login_user():
            login(other_role())
            app.after(500, step_after_user_login)

        def step_after_user_login():
            role = other_role()
            allowed = pages_for(role)
            check(app.permission == role, f"Quyền {role} không được ghi nhận")
            check(app.active_nav == allowed[0], f"{role} phải vào trang {allowed[0]}, đang là {app.active_nav}")
            for name in app.nav_items:
                shown = app.nav_buttons[name].winfo_manager() == "grid"
                check(shown == (name in allowed),
                      f"Nút {name} phải {'hiện' if name in allowed else 'ẩn'} với quyền {role}")
            denied = [name for name in app.nav_items if name not in allowed]
            if denied:
                app.show_nav(denied[0])   # Không đủ quyền: phải bị từ chối
                check(app.active_nav == allowed[0], f"{role} không được vào trang {denied[0]}")
            scheduler_failure()
            check(bool(app.notifications.items()) == manages_schedule(role),
                  "Chỉ quyền quản lý được trang Lập lịch mới nhận thông báo lỗi tác vụ hệ thống")
            # Ẩn xuống khay rồi khôi phục (giống lần mở chương trình thứ hai)
            app.hide_window()
            check(app.state() == "withdrawn", "Ẩn cửa sổ xuống khay không thành công")
            app.restore_window()
            check(app.state() == "normal", "Khôi phục cửa sổ từ khay không thành công")
            app.after(300, lambda: app.on_closing(force_close=True))

        app.after(600, step_login_admin)
        app.after(30000, lambda: (failures.append("Quá thời gian chờ"), app.on_closing(force_close=True)))
        try:
            app.mainloop()
        except Exception:  # pylint: disable=broad-except
            failures.append("mainloop lỗi: " + traceback.format_exc())
        finally:
            app.destroy()
        elapsed = time.monotonic() - started

    leftover = [thread.name for thread in threading.enumerate()
                if thread is not threading.main_thread() and not thread.daemon]
    if leftover:
        failures.append(f"Còn luồng không phải daemon sau khi thoát: {leftover}")
    if collector.records:
        failures.append("Có lỗi được ghi log:\n  " + "\n  ".join(collector.records[:10]))

    if failures:
        print("APP_SMOKE_FAILED")
        for item in failures:
            print(" -", item)
        return 1
    print(f"APP_SMOKE_OK ({elapsed:.1f}s)")
    return 0


def run_database_setup(cancel_first_run: bool = False) -> int:
    """
    Kịch bản "máy chưa được cấu hình kết nối CSDL":
    mở ứng dụng -> hộp thoại cấu hình tự hiện (chưa có màn hình đăng nhập) -> nhập và lưu ->
    màn hình đăng nhập mở với dịch vụ CSDL mới -> bấm liên kết cấu hình trên màn hình đăng nhập ->
    hủy -> quay lại màn hình đăng nhập -> thoát.
    cancel_first_run=True: hủy ngay ở lần cấu hình đầu tiên thì chương trình phải thoát.
    (Hai kịch bản chạy ở hai tiến trình riêng: một tiến trình chỉ có một cửa sổ gốc Tk.)
    """
    from gui.db_setup_dialog import DatabaseSetupDialog          # pylint: disable=import-outside-toplevel
    from services.db_config import DatabaseNotConfiguredError, DatabaseSettings  # pylint: disable=import-outside-toplevel

    collector = ErrorCollector()
    collector.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    logging.getLogger().addHandler(collector)
    logging.getLogger().setLevel(logging.INFO)
    failures = []
    tested = []
    created = []

    def check(condition, message):
        if not condition:
            failures.append(message)

    with tempfile.TemporaryDirectory() as folder:
        config_path = Path(folder) / "database.json"

        class HarnessDialog(DatabaseSetupDialog):
            """Hộp thoại thật, chỉ thay phần thử kết nối và nơi lưu tệp."""

            def __init__(self, master, **kwargs):
                def tester(settings):
                    tested.append(settings)
                    return {"server": settings.server, "database": settings.database,
                            "login": settings.username, "version": "16.0"}
                super().__init__(master, tester=tester, config_path=config_path, **kwargs)

        class FakeDatabaseFactory:
            """Thay MyDatabase: không tạo kết nối ODBC thật."""

            @staticmethod
            def from_settings(settings):
                database = FakeDatabase()
                database.settings = settings
                created.append(database)
                return database

        main.SessionStore = FakeSessionStore
        main.TrayIcon = FakeTray
        main.NotificationServerSettings = NoNotificationServer
        main.DatabaseSetupDialog = HarnessDialog
        main.MyDatabase = FakeDatabaseFactory
        main.user_data_dir = lambda: Path(folder)
        main.data_path = lambda relative, for_write=False: Path(folder) / Path(str(relative)).name
        main.messagebox.askyesno = lambda *args, **kwargs: True
        main.messagebox.askokcancel = lambda *args, **kwargs: True
        for name in ("showinfo", "showwarning", "showerror"):
            setattr(main.messagebox, name, lambda *args, **kwargs: None)

        # Máy lập trình có thể đã tạo cấu hình nhúng (db_embedded_config --create [--lock]) hoặc cấu hình
        # chung của máy (--provision-db). Khi bị KHÓA, App bỏ qua hộp thoại cấu hình -> kịch bản này sai.
        # Giả lập máy sạch: không có cả hai.
        from services import db_embedded_config, db_machine_config  # pylint: disable=import-outside-toplevel
        db_embedded_config._embedded_module = lambda: None  # pylint: disable=protected-access
        db_machine_config.machine_config_path = lambda: Path(folder) / "machine" / "database.json"

        problem = DatabaseNotConfiguredError("Máy này chưa được cấu hình kết nối cơ sở dữ liệu.")

        # ---- Kịch bản 1: cấu hình rồi đăng nhập ----
        app = main.App(None, database_settings=DatabaseSettings(), database_problem=problem)

        def step_dialog_is_shown():
            dialog = app._database_dialog  # pylint: disable=protected-access
            check(dialog is not None, "Chưa mở hộp thoại cấu hình CSDL khi máy chưa có cấu hình")
            check(app._login_window is None, "Không được mở màn hình đăng nhập khi chưa có kết nối CSDL")  # pylint: disable=protected-access
            check(app.database_service is None, "Dịch vụ CSDL phải là None trước khi cấu hình")
            if dialog is None:
                app.on_closing(force_close=True)
                return
            check(dialog.ent_password.get() == "", "Ô mật khẩu phải trống")
            dialog.ent_server.delete(0, "end")
            dialog.ent_server.insert(0, "MAYCHU\\SQLEXPRESS")
            dialog.ent_user.insert(0, "app_user")
            dialog.ent_password.insert(0, "mat-khau-moi")
            dialog._save()  # pylint: disable=protected-access
            app.after(900, step_after_save)

        def step_after_save():
            check(app._database_dialog is None, "Hộp thoại cấu hình chưa đóng sau khi lưu")  # pylint: disable=protected-access
            check(len(tested) == 1 and tested[0].password == "mat-khau-moi", "Chưa thử kết nối trước khi lưu")
            check(len(created) == 1, "Chưa tạo dịch vụ CSDL từ thông số vừa lưu")
            check(app.database_service is created[-1], "App chưa dùng dịch vụ CSDL mới")
            check(app.context.database is created[-1], "AppContext chưa được cập nhật dịch vụ CSDL mới")
            check(app.auth_adapter.database_factory is created[-1], "Bộ xác thực chưa dùng dịch vụ CSDL mới")
            check(app._login_window is not None, "Chưa mở màn hình đăng nhập sau khi cấu hình")  # pylint: disable=protected-access
            stored = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
            check("MAYCHU" in stored, "Chưa ghi tệp cấu hình của máy")
            check("mat-khau-moi" not in stored and "dpapi:" in stored, "Mật khẩu trong tệp chưa được mã hóa")
            login = app._login_window  # pylint: disable=protected-access
            if login is None:
                app.on_closing(force_close=True)
                return
            check(hasattr(login, "database_setup_label"), "Màn hình đăng nhập thiếu liên kết cấu hình CSDL")
            login._open_database_setup()  # pylint: disable=protected-access
            app.after(700, step_reconfigure_then_cancel)

        def step_reconfigure_then_cancel():
            dialog = app._database_dialog  # pylint: disable=protected-access
            check(dialog is not None, "Liên kết trên màn hình đăng nhập chưa mở hộp thoại cấu hình")
            check(app._login_window is None, "Màn hình đăng nhập phải đóng khi đang cấu hình")  # pylint: disable=protected-access
            if dialog is None:
                app.on_closing(force_close=True)
                return
            check(dialog.ent_server.get() == "MAYCHU\\SQLEXPRESS", "Hộp thoại chưa điền sẵn máy chủ đã lưu")
            check(dialog.ent_password.get() == "", "Mật khẩu đã lưu KHÔNG được điền lại vào ô nhập")
            dialog._cancel()  # pylint: disable=protected-access
            app.after(600, step_back_to_login)

        def step_back_to_login():
            check(app._database_dialog is None, "Hộp thoại chưa đóng sau khi hủy")  # pylint: disable=protected-access
            check(app._login_window is not None, "Hủy cấu hình phải quay lại màn hình đăng nhập")  # pylint: disable=protected-access
            check(app.database_service is created[-1], "Hủy cấu hình không được làm mất dịch vụ CSDL")
            app.on_closing(force_close=True)

        def step_cancel_first_run():
            # Hủy ở lần cấu hình đầu tiên: không có CSDL thì không dùng tiếp được -> chương trình thoát
            dialog = app._database_dialog  # pylint: disable=protected-access
            check(dialog is not None, "Chưa mở hộp thoại cấu hình CSDL khi máy chưa có cấu hình")
            if dialog is not None:
                dialog._cancel()  # pylint: disable=protected-access
            else:
                app.on_closing(force_close=True)

        timed_out = []
        app.after(700, step_cancel_first_run if cancel_first_run else step_dialog_is_shown)
        app.after(30000, lambda: (timed_out.append(True), app.on_closing(force_close=True)))
        started = time.monotonic()
        try:
            app.mainloop()
        except Exception:  # pylint: disable=broad-except
            failures.append("mainloop lỗi: " + traceback.format_exc())
        finally:
            if timed_out:
                failures.append("Hủy cấu hình lần đầu mà chương trình không thoát" if cancel_first_run
                                else "Quá thời gian chờ")
            if cancel_first_run:
                check(app._closing, "Ứng dụng chưa đóng sau khi hủy cấu hình lần đầu")  # pylint: disable=protected-access
                check(not created, "Không được tạo dịch vụ CSDL khi người dùng đã hủy")
            app.destroy()
        elapsed = time.monotonic() - started

    leftover = [thread.name for thread in threading.enumerate()
                if thread is not threading.main_thread() and not thread.daemon]
    if leftover:
        failures.append(f"Còn luồng không phải daemon sau khi thoát: {leftover}")
    if collector.records:
        failures.append("Có lỗi được ghi log:\n  " + "\n  ".join(collector.records[:10]))

    if failures:
        print("APP_SMOKE_FAILED")
        for item in failures:
            print(" -", item)
        return 1
    print(f"APP_SMOKE_OK ({elapsed:.1f}s)")
    return 0


def _report(failures, started) -> int:
    if failures:
        print("APP_SMOKE_FAILED")
        for item in failures:
            print(" -", item)
        return 1
    print(f"APP_SMOKE_OK ({time.monotonic() - started:.1f}s)")
    return 0


def run_restart_notice() -> int:
    """
    Bản vá khẩn tải xong lúc đang ở MÀN HÌNH ĐĂNG NHẬP (chưa có biểu tượng khay, cửa sổ chính đang ẩn):
    người dùng vẫn phải được báo trước khi phần mềm tự khởi động lại. Sau khi đăng nhập thì báo ở khay.
    Không giao được cho Updater thì lượt kiểm tra sau phải được hẹn lại.
    """
    collector = ErrorCollector()
    collector.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    logging.getLogger().addHandler(collector)
    logging.getLogger().setLevel(logging.INFO)
    failures, notices = [], []
    started = time.monotonic()

    def check(condition, message):
        if not condition:
            failures.append(message)

    with tempfile.TemporaryDirectory() as folder:
        main.SessionStore = FakeSessionStore
        main.TrayIcon = FakeTray
        main.NotificationServerSettings = NoNotificationServer
        main.UPDATE_FORCE_RESTART_DELAY_MS = 3_600_000      # không để lịch khởi động lại thật chạy trong lúc thử
        main.user_data_dir = lambda: Path(folder)
        main.data_path = lambda relative, for_write=False: Path(folder) / Path(str(relative)).name
        main.messagebox.askyesno = lambda *args, **kwargs: True
        main.messagebox.askokcancel = lambda *args, **kwargs: True
        for name in ("showwarning", "showerror"):
            setattr(main.messagebox, name, lambda *args, **kwargs: None)
        main.messagebox.showinfo = lambda title, message, **options: notices.append((title, message, options))

        app = main.App(FakeDatabase())
        staged = SimpleNamespace(version="9.9.9", force_restart=True)
        handed_over = []
        app.update_service = SimpleNamespace(
            enabled=False, staged_update=lambda: None,
            spawn_apply=lambda **options: handed_over.append(options) and False)

        def step_at_login_screen():
            check(app.state() == "withdrawn" and not app.tray.ready, "Kịch bản cần đang ở màn hình đăng nhập")
            app._on_update_staged(staged)  # pylint: disable=protected-access
            app.after(300, step_notice_shown)

        def step_notice_shown():
            check(len(notices) == 1, f"Phải báo đúng một lần bằng hộp thoại, đang có {len(notices)}")
            if notices:
                _title, message, options = notices[0]
                check("9.9.9" in message and "khởi động lại" in message, "Lời báo thiếu phiên bản / việc sẽ làm")
                check(options.get("parent") is app._login_window,  # pylint: disable=protected-access
                      "Hộp thoại phải gắn với màn hình đăng nhập (cửa sổ chính đang ẩn)")
            app._on_update_staged(staged)  # pylint: disable=protected-access  # lượt kiểm tra kế tiếp
            check(len(notices) == 1, "Đã hẹn rồi thì không báo lại")
            # Tới giờ hẹn nhưng không giao được cho Updater: phải cho phép hẹn lại
            app.restart_for_update()
            check(len(handed_over) == 1 and handed_over[0].get("relaunch") is True, "Chưa gọi Updater để cài")
            check(not app.closing, "Không giao được cho Updater thì phần mềm phải chạy tiếp")
            check(not app._force_restart_pending,  # pylint: disable=protected-access
                  "Không giao được cho Updater thì phải bỏ cờ để lượt sau hẹn lại")
            app._on_login_result(app._login_generation,  # pylint: disable=protected-access
                                 AuthSession("admin@example.com", "Admin"))
            app.after(500, step_after_login)

        def step_after_login():
            check(app.tray.ready, "Biểu tượng khay chưa có sau đăng nhập")
            app._on_update_staged(staged)  # pylint: disable=protected-access
            check(getattr(app.tray, "notifications", 0) == 1, "Đã có khay thì báo bằng bong bóng ở khay")
            check(len(notices) == 1, "Đã báo ở khay thì không bật thêm hộp thoại")
            app.on_closing(force_close=True)

        app.after(600, step_at_login_screen)
        app.after(30000, lambda: (failures.append("Quá thời gian chờ"), app.on_closing(force_close=True)))
        try:
            app.mainloop()
        except Exception:  # pylint: disable=broad-except
            failures.append("mainloop lỗi: " + traceback.format_exc())
        finally:
            app.destroy()

    if collector.records:
        failures.append("Có lỗi được ghi log:\n  " + "\n  ".join(collector.records[:10]))
    return _report(failures, started)


def run_remote_logout() -> int:
    """
    Phiên đăng nhập bị thu hồi từ máy khác TRONG LÚC phần mềm đang mở (xem services/session_watcher.py):
    phần mềm phải tự quay về màn hình đăng nhập và nói rõ lý do; mất kết nối CSDL thì KHÔNG được đăng xuất;
    đang có hộp thoại mở thì chờ hộp thoại đóng; người dùng tự đăng xuất thì không bị báo "phiên đã kết thúc".
    """
    collector = ErrorCollector()
    collector.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    logging.getLogger().addHandler(collector)
    logging.getLogger().setLevel(logging.INFO)
    failures, warnings = [], []
    started = time.monotonic()

    def check(condition, message):
        if not condition:
            failures.append(message)

    class WatchedDatabase(FakeDatabase):
        """Có thêm hai hàm mà bộ theo dõi phiên gọi. state=None giả lập mất kết nối CSDL."""

        def __init__(self):
            self.state = "ACTIVE"
            self.checks = []
            self.beats = []

        def check_session(self, token):
            self.checks.append(token)
            if self.state is None:
                return {"success": False, "code": "CONNECTION_FAILED", "message": "Không kết nối được database.",
                        "data": [], "columns": [], "records": [], "result_sets": []}
            result = self._ok()
            result["state"] = self.state
            return result

        def touch_session(self, token):
            self.beats.append(token)
            return self._ok()

    class FastWatcher(main.SessionWatcher):
        """Bộ theo dõi thật, chỉ rút ngắn chu kỳ (mặc định 5 giây) để kịch bản chạy nhanh."""

        def __init__(self, *args, **kwargs):
            kwargs.update(check_seconds=0.1, heartbeat_seconds=0.2, retry_seconds=0.1)
            super().__init__(*args, **kwargs)

    with tempfile.TemporaryDirectory() as folder:
        main.SessionStore = FakeSessionStore
        main.TrayIcon = FakeTray
        main.NotificationServerSettings = NoNotificationServer
        main.SessionWatcher = FastWatcher
        main.SESSION_DIALOG_RETRY_MS = 100
        main.user_data_dir = lambda: Path(folder)
        main.data_path = lambda relative, for_write=False: Path(folder) / Path(str(relative)).name
        main.messagebox.askyesno = lambda *args, **kwargs: True
        main.messagebox.askokcancel = lambda *args, **kwargs: True
        for name in ("showinfo", "showerror"):
            setattr(main.messagebox, name, lambda *args, **kwargs: None)
        main.messagebox.showwarning = lambda title, message, **options: warnings.append((title, message, options))

        database = WatchedDatabase()
        app = main.App(database)

        def login(token):
            app._on_login_result(  # pylint: disable=protected-access
                app._login_generation,  # pylint: disable=protected-access
                AuthSession("admin@example.com", "Admin", token=token))

        def logged_out():
            return (app.permission is None and app.state() == "withdrawn" and not app.frames
                    and app._login_window is not None  # pylint: disable=protected-access
                    and app._session_watcher is None)  # pylint: disable=protected-access

        def step_login():
            check(not database.checks, "Chưa đăng nhập thì không được hỏi CSDL về phiên nào")
            login("token-1")
            app.after(700, step_watching)

        def step_watching():
            check(app._session_watcher is not None, "Đăng nhập xong phải bắt đầu theo dõi phiên")  # pylint: disable=protected-access
            check(len(database.checks) >= 2 and set(database.checks) == {"token-1"},
                  f"Phải hỏi CSDL định kỳ bằng token của phiên, đang có {database.checks[:5]}")
            check(database.beats and len(database.beats) < len(database.checks),
                  "Phải ghi nhịp hoạt động, thưa hơn kiểm tra phiên")
            database.state = None           # mất kết nối CSDL
            app.after(600, step_database_down)

        def step_database_down():
            check(app.permission == "Admin", "Mất kết nối CSDL KHÔNG được làm người dùng bị đăng xuất")
            check(not warnings, "Mất kết nối CSDL không được báo phiên đã kết thúc")
            app._has_open_dialog = lambda: True         # pylint: disable=protected-access  # một hộp thoại đang mở
            database.state = "REVOKED"                  # quản trị viên bấm "Đăng xuất thiết bị" ở máy khác
            app.after(900, step_dialog_open)

        def step_dialog_open():
            check(app.permission == "Admin" and app.frames,
                  "Đang có hộp thoại mở thì phải chờ, không hủy các trang ngay dưới hộp thoại")
            check(not warnings, "Chưa đăng xuất thì chưa báo")
            del app._has_open_dialog                    # pylint: disable=protected-access  # hộp thoại đóng
            app.after(500, step_forced_out)

        def step_forced_out():
            check(logged_out(), "Phiên bị thu hồi mà phần mềm chưa quay về màn hình đăng nhập")
            check(len(warnings) == 1, f"Phải báo lý do đúng một lần, đang có {len(warnings)}")
            if warnings:
                title, message, options = warnings[0]
                check(title == "Phiên đăng nhập đã kết thúc" and "từ xa" in message, f"Lời báo chưa đúng: {message}")
                check(options.get("parent") is app._login_window,  # pylint: disable=protected-access
                      "Hộp thoại phải gắn với màn hình đăng nhập (cửa sổ chính đang ẩn)")
            check(app.top_bar.user_label.cget("text") == "", "Chưa xóa tài khoản trên thanh trên cùng")
            checks = len(database.checks)
            database.state = "ACTIVE"
            app.after(400, lambda: step_login_again(checks))

        def step_login_again(checks):
            check(len(database.checks) == checks, "Đã đăng xuất thì phải thôi hỏi CSDL về phiên cũ")
            login("token-2")
            app.after(500, step_user_logs_out)

        def step_user_logs_out():
            check(app.permission == "Admin" and "token-2" in database.checks,
                  "Đăng nhập lại phải theo dõi phiên MỚI")
            database.state = "REVOKED"
            app.logout()                    # người dùng tự bấm Đăng xuất đúng lúc phiên vừa bị thu hồi
            check(logged_out(), "Tự đăng xuất chưa đưa về màn hình đăng nhập")
            app.after(500, step_after_user_logout)

        def step_after_user_logout():
            check(len(warnings) == 1, "Người dùng tự đăng xuất thì không báo 'phiên đã kết thúc'")
            database.state = "ACTIVE"
            login("token-3")
            app.after(400, step_locked)

        def step_locked():
            def broken_clear():
                raise main.StoreError("Không xóa được tệp phiên đã lưu")

            app.session_store.clear = broken_clear
            database.state = "LOCKED"       # tài khoản bị khóa; máy lại không xóa được phiên đã lưu
            app.after(500, step_after_locked)

        def step_after_locked():
            check(logged_out(), "Không xóa được phiên đã lưu cũng không được giữ người dùng ở lại phần mềm")
            check(len(warnings) == 2 and "bị khóa" in warnings[-1][1],
                  f"Phải báo tài khoản bị khóa, đang có {[item[1] for item in warnings]}")
            app.on_closing(force_close=True)

        app.after(600, step_login)
        app.after(30000, lambda: (failures.append("Quá thời gian chờ"), app.on_closing(force_close=True)))
        try:
            app.mainloop()
        except Exception:  # pylint: disable=broad-except
            failures.append("mainloop lỗi: " + traceback.format_exc())
        finally:
            app.destroy()

    leftover = [thread.name for thread in threading.enumerate()
                if thread is not threading.main_thread() and not thread.daemon]
    check(not leftover, f"Còn luồng không phải daemon sau khi thoát: {leftover}")
    if collector.records:
        failures.append("Có lỗi được ghi log:\n  " + "\n  ".join(collector.records[:10]))
    return _report(failures, started)


def run_startup_failure(mode: str) -> int:
    """
    Hai tình huống khởi động không thành, chạy qua đúng hàm main.run_app():
      locked-config : cấu hình CSDL do quản trị viên KHÓA nhưng không dùng được -> báo người dùng rồi thoát
                      gọn với mã 1 (trước đây cửa sổ đã hủy mà vẫn chạy vòng lặp sự kiện -> TclError).
      broken-start  : dựng cửa sổ chính lỗi giữa chừng -> hộp thoại báo lỗi (trước đây tắt im lặng).
    """
    from services.db_config import DatabaseNotConfiguredError, DatabaseSettings  # pylint: disable=import-outside-toplevel

    collector = ErrorCollector()
    collector.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    logging.getLogger().addHandler(collector)
    logging.getLogger().setLevel(logging.INFO)
    failures, shown, fatal, signals = [], [], [], []
    started = time.monotonic()

    def check(condition, message):
        if not condition:
            failures.append(message)

    class FakeActivationSignal:
        def __init__(self, name):
            signals.append(name)

        def listen(self, _callback):
            pass

        def close(self):
            pass

        @staticmethod
        def notify(_name):
            return False

    class BrokenApp(main.App):
        """Cửa sổ chính lỗi giữa chừng lúc dựng giao diện (ví dụ thiếu một tệp ảnh)."""

        def create_navigation(self):
            raise RuntimeError("thiếu tệp ảnh home_light.png")

    with tempfile.TemporaryDirectory() as folder:
        problem = DatabaseNotConfiguredError("Tệp cấu hình của quản trị viên không đọc được.")
        main.SessionStore = FakeSessionStore
        main.TrayIcon = FakeTray
        main.NotificationServerSettings = NoNotificationServer
        main.user_data_dir = lambda: Path(folder)
        main.data_path = lambda relative, for_write=False: Path(folder) / Path(str(relative)).name
        main.messagebox.askyesno = lambda *args, **kwargs: True
        main.messagebox.askokcancel = lambda *args, **kwargs: True
        for name in ("showinfo", "showwarning"):
            setattr(main.messagebox, name, lambda *args, **kwargs: None)
        main.messagebox.showerror = lambda title, message, **options: shown.append((title, message))
        # Bỏ các bước của run_app() không thuộc phạm vi thử: khóa một phiên, tệp log, Updater
        main.single_instance = lambda _name: contextlib.nullcontext()
        main.setup_logging = lambda *args, **kwargs: None
        main._install_exception_hooks = lambda: None  # pylint: disable=protected-access
        main.apply_on_startup = lambda *args, **kwargs: False
        main.ActivationSignal = FakeActivationSignal
        main._show_fatal_error = fatal.append  # pylint: disable=protected-access
        main.DatabaseSettings = SimpleNamespace(load_draft=lambda: (DatabaseSettings(), problem))
        main.configuration_locked = lambda: True
        if mode == "broken-start":
            main.App = BrokenApp

        code = None
        try:
            code = main.run_app()
        except BaseException:  # pylint: disable=broad-except
            failures.append("run_app() ném ngoại lệ thay vì thoát gọn:\n" + traceback.format_exc())

    check(code == 1, f"Mã thoát phải là 1, đang là {code!r}")
    check(not signals, "Không được mở kênh 'hiện cửa sổ' khi phần mềm không khởi động được")
    check(getattr(tkinter, "_default_root", None) is None, "Cửa sổ chính dở dang chưa được hủy")
    if mode == "locked-config":
        check(len(shown) == 1 and "quản trị viên" in shown[0][1] and "không đọc được" in shown[0][1],
              f"Phải báo đúng một lần rằng cấu hình do quản trị viên đặt chưa dùng được, đang có {shown}")
        check(not fatal, "Trường hợp này người dùng đã được báo, không bật thêm hộp thoại lỗi khởi động")
        check(not collector.records, "Có lỗi được ghi log:\n  " + "\n  ".join(collector.records[:10]))
    else:
        check(len(fatal) == 1 and "RuntimeError" in fatal[0] and "thiếu tệp ảnh" in fatal[0],
              f"Phải có hộp thoại báo lỗi khởi động nêu lý do, đang có {fatal}")
        check(len(collector.records) == 1 and "Không khởi tạo được cửa sổ chính" in collector.records[0],
              f"Lỗi phải được ghi log đúng một lần, đang có {collector.records}")
    leftover = [thread.name for thread in threading.enumerate()
                if thread is not threading.main_thread() and not thread.daemon]
    check(not leftover, f"Còn luồng không phải daemon sau khi thoát: {leftover}")
    return _report(failures, started)


if __name__ == "__main__":
    MODE = sys.argv[1] if len(sys.argv) > 1 else ""
    if MODE == "setup":
        sys.exit(run_database_setup())
    if MODE == "setup-cancel":
        sys.exit(run_database_setup(cancel_first_run=True))
    if MODE == "restart-notice":
        sys.exit(run_restart_notice())
    if MODE == "remote-logout":
        sys.exit(run_remote_logout())
    if MODE in ("locked-config", "broken-start"):
        sys.exit(run_startup_failure(MODE))
    sys.exit(run())
