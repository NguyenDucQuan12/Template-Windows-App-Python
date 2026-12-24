"""
Kiểm thử "khói" cho giao diện: dựng từng trang với dịch vụ GIẢ LẬP (không cần SQL Server, không
đụng tới phiên đăng nhập đã lưu), bấm các nút chính và kiểm tra không có lỗi nào bị ném ra.

Chạy:  python -m unittest tests.test_gui_smoke -v
(Cần màn hình: các cửa sổ sẽ hiện lên trong vài giây rồi tự đóng.)
"""
import os
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
import customtkinter as ctk

from gui.dpi import hide_grid_widget, install_smooth_dpi_scaling, show_grid_widget
from gui.theme import apply_ttk_theme
from schedule_work.scheduler import JobScheduler
from schedule_work.tasks import ScheduledTaskManager, ScheduleSpec, TaskDefinition, TaskParameter


class FakeDatabase:
    """Giả lập MyDatabase: trả kết quả theo đúng cấu trúc dict của bản thật."""

    def __init__(self):
        self.calls = []
        self.users = [
            ("U001", "Quản trị", "admin@example.com", True, datetime(2026, 1, 5, 8, 30), "Admin", 3),
            ("U002", "Người dùng", "user@example.com", False, None, "User", 1),
        ]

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

    def delete_account(self, email=None, *, user_id=None):
        self.calls.append(("delete_account", email, user_id))
        return self._ok([(user_id,)])

    def change_role_user(self, privilege, email=None, *, user_id=None):
        self.calls.append(("change_role_user", privilege, email, user_id))
        return self._ok([(user_id,)])

    def cleanup_expired_sessions(self):
        self.calls.append("cleanup_expired_sessions")
        return self._ok([(1,), (2,)])

    def check_connection(self):
        return True


_SHARED = {"root": None, "errors": []}


def _shared_root():
    """
    Một cửa sổ gốc DUY NHẤT cho cả mô-đun kiểm thử.
    (Hủy rồi tạo lại cửa sổ gốc CustomTkinter trong cùng tiến trình làm các lệnh `after` nội bộ của
    thư viện báo lỗi "invalid command name" vô hại nhưng gây nhiễu.)
    """
    if _SHARED["root"] is None:
        install_smooth_dpi_scaling()
        root = ctk.CTk()
        root.geometry("1280x760+60+60")
        root.title("Kiểm thử giao diện")
        root.report_callback_exception = lambda exc, val, tb: _SHARED["errors"].append((exc, val))
        apply_ttk_theme(root)
        root.update()
        _SHARED["root"] = root
    return _SHARED["root"]


def tearDownModule():  # pylint: disable=invalid-name
    """Đóng cửa sổ gốc sau khi mọi ca kiểm thử của mô-đun đã chạy xong."""
    root, _SHARED["root"] = _SHARED["root"], None
    if root is not None:
        try:
            root.destroy()
        except Exception:  # pylint: disable=broad-except
            pass


class GuiTestCase(unittest.TestCase):
    """Dùng chung một cửa sổ gốc; mọi lỗi trong callback Tk đều được ghi lại."""

    root = None
    errors = _SHARED["errors"]

    @classmethod
    def setUpClass(cls):
        cls.root = _shared_root()

    def setUp(self):
        self.errors.clear()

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


class HomePageTests(GuiTestCase):
    def test_load_select_and_run_action(self):
        from gui import home_window

        database = FakeDatabase()
        page = home_window.HomePage(self.root, database)
        page.pack(fill="both", expand=True)
        # Không bật hộp thoại thật trong lúc kiểm thử
        dialogs = []
        page.show_info = lambda title, message: dialogs.append(("info", title, message))
        page.show_warning = lambda title, message: dialogs.append(("warning", title, message))
        page.show_error = lambda title, message: dialogs.append(("error", title, message))
        page.ask_ok_cancel = lambda title, message: True
        try:
            self.settle()
            self.assertEqual(str(page.activate_account_button.cget("state")), "disabled")

            page.get_info_all_user()
            self.assertTrue(self.pump(lambda: len(page.treeview_account.get_children()) == 2))
            self.settle()
            # Màn hình chờ đã ẩn và không còn giữ khóa thao tác
            self.assertEqual(self.root.grab_current(), None)

            first = page.treeview_account.get_children()[0]
            self.assertEqual(page.treeview_account.item(first, "values")[3], "Đã kích hoạt")
            page.treeview_account.selection_set(first)
            self.settle(0.2)
            self.assertEqual(str(page.activate_account_button.cget("state")), "normal")
            self.assertEqual(page._selected.email, "admin@example.com")  # pylint: disable=protected-access

            # Khóa tài khoản đang chọn -> gọi CSDL trong luồng nền rồi tự nạp lại danh sách
            page.activate_account_user(activate=False)
            self.assertTrue(self.pump(lambda: database.calls.count("get_information_all_user") >= 2))
            self.settle()
            self.assertIn(("activate_user", "admin@example.com", False, "U001"), database.calls)
            self.assertTrue(any(kind == "info" for kind, _title, _message in dialogs))
            self.assert_no_tk_errors()
        finally:
            page.destroy()
            self.settle(0.2)

    def test_destroy_while_task_running_is_safe(self):
        from gui import home_window

        release = threading.Event()
        database = FakeDatabase()
        original = database.get_information_all_user

        def slow():
            release.wait(2)
            return original()

        database.get_information_all_user = slow
        page = home_window.HomePage(self.root, database)
        page.pack(fill="both", expand=True)
        self.settle(0.2)
        page.get_info_all_user()
        self.settle(0.2)
        page.destroy()            # Hủy trang khi tác vụ nền còn chạy (giống lúc đăng xuất)
        release.set()
        self.settle(0.5)          # Kết quả về sau khi trang đã hủy phải bị bỏ qua, không lỗi
        self.assertEqual(self.root.grab_current(), None)
        self.assert_no_tk_errors()


class DatabasePageTests(GuiTestCase):
    def test_open_every_section_without_connection(self):
        from core import paths
        from gui import database_window

        with tempfile.TemporaryDirectory() as folder:
            # Không ghi vào data/backup/scheduler.json thật của dự án
            original_data_path = paths.data_path
            database_window.data_path = lambda relative, for_write=False: os.path.join(folder, "scheduler.json")
            try:
                page = database_window.DatabasePage(self.root, FakeDatabase())
                page.pack(fill="both", expand=True)
                dialogs = []
                for name in ("show_info", "show_warning", "show_error"):
                    setattr(page, name, lambda title, message, _n=name: dialogs.append((_n, title)))
                try:
                    for key in ("Connection", "Dashboard", "Databases", "Schedule", "Restore", "Logs",
                                "Connection"):
                        page.show_page(key)
                        self.settle(0.35)
                        self.assertEqual(page.active_key, key)
                    self.assertFalse(page.sql.is_configured)
                    self.assertIsNone(page.connection_string)
                    # Chỉ đúng một trang con được hiển thị tại một thời điểm
                    visible = [key for key, frame in page.pages.items() if frame.winfo_manager()]
                    self.assertEqual(visible, ["Connection"])
                    self.assert_no_tk_errors()
                finally:
                    page.destroy()
                    self.settle(0.2)
            finally:
                database_window.data_path = original_data_path


class SchedulePageTests(GuiTestCase):
    def test_edit_schedule_and_run_task(self):
        from gui import schedule_window

        with tempfile.TemporaryDirectory() as folder:
            scheduler = JobScheduler(state_path=os.path.join(folder, "state.json"),
                                     ui_post=None, catch_up_delay_seconds=0)
            manager = ScheduledTaskManager(scheduler, os.path.join(folder, "tasks.json"))
            runs = []

            def handler(ctx):
                runs.append(ctx.param("note"))
                return f"đã chạy với ghi chú {ctx.param('note')}"

            manager.register(TaskDefinition(
                key="demo.task", title="Tác vụ thử", description="Chỉ dùng để kiểm thử.",
                handler=handler, default_schedule=ScheduleSpec(kind="daily", time="07:00"),
                default_enabled=False,
                parameters=(TaskParameter("note", "Ghi chú", required=True),),
            ))
            scheduler.start()
            page = schedule_window.SchedulePage(self.root, None,
                                                app_context=SimpleNamespace(task_manager=manager))
            page.pack(fill="both", expand=True)
            try:
                page.on_show()
                self.settle()
                self.assertEqual(page.tree.get_children(), ("demo.task",))
                self.assertEqual(page.tree.item("demo.task", "values")[5], "Tắt")

                page.tree.selection_set("demo.task")
                self.settle(0.2)
                self.assertEqual(page.time_entry.get(), "07:00")

                # Bật mà chưa nhập tham số bắt buộc -> báo lỗi, không lưu
                page.enabled_var.set(True)
                page._save()  # pylint: disable=protected-access
                self.assertFalse(manager.status("demo.task").enabled)

                # Đổi sang hằng tuần (Thứ 2, Thứ 6) lúc 6:5 và nhập tham số -> lưu được
                page.kind_var.set(schedule_window.KIND_LABELS["weekly"])
                page._update_field_visibility()  # pylint: disable=protected-access
                page.time_entry.delete(0, "end")
                page.time_entry.insert(0, "6:5")
                for index, variable in enumerate(page._weekday_vars):  # pylint: disable=protected-access
                    variable.set(index in (0, 4))
                page._param_entries["note"].insert(0, "xin chào")  # pylint: disable=protected-access
                page._save()  # pylint: disable=protected-access
                status = manager.status("demo.task")
                self.assertTrue(status.enabled)
                self.assertEqual(status.schedule.kind, "weekly")
                self.assertEqual(status.schedule.time, "06:05")
                self.assertEqual(status.schedule.weekdays, (0, 4))
                self.assertEqual(status.schedule_text, "Thứ 2, Thứ 6 lúc 06:05")
                self.assertTrue(os.path.exists(os.path.join(folder, "tasks.json")))

                # Chạy ngay -> kết quả hiện trong bảng
                page._run_now()  # pylint: disable=protected-access
                self.assertTrue(self.pump(lambda: runs == ["xin chào"]))
                self.assertTrue(self.pump(
                    lambda: "đã chạy" in page.tree.item("demo.task", "values")[4], timeout=3))
                self.assert_no_tk_errors()
            finally:
                page.destroy()
                scheduler.shutdown(wait=True, timeout=2)
                self.settle(0.2)


class FakeAuthDatabase(FakeDatabase):
    """Giả lập phần xác thực của MyDatabase với một tài khoản có mật khẩu băm thật (scrypt)."""

    def __init__(self, password: str):
        super().__init__()
        from services.hash import Hash

        self.salt, self.password_hash = Hash.scrypt(password)

    def get_password_salt_password_privilege_user(self, email):
        self.calls.append(("credentials", email))
        if email != "admin@example.com":
            return self._ok([])
        # Cột: PasswordHash, PasswordSalt, IsActivate, ActivatedAt, Privilege, UserId, AuthVersion
        return self._ok([(self.password_hash, self.salt, True, datetime(2026, 1, 5), "Admin", "U001", 3)])

    def record_local_login(self, user_id, expected_auth_version):
        self.calls.append(("record_local_login", user_id, expected_auth_version))
        return self._ok([(user_id,)])

    def create_session_by_email(self, email, days, device_info, expected_auth_version):
        self.calls.append(("create_session", email, days, expected_auth_version))
        result = self._ok()
        result["token"] = "token-phien-ngan"
        return result

    def get_user_by_session(self, token):
        self.calls.append(("get_user_by_session", token))
        # User_Name, Email, IsActive, Privilege, Status, ExpiresAt
        return self._ok([("Quản trị", "admin@example.com", True, "Admin", 1, datetime(2099, 1, 1))])

    def revoke_session(self, token):
        self.calls.append(("revoke_session", token))
        return self._ok()


class FakeSessionStore:
    """Thay SessionStore thật: không đọc/ghi phiên đăng nhập đã lưu trên máy."""

    def __init__(self):
        self.cleared = 0
        self.saved = 0

    def load(self):
        return None

    def save(self, _record):
        self.saved += 1

    def clear(self):
        self.cleared += 1


class LoginWindowTests(GuiTestCase):
    def test_password_login_success_and_failure(self):
        from gui import login_gui

        warnings = []
        original_warning = login_gui.messagebox.showwarning
        login_gui.messagebox.showwarning = lambda title, message, **kwargs: warnings.append((title, message))
        database = FakeAuthDatabase("mat-khau-dung")
        results = []
        store = FakeSessionStore()
        window = login_gui.LoginWindow(
            self.root, results.append, lambda: results.append("closed"), software_name="Kiểm thử",
            auto_login=False, session_store=store, database_service=database)
        try:
            self.settle(0.5)
            # Sai mật khẩu -> cảnh báo, không đăng nhập
            window.email_login.insert(0, "admin@example.com")
            window.passwd_entry.insert(0, "sai-mat-khau")
            window.check_login()
            self.assertTrue(self.pump(lambda: len(warnings) == 1))
            self.assertEqual(results, [])
            self.assertTrue(self.pump(lambda: not window._busy))  # pylint: disable=protected-access

            # Đúng mật khẩu -> trả AuthSession, ghi nhận lần đăng nhập với đúng AuthVersion
            window.passwd_entry.delete(0, "end")
            window.passwd_entry.insert(0, "mat-khau-dung")
            window.check_login()
            self.assertTrue(self.pump(lambda: len(results) == 1))
            session = results[0]
            # Không tích "ghi nhớ": vẫn có token phiên ngắn (cho trang Trò chuyện) nhưng KHÔNG lưu ra đĩa
            self.assertEqual((session.email, session.permission, session.token, session.remembered),
                             ("admin@example.com", "Admin", "token-phien-ngan", False))
            self.assertEqual(store.saved, 0)
            self.assertIn(("create_session", "admin@example.com", 1, 3), database.calls)
            self.assertIn(("record_local_login", "U001", 3), database.calls)
            self.settle(0.3)
            self.assert_no_tk_errors()
        finally:
            login_gui.messagebox.showwarning = original_warning
            try:
                window.destroy()
            except Exception:  # pylint: disable=broad-except
                pass
            self.settle(0.3)

    def test_closing_reports_to_owner(self):
        from gui import login_gui

        events = []
        window = login_gui.LoginWindow(
            self.root, events.append, lambda: events.append("closed"), auto_login=False,
            session_store=FakeSessionStore(), database_service=FakeAuthDatabase("x"))
        self.settle(0.4)
        window.open_forgot_password_frame()
        self.settle(0.2)
        window.back_to_login_frame()
        window.open_create_account_frame()
        self.settle(0.2)
        window.back_to_login_frame()
        self.settle(0.2)
        window.on_closing()
        self.settle(0.3)
        self.assertEqual(events, ["closed"])
        self.assert_no_tk_errors()


class FakeChatbotClient:
    """Giả lập services.chatbot_client.ChatbotClient (không gọi mạng)."""

    def __init__(self, admin_view=False):
        self.calls = []
        self.admin_view = admin_view
        self.items = [{"id": "c1", "title": "Lỗi tem", "last_activity_at": "2026-12-17T09:30:00",
                       "user_id": "app:U001"}]
        # Hội thoại của người khác (U002) – chỉ admin xem được
        self.others = [{"id": "c9", "title": "Hỏi của U002", "last_activity_at": "2026-12-17T08:00:00",
                        "user_id": "app:U002", "is_active": True}]

    def me(self):
        self.calls.append("me")
        return {"mode": "app_session", "admin_view": self.admin_view,
                "user": {"user_id": "U001", "email": "admin@example.com", "name": "Quản trị",
                         "privilege": "Admin", "owner": "app:U001"}}

    def admin_list_conversations(self, include_disabled=True, limit=300, owner=None):  # pylint: disable=unused-argument
        self.calls.append("admin_list")
        return list(self.items) + list(self.others)

    def admin_get_conversation(self, conversation_id):
        self.calls.append(("admin_get", conversation_id))
        return {"conversation": {"id": conversation_id, "title": "Hỏi của U002", "is_active": True,
                                 "user_id": "app:U002"},
                "messages": [{"turn": 1, "role": "user", "content": "Bí mật của U002"},
                             {"turn": 1, "role": "assistant", "content": "**Trả lời** cho U002"}]}

    def list_conversations(self, include_disabled=False, limit=100):  # pylint: disable=unused-argument
        self.calls.append("list")
        return list(self.items)

    def get_conversation(self, conversation_id, last_turns=None):  # pylint: disable=unused-argument
        self.calls.append(("get", conversation_id))
        return {"conversation": {"id": conversation_id, "title": "Lỗi tem", "is_active": True},
                "messages": [{"turn": 1, "role": "user", "content": "Tem lỗi?"},
                             {"turn": 1, "role": "assistant", "content": "Có 3 lỗi [1].",
                              "sources": [{"n": 1, "type": "document", "cited": True, "file_name": "a.pdf",
                                           "location": "trang 2"}], "warnings": []}]}

    def create_conversation(self, title=None):
        self.calls.append(("create", title))
        conv = {"id": "c2", "title": title, "last_activity_at": "2026-12-17T10:00:00"}
        self.items.insert(0, conv)
        return conv

    def ask_stream(self, conversation_id, question, on_event, should_stop=lambda: False):
        self.calls.append(("ask", conversation_id, question))
        on_event("status", {"text": "Đang tìm..."})
        time.sleep(0.05)
        on_event("delta", {"text": "Trả "})
        on_event("delta", {"text": "lời"})
        final = {"answer": "Trả lời đầy đủ [1].", "warnings": [],
                 "sources": [{"n": 1, "type": "database", "cited": True, "database": "LabelInspection", "rows": 3}]}
        on_event("done", final)
        return None if should_stop() else final


class ChatPageTests(GuiTestCase):
    def test_list_open_and_ask_in_new_conversation(self):
        from gui import chat_window

        context = SimpleNamespace(session=SimpleNamespace(token="tok"))
        page = chat_window.ChatPage(self.root, FakeDatabase(), app_context=context)
        page.pack(fill="both", expand=True)
        client = FakeChatbotClient()
        page.client = client
        page._set_busy(False)       # pylint: disable=protected-access
        dialogs = []
        page.show_error = lambda title, message: dialogs.append(("error", message))
        page.show_warning = lambda title, message: dialogs.append(("warning", message))
        try:
            page.on_show()
            self.assertTrue(self.pump(lambda: len(page._buttons) == 1))   # pylint: disable=protected-access

            page.open_conversation("c1")
            self.assertTrue(self.pump(lambda: "Có 3 lỗi" in page.messages.get("1.0", "end")))
            self.assertIn("a.pdf – trang 2", page.messages.get("1.0", "end"))

            # Cuộc trò chuyện mới: gửi câu hỏi -> tạo trên server rồi stream câu trả lời
            page.new_conversation()
            page.input_box.insert("1.0", "Hôm nay bao nhiêu tem NG?")
            page.send()
            self.assertTrue(self.pump(lambda: "Trả lời đầy đủ" in page.messages.get("1.0", "end")))
            self.assertTrue(self.pump(lambda: len(page._buttons) == 2))   # pylint: disable=protected-access
            text = page.messages.get("1.0", "end")
            self.assertNotIn("Trả lời\n", text)                           # phần stream đã được thay
            self.assertIn("CSDL LabelInspection (3 dòng)", text)
            self.assertEqual(page.current_id, "c2")
            self.assertIn(("create", "Hôm nay bao nhiêu tem NG?"), client.calls)
            self.assertEqual(dialogs, [])
            self.assert_no_tk_errors()
        finally:
            page.destroy()
            self.settle(0.2)

    def test_auth_error_asks_to_login_again(self):
        from gui import chat_window
        from services.chatbot_client import ChatbotAuthError

        page = chat_window.ChatPage(self.root, FakeDatabase(),
                                    app_context=SimpleNamespace(session=SimpleNamespace(token="cu")))
        page.pack(fill="both", expand=True)
        client = FakeChatbotClient()

        def expired(*_args, **_kwargs):
            raise ChatbotAuthError("Phiên đăng nhập đã hết hạn", 401)

        client.list_conversations = expired
        page.client = client
        dialogs = []
        page.show_warning = lambda title, message: dialogs.append(message)
        try:
            page.load_conversations()
            self.assertTrue(self.pump(lambda: dialogs))
            self.assertIn("hết hạn", dialogs[0])
            self.assert_no_tk_errors()
        finally:
            page.destroy()
            self.settle(0.2)


    def test_admin_view_all_is_read_only(self):
        """Server bật CHAT_ADMIN_VIEW + tài khoản Admin -> công tắc hiện; hội thoại người khác chỉ đọc."""
        from gui import chat_window

        context = SimpleNamespace(session=SimpleNamespace(token="tok"), permission="Admin")
        page = chat_window.ChatPage(self.root, FakeDatabase(), app_context=context)
        page.pack(fill="both", expand=True)
        client = FakeChatbotClient(admin_view=True)
        page.client = client
        page._set_busy(False)       # pylint: disable=protected-access
        dialogs = []
        page.show_error = lambda title, message: dialogs.append(message)
        try:
            page.on_show()
            self.assertTrue(self.pump(lambda: len(page._buttons) == 1))   # pylint: disable=protected-access
            self.assertTrue(page.admin_allowed)
            self.assertTrue(page.admin_switch.winfo_ismapped())

            page.admin_switch.select()
            page._toggle_admin()        # pylint: disable=protected-access
            self.assertTrue(self.pump(lambda: len(page._buttons) == 2))   # pylint: disable=protected-access
            # Tên chủ hội thoại lấy từ CSDL của app
            self.assertIn("Người dùng · ", page._buttons["c9"].cget("text"))  # pylint: disable=protected-access

            page.open_conversation("c9")
            self.assertTrue(self.pump(lambda: "Bí mật của U002" in page.messages.get("1.0", "end")))
            self.assertIn("user@example.com", page.status_label.cget("text"))   # email đầy đủ ở thanh trạng thái
            self.assertIn(("admin_get", "c9"), client.calls)
            self.assertEqual(page.send_button.cget("state"), "disabled")
            self.assertEqual(page.rename_button.cget("state"), "disabled")
            self.assertIn("chỉ đọc", page.status_label.cget("text"))
            self.assertNotIn("**", page.messages.get("1.0", "end"))

            # Tắt công tắc -> quay về danh sách của mình, hết chế độ chỉ đọc
            page.admin_switch.deselect()
            page._toggle_admin()        # pylint: disable=protected-access
            self.assertTrue(self.pump(lambda: len(page._buttons) == 1))   # pylint: disable=protected-access
            self.assertFalse(page._read_only)                             # pylint: disable=protected-access
            self.assertEqual(page.send_button.cget("state"), "normal")
            self.assertEqual(dialogs, [])
            self.assert_no_tk_errors()
        finally:
            page.destroy()
            self.settle(0.2)

    def test_admin_switch_hidden_for_normal_user(self):
        """Server bật admin_view nhưng tài khoản chỉ là User -> không hiện công tắc."""
        from gui import chat_window

        context = SimpleNamespace(session=SimpleNamespace(token="tok"), permission="User")
        page = chat_window.ChatPage(self.root, FakeDatabase(), app_context=context)
        page.pack(fill="both", expand=True)
        page.client = FakeChatbotClient(admin_view=True)
        try:
            page.on_show()
            self.assertTrue(self.pump(lambda: len(page._buttons) == 1))   # pylint: disable=protected-access
            self.assertFalse(page.admin_allowed)
            self.assertFalse(page.admin_switch.winfo_ismapped())
            self.assert_no_tk_errors()
        finally:
            page.destroy()
            self.settle(0.2)


class MarkdownRendererTests(GuiTestCase):
    SAMPLE = """### Thông tin nhân viên

* **Mã nhân viên (Code):** 10739 [2]
* *Bộ phận:* `IT`
  1. Cấp con

> Ghi chú trích dẫn

| Cột A | Cột B |
|:------|------:|
| x     | 12    |

Công thức $\\frac{a+b}{2} \\le \\sqrt{x^2}$ và \\(\\alpha_1\\)

$$E = mc^2$$

```python
print("**giữ nguyên**")
```
"""

    def test_render_hides_markdown_syntax(self):
        from gui.markdown_view import MarkdownRenderer

        box = ctk.CTkTextbox(self.root)
        box.pack()
        try:
            renderer = MarkdownRenderer(box._textbox, scaling=1.25, mode="dark")   # pylint: disable=protected-access
            renderer.render(self.SAMPLE)
            text = box.get("1.0", "end")
            code_free = text.replace('print("**giữ nguyên**")', "")
            for marker in ("**", "###", "$", "\\frac", "```", "|:---", "> Ghi"):
                self.assertNotIn(marker, code_free)
            self.assertIn('print("**giữ nguyên**")', text)           # code giữ nguyên ký tự
            self.assertIn("Mã nhân viên (Code):", text)
            self.assertIn("(a+b)/2 ≤ √(x²)", text)
            self.assertIn("α₁", text)
            self.assertIn("E = mc²", text)
            self.assertIn("┌", text)                                  # bảng vẽ bằng ký tự khung
            self.assertIn("•", text)
            renderer.apply_style(scaling=1.0, mode="light")           # đổi DPI/sáng tối không lỗi
            self.assert_no_tk_errors()
        finally:
            box.destroy()


class AppearanceModeTests(GuiTestCase):
    def test_switching_light_dark_with_pages_open(self):
        from gui import database_window

        with tempfile.TemporaryDirectory() as folder:
            original_data_path = database_window.data_path
            database_window.data_path = lambda relative, for_write=False: os.path.join(folder, "scheduler.json")
            page = database_window.DatabasePage(self.root, FakeDatabase())
            page.pack(fill="both", expand=True)
            try:
                page.show_page("Dashboard")
                self.settle(0.4)
                for mode in ("light", "dark"):
                    ctk.set_appearance_mode(mode)
                    self.settle(0.4)
                self.assert_no_tk_errors()
            finally:
                ctk.set_appearance_mode("dark")
                database_window.data_path = original_data_path
                page.destroy()
                self.settle(0.2)


class DpiHelperTests(GuiTestCase):
    def test_destroyed_dropdowns_do_not_leak_scaling_callbacks(self):
        """
        CustomTkinter 5.2.2 không gỡ hàm co giãn của menu thả xuống khi CTkComboBox/CTkOptionMenu bị hủy
        -> rò rỉ bộ nhớ và lỗi TclError ở lần đổi DPI kế tiếp. gui/dpi.py phải vá được lỗi này.
        """
        callbacks = ctk.ScalingTracker.window_widgets_dict[self.root]
        before = len(callbacks)
        frame = ctk.CTkFrame(self.root)
        frame.pack()
        ctk.CTkComboBox(frame, values=["a", "b"]).pack()
        ctk.CTkOptionMenu(frame, values=["a", "b"]).pack()
        self.settle(0.1)
        self.assertGreater(len(callbacks), before)
        frame.destroy()
        self.settle(0.1)
        self.assertEqual(len(callbacks), before)
        # Đổi tỉ lệ sau khi hủy không được gây lỗi
        ctk.ScalingTracker.update_scaling_callbacks_for_window(self.root)
        self.settle(0.3)
        self.assert_no_tk_errors()

    def test_hidden_pages_are_rescaled_in_background(self):
        """Widget đang ẩn được co giãn dần ở nền; flush_pending_scaling() hoàn tất ngay khi cần."""
        from gui import dpi

        shown = ctk.CTkFrame(self.root)
        shown.pack()
        ctk.CTkLabel(shown, text="đang hiện").pack()
        hidden_page = ctk.CTkFrame(self.root)          # Trang chưa được đưa lên màn hình
        hidden_labels = [ctk.CTkLabel(hidden_page, text=f"ẩn {i}") for i in range(40)]
        for label in hidden_labels:
            label.pack()
        calls = []
        originals = [label._set_scaling for label in hidden_labels]  # pylint: disable=protected-access
        try:
            self.settle(0.1)
            for label, original in zip(hidden_labels, originals):
                ctk.ScalingTracker.remove_widget(original, label)

                def spy(widget_scaling, window_scaling, _original=original):
                    calls.append(widget_scaling)
                    _original(widget_scaling, window_scaling)

                ctk.ScalingTracker.add_widget(spy, label)
                label._spy = spy  # pylint: disable=protected-access

            ctk.ScalingTracker.update_scaling_callbacks_for_window(self.root)
            # Hàm thường (không gắn với widget) được gọi ngay nên ở đây spy chạy ngay;
            # điều cần kiểm tra là hàng đợi nền hoạt động và flush không lỗi.
            dpi.flush_pending_scaling(self.root)
            self.assertEqual(len(calls), len(hidden_labels))
            self.assertNotIn(self.root, dpi._deferred_callbacks)  # pylint: disable=protected-access
            self.assert_no_tk_errors()
        finally:
            for label in hidden_labels:
                ctk.ScalingTracker.remove_widget(getattr(label, "_spy", None), label)
            shown.destroy()
            hidden_page.destroy()
            self.settle(0.1)

    def test_hidden_widget_survives_rescaling(self):
        """Widget ẩn bằng hide_grid_widget không tự hiện lại khi CustomTkinter vẽ lại theo tỉ lệ mới."""
        frame = ctk.CTkFrame(self.root)
        frame.pack()
        kept = ctk.CTkButton(frame, text="hiện")
        kept.grid(row=0, column=0, padx=4)
        hidden = ctk.CTkButton(frame, text="ẩn")
        hidden.grid(row=0, column=1, padx=4)
        try:
            hide_grid_widget(hidden)
            self.settle(0.1)
            self.assertEqual(hidden.winfo_manager(), "")
            # Giả lập đổi tỉ lệ DPI: CustomTkinter gọi lại lệnh grid đã ghi nhớ của từng widget
            ctk.ScalingTracker.update_scaling_callbacks_for_window(self.root)
            self.settle(0.2)
            self.assertEqual(hidden.winfo_manager(), "")
            self.assertEqual(kept.winfo_manager(), "grid")
            show_grid_widget(hidden)
            self.settle(0.1)
            self.assertEqual(hidden.winfo_manager(), "grid")
            self.assertEqual(int(hidden.grid_info()["column"]), 1)
        finally:
            frame.destroy()
            self.settle(0.1)


class TkFinalizerTests(GuiTestCase):
    """
    Đối tượng Tk (biến, phông, ảnh) có thể bị Python hủy ở luồng nền. Khi đó `__del__` không được
    gọi Tcl sai luồng (gây treo, hoặc lỗi "main thread is not in main loop" sau 1 giây cho MỖI đối
    tượng) mà phải nhường việc dọn cho luồng giao diện. Xem core/tk_finalizers.py.
    """

    def _variable_exists(self, name: str) -> bool:
        return bool(self.root.tk.getboolean(self.root.tk.call("info", "exists", name)))

    def _names(self, kind: str):
        return self.root.tk.splitlist(self.root.tk.call(kind, "names"))

    def test_garbage_collected_on_worker_thread_is_cleaned_on_ui_thread(self):
        import gc
        from tkinter import StringVar
        from tkinter import font as tkfont

        from PIL import Image, ImageTk

        from core.tk_finalizers import has_deferred_finalizers, run_deferred_finalizers
        from core.ui_dispatcher import get_dispatcher

        get_dispatcher(self.root)          # Dispatcher là nơi cài đặt lớp bảo vệ
        gc_was_enabled = gc.isenabled()
        gc.disable()                       # Để chắc chắn chính luồng nền bên dưới mới là nơi thu gom
        try:
            run_deferred_finalizers()
            font = tkfont.Font(root=self.root, family="Arial", size=11)
            variable = StringVar(self.root, value="x")
            photo = ImageTk.PhotoImage(Image.new("RGB", (4, 4)), master=self.root)
            font_name, variable_name, photo_name = font.name, str(variable), str(photo)
            cycle = {"font": font, "variable": variable, "photo": photo}
            cycle["self"] = cycle          # Vòng tham chiếu: chỉ bộ thu gom rác mới giải phóng được
            del font, variable, photo, cycle

            worker = threading.Thread(target=gc.collect)
            worker.start()
            worker.join(60)                # Luồng giao diện đứng chờ, như khi đang chờ một khóa
            self.assertFalse(worker.is_alive(), "Thu gom rác ở luồng nền bị treo vì gọi Tcl sai luồng")

            # Luồng nền không được đụng tới Tcl: mọi thứ còn nguyên, chờ luồng giao diện dọn
            self.assertTrue(has_deferred_finalizers())
            self.assertTrue(self._variable_exists(variable_name))
            self.assertIn(font_name, self._names("font"))
            self.assertIn(photo_name, self._names("image"))

            while run_deferred_finalizers():
                pass
            self.assertFalse(self._variable_exists(variable_name))
            self.assertNotIn(font_name, self._names("font"))
            self.assertNotIn(photo_name, self._names("image"))
        finally:
            if gc_was_enabled:
                gc.enable()

    def test_last_reference_dropped_on_worker_thread_is_cleaned_by_dispatcher(self):
        from tkinter import StringVar

        from core.ui_dispatcher import get_dispatcher

        get_dispatcher(self.root)
        variable = StringVar(self.root, value="y")
        variable_name = str(variable)
        box = [variable]
        del variable

        worker = threading.Thread(target=box.clear)   # Luồng nền làm rơi tham chiếu cuối cùng
        worker.start()
        worker.join(60)
        self.assertFalse(worker.is_alive())
        self.assertTrue(self._variable_exists(variable_name))
        # Không cần gọi gì thêm: nhịp kiểm tra của dispatcher tự dọn trên luồng giao diện
        self.assertTrue(self.pump(lambda: not self._variable_exists(variable_name), timeout=5.0))
        self.assert_no_tk_errors()


def monitoring_responses():
    """Kết quả giả lập cho MỌI truy vấn của mục Giám sát và Dashboard (máy chủ bản Standard có Agent)."""
    import datetime as dt

    from tests.test_sql_monitor import standard_edition_responses

    now = dt.datetime.now()
    today = now.date()
    log_rows = [
        (now - dt.timedelta(minutes=1), "Backup", "Log was backed up. Database: Sales"),
        (now - dt.timedelta(minutes=9), "Logon", "Login failed for user 'sa'. Reason: Password did not match"),
        (now - dt.timedelta(hours=2), "Backup", "BACKUP failed to complete the command BACKUP LOG Sales. "
                                                "Check the backup application log."),
        (now - dt.timedelta(hours=3), "spid7s", "=CMD|' /C calc'!A0 giả lập chuỗi do người ngoài gửi tới"),
    ]
    return [
        # --- Dashboard ---
        ("GROUP BY CAST(bs.backup_finish_date AS date)", [(today, "L", 40, 4.0e6), (today, "D", 1, 2.0e9)]),
        ("DATEADD(HOUR, -24", [("L", 40), ("D", 1)]),
        ("SELECT TOP (?) bs.backup_finish_date", [(now - dt.timedelta(minutes=10), "Sales", "L", 0, 87000.0)]),
        ("SELECT COUNT(*) FROM sys.databases", [(3,)]),
        # --- Nhật ký lỗi ---
        ("xp_enumerrorlogs", [(0, "12/04/2026  22:57", 380000), (1, "11/18/2026  23:30", 53000)]),
        # Chỉ tệp hiện tại (số 0) có nội dung; các tệp lưu trữ trống
        ("xp_readerrorlog", lambda statement, _params: log_rows if "xp_readerrorlog 0," in statement else []),
        # --- Lịch sử job ---
        ("SELECT name FROM msdb.dbo.sysjobs", [("Nightly backup",), ("syspolicy_purge_history",)]),
        ("FROM msdb.dbo.sysjobhistory", [
            ("Nightly backup", 0, "(Job outcome)", 0, 20261203, 10000, 130, "The job failed."),
            ("Nightly backup", 0, "(Job outcome)", 1, 20261204, 10000, 215, "The job succeeded.")]),
        # --- Sức khỏe ---
        ("LastGoodCheckDbTime", [
            ("Sales", 5, "ONLINE", "MULTI_USER", "FULL", 150, "CHECKSUM", 0, 0, 0, "NOTHING", "sa",
             now - dt.timedelta(days=500), now - dt.timedelta(days=2)),
            ("Archive", 6, "ONLINE", "MULTI_USER", "SIMPLE", 150, "NONE", 1, 0, 0, "NOTHING", "sa",
             now - dt.timedelta(days=500), dt.datetime(1900, 1, 1))]),
        ("SUM(CAST(size AS bigint))", [(5, 0, 900.0), (5, 1, 120.0), (6, 0, 50.0), (6, 1, 8.0)]),
        ("DBCC SQLPERF", [("Sales", 120.0, 35.5, 0), ("Archive", 8.0, 12.0, 0)]),
        ("suspect_pages", []),
        ("dm_os_volume_stats", [("D:\\", 500.0e9, 20.0e9)]),
        # --- Đang chạy ---
        ("sys.dm_exec_requests", [
            (77, "running", "BACKUP DATABASE", "Sales", 42.5, now - dt.timedelta(minutes=3), 180000,
             240000, 0, "BACKUPIO", "DOMAIN\\svc", "SRV01", "SQLAgent - TSQL JobStep",
             "BACKUP DATABASE [Sales] TO DISK = N'E:\\bk\\sales.bak' WITH PASSWORD = 'bimat'")]),
    ] + standard_edition_responses(now=now)


class MonitoringPageTests(GuiTestCase):
    """Mục "Giám sát" và Dashboard với một phiên kết nối SQL Server GIẢ LẬP (không cần SQL Server)."""

    def setUp(self):
        super().setUp()
        from gui import database_window
        from services import sql_server_monitor as monitor
        from tests.test_sql_monitor import FakeSqlSession

        self.monitor = monitor
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        original_data_path = database_window.data_path
        database_window.data_path = lambda relative, for_write=False: os.path.join(
            self.folder.name, "scheduler.json")
        self.addCleanup(setattr, database_window, "data_path", original_data_path)

        # Không gọi PowerShell thật: tác vụ Windows cũng được giả lập
        original_tasks = monitor.load_windows_backup_tasks
        monitor.load_windows_backup_tasks = lambda *args, **kwargs: [
            monitor.WindowsTask("BK_LOG_Sales", "\\", "Ready", "powershell.exe -File b.ps1 -SqlPass ***",
                                "ADMIN", datetime(2026, 12, 4, 22, 55), 0x800710E0,
                                datetime(2026, 12, 4, 23, 1))]
        self.addCleanup(setattr, monitor, "load_windows_backup_tasks", original_tasks)

        self.page = database_window.DatabasePage(self.root, FakeDatabase())
        self.page.pack(fill="both", expand=True)
        self.dialogs = []
        self.session = FakeSqlSession(monitoring_responses())
        self.session.info = SimpleNamespace(server="SRV01")
        self.page.sql = self.session

    def tearDown(self):
        self.page.destroy()
        self.settle(0.2)

    def silence_dialogs(self, frame):
        for name in ("show_info", "show_warning", "show_error"):
            setattr(frame, name, lambda title, message, _n=name: self.dialogs.append((_n, title, message)))

    def open_tab(self, monitor_frame, title):
        monitor_frame.tab_selector.set(title)
        monitor_frame._show_tab(title)  # pylint: disable=protected-access
        tab = monitor_frame._tabs[title]  # pylint: disable=protected-access
        self.assertTrue(self.pump(
            lambda: tab.lbl_status.cget("text") not in ("", "Đang tải dữ liệu từ máy chủ...")), title)
        self.settle(0.1)
        return tab

    def test_dashboard_shows_live_figures_and_falls_back_to_sample(self):
        self.page.show_page("Dashboard")
        dashboard = self.page.pages["Dashboard"]
        self.assertTrue(self.pump(lambda: "Số liệu thật" in dashboard.lbl_source.cget("text")))
        self.settle(0.3)
        figures = {key: label.cget("text") for key, label in dashboard._kpi_labels.items()}  # pylint: disable=protected-access
        self.assertEqual((figures["databases"], figures["backups_24h"], figures["failures_7d"]),
                         ("3", "41", "1"))
        rows = [dashboard.tv.item(item, "values") for item in dashboard.tv.get_children()]
        self.assertEqual({row[3] for row in rows}, {"OK", "FAIL"})          # có cả bản sao lưu lỗi
        self.assertTrue(dashboard.combo_canvas.find_all())
        self.assertTrue(dashboard.pie_canvas.find_all())

        # Ngắt kết nối -> quay về dữ liệu minh họa và nói rõ điều đó
        self.session.is_configured = False
        self.page.notify_connection_changed()
        self.settle(0.3)
        self.assertIn("MINH HỌA", dashboard.lbl_source.cget("text"))
        self.assert_no_tk_errors()

    def test_every_monitoring_tab_loads_and_exports(self):
        from gui.backup_page import monitor_frame as monitor_ui

        self.page.show_page("Monitor")
        frame = self.page.pages["Monitor"]

        # --- Backup tự động ---
        auto = frame._tabs["Backup tự động"]  # pylint: disable=protected-access
        self.silence_dialogs(auto)
        self.assertTrue(self.pump(lambda: auto._overview is not None))  # pylint: disable=protected-access
        self.settle(0.2)
        summary = auto.summary.get("1.0", "end")
        self.assertIn("ĐANG CHẠY", summary)
        self.assertIn("1/3 CSDL đang được sao lưu tự động", summary)
        self.assertIn("LỖI: BK_LOG_Sales", summary)
        databases = {auto.tree_databases.item(item, "values")[0]: auto.tree_databases.item(item, "tags")
                     for item in auto.tree_databases.get_children()}
        self.assertEqual(set(databases), {"Sales", "Archive", "master"})
        self.assertIn("critical", databases["Archive"])
        self.assertEqual(len(auto.tree_jobs.get_children()), 2)
        self.assertEqual(len(auto.tree_tasks.get_children()), 1)
        self.assertIn("critical", auto.tree_tasks.item(auto.tree_tasks.get_children()[0], "tags"))
        self.assertEqual(auto.job_box.winfo_manager(), "grid")      # có job của Agent -> mở bảng job trước
        auto.tree_jobs.selection_set(auto.tree_jobs.get_children()[0])
        self.settle(0.1)
        detail = auto.detail.get("1.0", "end")
        self.assertIn("BACKUP DATABASE [Sales]", detail)
        self.assertNotIn("bimat", detail)                           # mật khẩu trong lệnh của job bị che
        auto._on_source_chosen(auto.TASKS_TITLE)  # pylint: disable=protected-access
        self.settle(0.1)
        self.assertEqual((auto.job_box.winfo_manager(), auto.task_box.winfo_manager()), ("", "grid"))

        # --- Lịch sử job ---
        history = self.open_tab(frame, "Lịch sử job")
        self.assertEqual(len(history.tree.get_children()), 2)
        self.assertIn("1 lần lỗi", history.lbl_status.cget("text"))
        self.assertEqual(history.cbo_job.cget("values")[1], "Nightly backup")

        # --- Nhật ký SQL Server ---
        log_tab = self.open_tab(frame, "Nhật ký SQL Server")
        self.silence_dialogs(log_tab)
        self.assertEqual(len(log_tab.tree.get_children()), 4)
        self.assertEqual(len(log_tab.cbo_file.cget("values")), 2)   # tệp hiện tại + 1 tệp lưu trữ
        tags = [log_tab.tree.item(item, "tags") for item in log_tab.tree.get_children()]
        self.assertIn(("critical",), tags)
        self.assertIn(("warning",), tags)
        log_tab.tree.selection_set(log_tab.tree.get_children()[1])
        self.settle(0.1)
        self.assertIn("Login failed", log_tab.detail.get("1.0", "end"))

        # Xuất CSV: có BOM để Excel đọc đúng tiếng Việt, ô bắt đầu bằng "=" bị vô hiệu hóa
        target = os.path.join(self.folder.name, "nhat-ky.csv")
        original_dialog = monitor_ui.filedialog.asksaveasfilename
        monitor_ui.filedialog.asksaveasfilename = lambda **kwargs: target
        try:
            log_tab._export()  # pylint: disable=protected-access
        finally:
            monitor_ui.filedialog.asksaveasfilename = original_dialog
        with open(target, "rb") as stream:
            raw = stream.read()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        text = raw.decode("utf-8-sig")
        self.assertIn("Thời điểm,Nguồn,Mức độ,Nội dung", text)
        self.assertIn("'=CMD|", text)
        self.assertEqual(self.dialogs[-1][0], "show_info")

        # Đọc nhật ký lỗi -> thông báo dễ hiểu ngay trên thẻ, không ném lỗi ra giao diện
        self.session.responses.insert(0, ("xp_readerrorlog", RuntimeError(
            "xp_readerrorlog() returned error 2, 'The system cannot find the file specified.'")))
        log_tab.cbo_source.set("SQL Server Agent")
        log_tab.reload()
        self.assertTrue(self.pump(lambda: "không có tệp nhật ký" in log_tab.lbl_status.cget("text")))
        self.assertEqual(len(log_tab.tree.get_children()), 0)
        del self.session.responses[0]

        # --- Sức khỏe CSDL ---
        health = self.open_tab(frame, "Sức khỏe CSDL")
        rows = {health.tree.item(item, "values")[0]: health.tree.item(item, "values")
                for item in health.tree.get_children()}
        self.assertEqual(rows["Sales"][7], "Đạt")
        self.assertIn("AUTO_CLOSE", rows["Archive"][7])
        self.assertIn("SẮP ĐẦY", health.detail.get("1.0", "end"))   # ổ D: chỉ còn 4% trống

        # --- Đang chạy ---
        activity = self.open_tab(frame, "Đang chạy")
        self.assertEqual(len(activity.tree.get_children()), 1)
        values = activity.tree.item(activity.tree.get_children()[0], "values")
        self.assertEqual((str(values[0]), values[4]), ("77", "42.5%"))
        activity.tree.selection_set(activity.tree.get_children()[0])
        self.settle(0.1)
        self.assertNotIn("bimat", activity.detail.get("1.0", "end"))
        # Tự làm mới chỉ chạy khi thẻ đang hiển thị
        activity.auto_refresh.set(True)
        activity._schedule_refresh()  # pylint: disable=protected-access
        self.assertIsNotNone(activity._refresh_timer)  # pylint: disable=protected-access
        self.page.show_page("Connection")
        self.settle(0.1)
        self.assertIsNone(activity._refresh_timer)  # pylint: disable=protected-access
        self.assert_no_tk_errors()

    def test_tabs_explain_when_not_connected(self):
        self.session.is_configured = False
        self.page.show_page("Monitor")
        frame = self.page.pages["Monitor"]
        auto = frame._tabs["Backup tự động"]  # pylint: disable=protected-access
        self.settle(0.2)
        self.assertIn("Chưa kết nối", auto.lbl_status.cget("text"))
        self.assertEqual(self.session.statements, [])       # chưa kết nối thì không gửi truy vấn nào
        self.assert_no_tk_errors()


class AgentJobPanelTests(GuiTestCase):
    """Khung "Lịch bằng SQL Server Agent" ở mục Lịch Backup chỉ hiện khi máy chủ có Agent."""

    def make_page(self, responses):
        from gui import database_window
        from tests.test_sql_monitor import FakeSqlSession

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        original = database_window.data_path
        database_window.data_path = lambda relative, for_write=False: os.path.join(folder.name, "s.json")
        self.addCleanup(setattr, database_window, "data_path", original)
        page = database_window.DatabasePage(self.root, FakeDatabase())
        page.pack(fill="both", expand=True)
        self.addCleanup(lambda: (page.destroy(), self.settle(0.2)))
        page.sql = FakeSqlSession(responses)
        page.show_page("Schedule")
        return page.pages["Schedule"]

    def test_panel_shown_for_server_with_agent(self):
        from tests.test_sql_monitor import standard_edition_responses

        frame = self.make_page(standard_edition_responses())
        # Có Agent: hiện nút gạt và mặc định mở khung Agent (khung Task Scheduler ẩn, cùng chỗ)
        self.assertTrue(self.pump(lambda: frame.agent_frame.winfo_manager() == "grid"))
        self.assertEqual(frame.scheduler_mode.winfo_manager(), "grid")
        self.assertEqual(frame.task_frame.winfo_manager(), "")
        self.assertIn("ĐANG CHẠY", frame.lbl_agent.cget("text"))
        # Ô số tệp hai khung được đồng bộ khi chuyển qua lại
        frame.ent_agent_stripes.delete(0, "end")
        frame.ent_agent_stripes.insert(0, "3")
        frame._show_scheduler_mode(frame.MODE_WINDOWS)  # pylint: disable=protected-access
        self.settle(0.1)
        self.assertEqual((frame.task_frame.winfo_manager(), frame.agent_frame.winfo_manager()), ("grid", ""))
        self.assertEqual(frame.spn_stripes.get(), "3")
        self.assert_no_tk_errors()

    def test_panel_hidden_for_express(self):
        from datetime import datetime as dt
        frame = self.make_page([
            ("SERVERPROPERTY('MachineName')", [("PC\\SQLEXPRESS", "PC", "Express Edition (64-bit)",
                                               "16.0", "RTM", 4, "PC\\u", 1)]),
            ("sqlserver_start_time", [(dt(2026, 12, 1),)]),
            ("sys.dm_server_services", []),
        ])
        self.settle(0.6)
        # Express: không có nút gạt, chỉ có khung Task Scheduler
        self.assertEqual(frame.agent_frame.winfo_manager(), "")
        self.assertEqual(frame.scheduler_mode.winfo_manager(), "")
        self.assertEqual(frame.task_frame.winfo_manager(), "grid")
        self.assert_no_tk_errors()


class DatabaseSetupDialogTests(GuiTestCase):
    """Hộp thoại cấu hình kết nối CSDL: lưu có mã hóa, không lộ và không dùng sai mật khẩu đã lưu."""

    def setUp(self):
        super().setUp()
        from gui import db_setup_dialog
        from services.db_config import DatabaseSettings

        self.module = db_setup_dialog
        self.settings_class = DatabaseSettings
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.config_path = os.path.join(self.folder.name, "database.json")
        self.tested, self.saved, self.cancelled = [], [], []
        self.fail_with = None
        self.answers = []
        original = db_setup_dialog.messagebox.askyesno
        db_setup_dialog.messagebox.askyesno = lambda *args, **kwargs: self.answers.pop(0)
        self.addCleanup(setattr, db_setup_dialog.messagebox, "askyesno", original)
        self.dialog = None

    def tearDown(self):
        if self.dialog is not None:
            try:
                self.dialog.destroy()
            except Exception:  # pylint: disable=broad-except
                pass
        self.settle(0.2)

    def open(self, settings):
        def tester(candidate):
            self.tested.append(candidate)
            if self.fail_with is not None:
                raise self.fail_with
            return {"server": candidate.server, "database": candidate.database,
                    "login": candidate.username or "WINDOWS\\user", "version": "16.0"}

        self.dialog = self.module.DatabaseSetupDialog(
            self.root, settings=settings, message="Máy này chưa được cấu hình.",
            on_saved=self.saved.append, on_cancel=lambda: self.cancelled.append(True),
            config_path=self.config_path, tester=tester)
        self.settle(0.4)
        return self.dialog

    def test_first_configuration_is_saved_encrypted(self):
        dialog = self.open(self.settings_class())
        self.assertEqual(dialog.ent_password.get(), "")
        dialog._save()  # pylint: disable=protected-access
        self.assertIn("tên đăng nhập", dialog.lbl_status.cget("text"))     # thiếu thông tin -> không thử kết nối
        self.assertEqual(self.tested, [])

        dialog.ent_server.delete(0, "end")
        dialog.ent_server.insert(0, "MAYCHU\\SQLEXPRESS")
        dialog.ent_user.insert(0, "app_user")
        dialog.ent_password.insert(0, "mật khẩu; có ký tự }")
        dialog._test()  # pylint: disable=protected-access
        self.assertTrue(self.pump(lambda: "thành công" in dialog.lbl_status.cget("text")))
        self.assertEqual(self.saved, [])                    # "Kiểm tra kết nối" không tự lưu
        dialog._save()  # pylint: disable=protected-access
        self.assertTrue(self.pump(lambda: len(self.saved) == 1))
        saved = self.saved[0]
        self.assertEqual((saved.server, saved.username, saved.password),
                         ("MAYCHU\\SQLEXPRESS", "app_user", "mật khẩu; có ký tự }"))
        with open(self.config_path, encoding="utf-8") as stream:
            raw = stream.read()
        self.assertIn("dpapi:", raw)
        self.assertNotIn("mật khẩu; có ký tự", raw)
        self.assertEqual(self.settings_class.load(self.config_path, environ={}).password,
                         "mật khẩu; có ký tự }")
        self.assertFalse(dialog.winfo_exists())
        self.assert_no_tk_errors()

    def test_stored_password_is_never_shown_and_never_sent_to_another_server(self):
        stored = self.settings_class(server="SRV1", database="App", username="app_user",
                                     password="mat-khau-da-luu")
        dialog = self.open(stored)
        self.assertEqual(dialog.ent_password.get(), "")     # không điền lại mật khẩu đã lưu
        dialog.show_password.set(True)
        dialog._toggle_show()  # pylint: disable=protected-access
        self.assertEqual(dialog.ent_password.get(), "")     # bật "Hiện" cũng không có gì để xem

        # Đổi máy chủ mà để trống mật khẩu: KHÔNG được dùng mật khẩu đã lưu cho máy chủ khác
        dialog.ent_server.delete(0, "end")
        dialog.ent_server.insert(0, "MAY-CHU-LA")
        dialog._save()  # pylint: disable=protected-access
        self.settle(0.2)
        self.assertEqual(self.tested, [])
        self.assertIn("nhập mật khẩu", dialog.lbl_status.cget("text"))

        # Giữ nguyên máy chủ + tên đăng nhập và để trống mật khẩu: giữ mật khẩu cũ
        dialog.ent_server.delete(0, "end")
        dialog.ent_server.insert(0, "srv1")
        dialog._save()  # pylint: disable=protected-access
        self.assertTrue(self.pump(lambda: len(self.saved) == 1))
        self.assertEqual(self.tested[-1].password, "mat-khau-da-luu")
        self.assert_no_tk_errors()

    def test_failed_connection_asks_before_saving(self):
        import pyodbc

        dialog = self.open(self.settings_class(server="SRV1", username="app_user"))
        dialog.ent_password.insert(0, "sai-mat-khau")
        self.fail_with = pyodbc.Error("28000", "[28000] Login failed for user 'app_user'. (18456)")
        self.answers = [False]                              # "Vẫn lưu?" -> Không
        dialog._save()  # pylint: disable=protected-access
        self.assertTrue(self.pump(lambda: "Đăng nhập bị từ chối" in dialog.lbl_status.cget("text")))
        self.settle(0.2)
        self.assertEqual(self.saved, [])
        self.assertFalse(os.path.exists(self.config_path))
        self.assertTrue(dialog.winfo_exists())

        # Đổi sang đăng nhập Windows: không cần tên/mật khẩu, lưu không kèm thông tin SQL
        self.fail_with = None
        dialog.auth_mode.set("windows")
        dialog._toggle_auth()  # pylint: disable=protected-access
        dialog._save()  # pylint: disable=protected-access
        self.assertTrue(self.pump(lambda: len(self.saved) == 1))
        self.assertEqual((self.saved[0].auth_mode, self.saved[0].username, self.saved[0].password),
                         ("windows", None, None))
        self.assert_no_tk_errors()

    def test_cancel_reports_to_owner(self):
        dialog = self.open(self.settings_class())
        dialog._cancel()  # pylint: disable=protected-access
        self.settle(0.2)
        self.assertEqual((self.cancelled, self.saved), ([True], []))
        self.assertFalse(os.path.exists(self.config_path))
        self.assert_no_tk_errors()


if __name__ == "__main__":
    unittest.main()
