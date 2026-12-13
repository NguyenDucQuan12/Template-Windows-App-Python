"""
Chạy thử TOÀN BỘ ứng dụng (main.App) với dịch vụ giả lập, trong một tiến trình riêng:
đăng nhập Admin -> mở lần lượt mọi trang -> đăng xuất -> đăng nhập quyền User -> thoát.

Không cần SQL Server; không đụng tới phiên đăng nhập đã lưu, tệp cấu hình hay khay hệ thống thật.
Được gọi bởi tests/test_app_smoke.py (in ra "APP_SMOKE_OK" nếu mọi bước đều đạt).
"""
import logging
import os
import sys
import tempfile
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
import main
from services.auth_adapter import AuthSession
from utils.constants import CHAT_NAV, DATABASE_NAV, HOME_NAV, SCHEDULE_NAV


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

        def step_login_admin():
            check(app._login_window is not None, "Chưa mở cửa sổ đăng nhập")  # pylint: disable=protected-access
            check(app.state() == "withdrawn", "Cửa sổ chính phải ẩn trước khi đăng nhập")
            login("Admin")
            app.after(500, step_after_admin_login)

        def step_after_admin_login():
            check(app.permission == "Admin", "Quyền sau đăng nhập không đúng")
            check(app.active_nav == HOME_NAV, f"Trang đầu tiên phải là Trang chủ, đang là {app.active_nav}")
            check(app.tray.ready, "Biểu tượng khay chưa được tạo sau đăng nhập")
            check(app.scheduler.running, "Bộ lập lịch chưa chạy")
            check(len(app.task_manager.keys()) >= 4, "Chưa đăng ký các tác vụ tự động có sẵn")
            pages = [DATABASE_NAV, SCHEDULE_NAV, CHAT_NAV, HOME_NAV]

            def visit(index=0):
                if index >= len(pages):
                    app.after(300, step_logout)
                    return
                app.show_nav(pages[index])
                check(app.active_nav == pages[index], f"Không mở được trang {pages[index]}")
                app.after(450, lambda: visit(index + 1))

            visit()

        def step_logout():
            frames_before = len(app.frames)
            check(frames_before == 4, f"Phải có 4 trang đã tạo, đang có {frames_before}")
            app.logout()
            check(app.permission is None, "Đăng xuất chưa xóa quyền")
            check(not app.frames, "Đăng xuất chưa hủy các trang")
            check(app._login_window is not None, "Đăng xuất chưa mở lại cửa sổ đăng nhập")  # pylint: disable=protected-access
            app.after(500, step_login_user)

        def step_login_user():
            login("User")
            app.after(500, step_after_user_login)

        def step_after_user_login():
            check(app.permission == "User", "Quyền User không được ghi nhận")
            check(app.active_nav == CHAT_NAV, f"User phải vào trang Trò chuyện, đang là {app.active_nav}")
            check(app.nav_buttons[HOME_NAV].winfo_manager() == "", "Nút Trang chủ phải ẩn với User")
            check(app.nav_buttons[SCHEDULE_NAV].winfo_manager() == "", "Nút Lập lịch phải ẩn với User")
            check(app.nav_buttons[DATABASE_NAV].winfo_manager() == "grid", "Nút Cơ sở dữ liệu phải hiện với User")
            app.show_nav(HOME_NAV)   # Không đủ quyền: phải bị từ chối
            check(app.active_nav == CHAT_NAV, "User không được vào Trang chủ")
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


if __name__ == "__main__":
    MODE = sys.argv[1] if len(sys.argv) > 1 else ""
    if MODE == "setup":
        sys.exit(run_database_setup())
    if MODE == "setup-cancel":
        sys.exit(run_database_setup(cancel_first_run=True))
    sys.exit(run())
