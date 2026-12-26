"""
Kiểm thử các chức năng của trang chủ (gui/home_window.py) với CSDL GIẢ LẬP: tìm kiếm, bộ lọc, sắp xếp,
ô số liệu, xuất CSV, tạo tài khoản, đăng xuất mọi thiết bị, và các chốt không cho quản trị viên tự khóa /
xóa / hạ quyền chính tài khoản đang đăng nhập.

Chạy:  python -m unittest tests.test_gui_home -v
(Cần màn hình: các cửa sổ sẽ hiện lên trong vài giây rồi tự đóng.)
"""
import csv
import io
import os
import tempfile
import threading
from datetime import datetime
from types import SimpleNamespace

# Nhập tests.test_gui_smoke trước: tệp đó thêm src vào sys.path và giữ cửa sổ gốc dùng chung
from tests.test_gui_smoke import FakeDatabase, GuiTestCase

# pylint: disable=wrong-import-position,wrong-import-order,protected-access
from core.context import AppContext
from gui import home_window
from gui.home_window import ALL_ROLES, ALL_STATUSES, STATUS_LOCKED, STATUS_PENDING


class HomeDatabase(FakeDatabase):
    """CSDL giả lập có đủ loại tài khoản: quản trị, chờ kích hoạt, đã khóa, khách có tên giống công thức."""

    def __init__(self):
        super().__init__()
        self.users = [
            ("U001", "Quản trị", "admin@example.com", True, datetime(2026, 1, 5, 8, 30), "Admin", 3),
            ("U002", "Nguyễn Văn Bình", "binh@example.com", False, None, "User", 1),
            ("U003", "Đặng Thị Ánh", "anh@example.com", False, datetime(2025, 12, 1, 2, 0), "User", 2),
            ("U004", "=CMD()", "khach@example.com", True, datetime(2026, 1, 2, 3, 0), "Guest", 1),
        ]
        self.records = [
            {"UserId": "U001", "FullName": "Trần Quản Trị", "LastLoginAt": datetime(2026, 1, 6, 1, 0),
             "CreatedAt": datetime(2025, 11, 1, 1, 0), "HasLocalPassword": 1},
            {"UserId": "U004", "FullName": None, "LastLoginAt": None,
             "CreatedAt": datetime(2026, 1, 1, 1, 0), "HasLocalPassword": 0},
        ]
        self.failures = {}      # tên hàm -> thông báo lỗi: hàm đó sẽ trả kết quả thất bại

    def _result(self, name, data=None):
        if name in self.failures:
            return {"success": False, "code": "LOI", "message": self.failures[name], "data": [],
                    "columns": [], "records": [], "result_sets": []}
        return self._ok(data)

    def get_information_all_user(self):
        self.calls.append("get_information_all_user")
        result = self._ok(list(self.users))
        result["records"] = list(self.records)
        return result

    def create_new_user(self, username, email, password):
        self.calls.append(("create_new_user", username, email))
        result = self._result("create_new_user", [(email,)])
        if result["success"]:
            self.users.append((f"U{len(self.users) + 1:03d}", username, email, False, None, "User", 1))
        assert password, "mật khẩu phải được truyền xuống tầng CSDL"
        return result

    def activate_user(self, email=None, activate=True, *, user_id=None):
        self.calls.append(("activate_user", email, activate, user_id))
        return self._result("activate_user", [(user_id,)])

    def change_role_user(self, privilege, email=None, *, user_id=None):
        self.calls.append(("change_role_user", privilege, email, user_id))
        return self._result("change_role_user", [(user_id,)])

    def revoke_all_sessions_by_email(self, email):
        self.calls.append(("revoke_all_sessions_by_email", email))
        return self._result("revoke_all_sessions_by_email", [(1,)])

    def resolve_notifications(self, source_id, source="local"):
        self.calls.append(("resolve_notifications", source_id, source))
        return self._result("resolve_notifications")

    def actions(self):
        """Mọi lời gọi tới CSDL, trừ việc nạp danh sách."""
        return [call for call in self.calls if call != "get_information_all_user"]


class HomePageTestCase(GuiTestCase):
    """Dựng trang chủ với người đang đăng nhập là admin@example.com (viết hoa khác đi để thử so khớp)."""

    def make_page(self, database=None, email="Admin@Example.com"):
        database = database or HomeDatabase()
        session = SimpleNamespace(email=email, permission="Admin") if email else None
        context = AppContext(app=None, database=database, scheduler=None, ui=None, get_session=lambda: session)
        page = home_window.HomePage(self.root, database, app_context=context)
        page.pack(fill="both", expand=True)
        dialogs = []
        # Không bật hộp thoại thật trong lúc kiểm thử
        page.show_info = lambda title, message: dialogs.append(("info", title, message))
        page.show_warning = lambda title, message: dialogs.append(("warning", title, message))
        page.show_error = lambda title, message: dialogs.append(("error", title, message))
        page.ask_ok_cancel = lambda title, message: True
        self.addCleanup(self._destroy, page)
        return page, database, dialogs

    def _destroy(self, page):
        page.destroy()
        self.settle(0.2)

    def load(self, page, expected_rows):
        page.get_info_all_user(silent=True)
        self.assertTrue(self.pump(lambda: len(page.treeview_account.get_children()) == expected_rows),
                        "không nạp được danh sách tài khoản")
        self.settle(0.2)

    def select(self, page, email):
        item = next(item for item, account in page._accounts.items() if account.email == email)
        page.treeview_account.selection_set(item)
        self.settle(0.2)
        self.assertEqual(page._selected.email, email)

    @staticmethod
    def emails(page):
        return [account.email for account in page.visible_accounts()]


class SearchFilterSortTests(HomePageTestCase):
    def test_first_show_loads_the_list_by_itself_and_only_once(self):
        """Mở trang lần đầu: danh sách tự nạp, không cần bấm "Làm mới". Quay lại trang thì không nạp lại."""
        page, database, dialogs = self.make_page()
        page.on_show()
        self.assertTrue(self.pump(lambda: len(page.treeview_account.get_children()) == 4),
                        "mở trang mà danh sách không tự nạp")
        page.on_show()
        self.settle(0.3)
        self.assertEqual(database.calls.count("get_information_all_user"), 1)
        self.assertEqual(dialogs, [], "tự nạp thì không bật hộp thoại nào")
        self.assert_no_tk_errors()

    def test_tiles_show_counts_and_filter_the_table(self):
        page, _database, _dialogs = self.make_page()
        self.load(page, 4)
        values = {key: tile.value_label.cget("text") for key, tile in page.tiles.items()}
        self.assertEqual(values, {"total": "4", "active": "2", "pending": "1", "locked": "1", "admins": "1"})

        page.tiles["locked"]._on_click()
        self.assertEqual(self.emails(page), ["anh@example.com"])
        self.assertEqual(page.status_filter.get(), STATUS_LOCKED)
        self.assertEqual(len(page.treeview_account.get_children()), 1)
        self.assertTrue(page.summary_label.cget("text").startswith("Hiển thị 1/4 tài khoản"))

        page.tiles["admins"]._on_click()
        self.assertEqual(self.emails(page), ["admin@example.com"])
        page.tiles["total"]._on_click()
        self.assertEqual(len(self.emails(page)), 4)
        self.assert_no_tk_errors()

    def test_search_ignores_case_and_vietnamese_marks(self):
        page, _database, _dialogs = self.make_page()
        self.load(page, 4)
        page.search_entry.insert(0, "dang thi anh")
        page._apply_filters()
        self.assertEqual(self.emails(page), ["anh@example.com"])
        # Mọi từ đều phải có mặt, không cần đúng thứ tự; tìm cả trong email và họ tên đầy đủ
        page.search_entry.delete(0, "end")
        page.search_entry.insert(0, "example BINH")
        page._apply_filters()
        self.assertEqual(self.emails(page), ["binh@example.com"])
        page.search_entry.delete(0, "end")
        page.search_entry.insert(0, "trần quản")
        page._apply_filters()
        self.assertEqual(self.emails(page), ["admin@example.com"])
        page.search_entry.delete(0, "end")
        page.search_entry.insert(0, "không có ai")
        page._apply_filters()
        self.assertEqual(self.emails(page), [])
        self.assertIn("Không có tài khoản nào khớp bộ lọc", page.summary_label.cget("text"))
        page._clear_search()
        self.assertEqual(len(self.emails(page)), 4)

    def test_status_and_role_filters_combine(self):
        page, _database, _dialogs = self.make_page()
        self.load(page, 4)
        page.set_filters(STATUS_PENDING, ALL_ROLES)
        self.assertEqual(self.emails(page), ["binh@example.com"])
        page.set_filters(ALL_STATUSES, "User")
        self.assertEqual(sorted(self.emails(page)), ["anh@example.com", "binh@example.com"])
        page.set_filters(STATUS_PENDING, "Admin")
        self.assertEqual(self.emails(page), [])
        page.set_filters(ALL_STATUSES, ALL_ROLES)
        self.assertEqual(len(self.emails(page)), 4)

    def test_sort_cycles_ascending_descending_original(self):
        page, _database, _dialogs = self.make_page()
        self.load(page, 4)
        original = self.emails(page)
        page.sort_by("Tài khoản")
        self.assertEqual(self.emails(page), sorted(original))
        self.assertTrue(page.treeview_account.heading("Tài khoản", "text").endswith("▲"))
        page.sort_by("Tài khoản")
        self.assertEqual(self.emails(page), sorted(original, reverse=True))
        self.assertTrue(page.treeview_account.heading("Tài khoản", "text").endswith("▼"))
        page.sort_by("Tài khoản")
        self.assertEqual(self.emails(page), original)
        self.assertEqual(page.treeview_account.heading("Tài khoản", "text"), "Tài khoản")

    def test_rows_without_a_value_stay_last_in_both_directions(self):
        page, _database, _dialogs = self.make_page()
        self.load(page, 4)
        # Chỉ admin có "Đăng nhập gần nhất": dù tăng hay giảm dần, các dòng trống vẫn nằm sau
        page.sort_by("Đăng nhập gần nhất")
        self.assertEqual(self.emails(page)[0], "admin@example.com")
        page.sort_by("Đăng nhập gần nhất")
        self.assertEqual(self.emails(page)[0], "admin@example.com")
        # Sắp theo tên: bỏ dấu, không phân biệt hoa/thường ("=CMD()" < "Đặng" < "Nguyễn" < "Quản")
        page.sort_by("Người dùng")
        self.assertEqual(self.emails(page),
                         ["khach@example.com", "anh@example.com", "binh@example.com", "admin@example.com"])

    def test_selection_survives_filtering_while_still_visible(self):
        page, _database, _dialogs = self.make_page()
        self.load(page, 4)
        self.select(page, "anh@example.com")
        page.sort_by("Tài khoản")
        self.settle(0.2)
        self.assertEqual(page._selected.email, "anh@example.com")
        # Lọc làm dòng đang chọn biến mất: bỏ chọn và khóa các nút thao tác
        page.set_filters(ALL_STATUSES, "Admin")
        self.settle(0.2)
        self.assertIsNone(page._selected)
        self.assertEqual(str(page.activate_account_button.cget("state")), "disabled")
        self.assert_no_tk_errors()


class ExportTests(HomePageTestCase):
    def test_visible_accounts_are_written_as_excel_safe_csv(self):
        page, _database, dialogs = self.make_page()
        self.load(page, 4)
        page.set_filters(ALL_STATUSES, "Guest")
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "tai_khoan.csv")
            self.assertEqual(page.export_accounts(path), path)
            with open(path, "rb") as stream:
                raw = stream.read()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), "cần BOM để Excel đọc đúng tiếng Việt")
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
        self.assertEqual(rows[0], ["Mã tài khoản", "Người dùng", "Tài khoản", "Trạng thái", "Quyền hạn",
                                   "Ngày kích hoạt", "Đăng nhập gần nhất", "Ngày tạo"])
        self.assertEqual(len(rows), 2, "chỉ xuất các dòng đang hiển thị sau khi lọc")
        self.assertEqual(rows[1][:5], ["U004", "'=CMD()", "khach@example.com", "Đã kích hoạt", "Guest"])
        self.assertEqual(rows[1][5], home_window.format_moment(datetime(2026, 1, 2, 3, 0)))
        self.assertTrue(any(kind == "info" and title == "Xuất CSV" for kind, title, _message in dialogs))

    def test_nothing_to_export(self):
        page, _database, dialogs = self.make_page()
        self.load(page, 4)
        page.set_filters(STATUS_PENDING, "Admin")
        self.assertIsNone(page.export_accounts(os.path.join(tempfile.gettempdir(), "khong_duoc_tao.csv")))
        self.assertEqual([kind for kind, _title, _message in dialogs], ["warning"])

    def test_write_error_is_reported(self):
        page, _database, dialogs = self.make_page()
        self.load(page, 4)
        with tempfile.TemporaryDirectory() as folder:
            missing = os.path.join(folder, "khong_co_thu_muc", "tai_khoan.csv")
            with self.assertLogs("gui.home_window", level="ERROR"):
                self.assertIsNone(page.export_accounts(missing))
        self.assertEqual([kind for kind, _title, _message in dialogs], ["error"])


class SelfProtectionTests(HomePageTestCase):
    def test_admin_cannot_lock_delete_demote_or_revoke_own_account(self):
        page, database, dialogs = self.make_page()
        self.load(page, 4)
        self.select(page, "admin@example.com")

        page.activate_account_user(activate=False)
        page.delete_account_user()
        page.optionmenu_privilege_user.set("User")
        page.change_role_user()
        page.revoke_sessions_user()
        self.settle(0.3)

        self.assertEqual(database.actions(), [], "không được gọi CSDL cho chính tài khoản đang đăng nhập")
        blocked = [message for kind, title, message in dialogs
                   if kind == "warning" and title == "Không thực hiện được"]
        self.assertEqual(len(blocked), 4)
        self.assertIn("khóa tài khoản", blocked[0])
        self.assertIn("xóa tài khoản", blocked[1])
        self.assertIn("hạ quyền", blocked[2])
        self.assertIn("thu hồi phiên", blocked[3])

    def test_linking_google_says_that_saved_sessions_stop_working(self):
        """Liên kết thành công làm tăng AuthVersion: phiên đang dùng hết hiệu lực, người dùng phải được báo."""
        page, _database, dialogs = self.make_page()
        self.load(page, 4)
        linked = {"success": True, "data": [("LINKED",)]}

        self.select(page, "admin@example.com")              # chính tài khoản đang đăng nhập
        page._show_database_result(linked, page._selected)
        self.select(page, "binh@example.com")               # tài khoản của người khác
        page._show_database_result(linked, page._selected)
        page._show_database_result({"success": True, "data": [("ALREADY_LINKED",)]}, page._selected)

        messages = [message for kind, title, message in dialogs if kind == "info" and title == "Liên kết Google"]
        self.assertEqual(len(messages), 3)
        self.assertIn("quay về màn hình đăng nhập", messages[0])
        self.assertIn("người dùng đó sẽ phải đăng nhập lại", messages[1])
        self.assertNotIn("đăng nhập lại", messages[2], "không liên kết mới thì phiên vẫn còn hiệu lực")

    def test_keeping_admin_role_for_oneself_is_allowed(self):
        page, database, _dialogs = self.make_page()
        self.load(page, 4)
        self.select(page, "admin@example.com")
        page.optionmenu_privilege_user.set("Admin")
        page.change_role_user()
        self.assertTrue(self.pump(
            lambda: ("change_role_user", "Admin", "admin@example.com", "U001") in database.calls))
        self.settle(0.3)

    def test_actions_that_end_ones_own_session_say_so_before_asking(self):
        """
        Đổi mật khẩu / đặt lại quyền của CHÍNH mình làm phiên đang dùng hết hiệu lực: phần mềm sẽ đưa quản trị
        viên về màn hình đăng nhập, nên hộp xác nhận phải báo trước. Với tài khoản khác thì không thêm gì.
        """
        page, database, _dialogs = self.make_page()
        self.load(page, 4)
        questions = []
        # Trả lời "Cancel": chỉ xem câu hỏi, không thao tác gì
        page.ask_ok_cancel = lambda title, message: bool(questions.append(message))

        self.select(page, "admin@example.com")
        page.optionmenu_privilege_user.set("Admin")
        page.change_role_user()
        page.change_password_user()
        self.assertEqual(len(questions), 2)
        for question in questions:
            self.assertIn("quay về màn hình đăng nhập", question)

        del questions[:]
        self.select(page, "binh@example.com")
        page.change_role_user()
        page.change_password_user()
        self.assertEqual(len(questions), 2)
        for question in questions:
            self.assertNotIn("màn hình đăng nhập", question)

        self.settle(0.2)
        self.assertFalse([call for call in database.calls
                          if isinstance(call, tuple) and call[0] in ("change_role_user", "update_password_user")])
        self.assert_no_tk_errors()

    def test_other_accounts_can_be_managed(self):
        page, database, dialogs = self.make_page()
        self.load(page, 4)
        self.select(page, "binh@example.com")
        page.revoke_sessions_user()
        self.assertTrue(self.pump(
            lambda: ("revoke_all_sessions_by_email", "binh@example.com") in database.calls))
        self.assertTrue(self.pump(lambda: any(kind == "info" for kind, _title, _message in dialogs)))
        self.settle(0.3)
        self.assertFalse(any(title == "Không thực hiện được" for _kind, title, _message in dialogs))
        self.assert_no_tk_errors()

    def test_activating_an_account_clears_the_pending_notice_of_every_admin(self):
        """Kích hoạt xong: thông báo "Tài khoản mới chờ kích hoạt" của các quản trị viên khác được coi là đã xử lý."""
        page, database, dialogs = self.make_page()
        self.load(page, 4)
        self.select(page, "binh@example.com")
        page.activate_account_user()
        self.assertTrue(self.pump(lambda: any(kind == "info" for kind, _title, _message in dialogs)))
        self.assertEqual(database.actions(), [("activate_user", "binh@example.com", True, "U002"),
                                              ("resolve_notifications", "account.pending.U002", "local")])
        self.settle(0.3)

    def test_locking_or_a_failed_activation_leaves_the_pending_notice_alone(self):
        page, database, dialogs = self.make_page()
        self.load(page, 4)
        self.select(page, "binh@example.com")
        page.activate_account_user(activate=False)
        self.assertTrue(self.pump(lambda: any(kind == "info" for kind, _title, _message in dialogs)))
        self.settle(0.3)
        database.failures["activate_user"] = "Không kích hoạt được"
        self.select(page, "binh@example.com")
        page.activate_account_user()
        self.assertTrue(self.pump(lambda: any(kind == "error" for kind, _title, _message in dialogs)))
        self.assertNotIn("resolve_notifications", [call[0] for call in database.actions()])
        self.settle(0.3)

    def test_failing_to_clear_the_notice_does_not_fail_the_activation(self):
        page, database, dialogs = self.make_page()
        database.failures["resolve_notifications"] = "CSDL chưa có bảng lưu thông báo"
        self.load(page, 4)
        self.select(page, "binh@example.com")
        page.activate_account_user()
        self.assertTrue(self.pump(lambda: any(kind == "info" for kind, _title, _message in dialogs)))
        self.assertEqual([kind for kind, _title, _message in dialogs], ["info"])
        self.settle(0.3)

    def test_buttons_are_released_when_the_reload_after_an_action_fails(self):
        """Thao tác xong nhưng lượt nạp lại danh sách lỗi: các nút không được kẹt ở trạng thái khóa."""
        page, database, dialogs = self.make_page()
        self.load(page, 4)
        self.select(page, "binh@example.com")
        self.assertEqual(page.activate_account_button.cget("state"), "normal")
        # Từ giờ máy chủ CSDL không trả lời được việc nạp danh sách
        database.get_information_all_user = lambda: {
            "success": False, "code": "LOI", "message": "Mất kết nối", "data": [],
            "columns": [], "records": [], "result_sets": []}
        page.revoke_sessions_user()
        self.assertTrue(self.pump(lambda: ("error", "Lỗi truy vấn") in [entry[:2] for entry in dialogs]))
        self.settle(0.3)
        self.assertEqual([kind for kind, _title, _message in dialogs], ["info", "error"])
        self.assertEqual(page._selected.email, "binh@example.com")
        for button in page._action_buttons():
            self.assertEqual(button.cget("state"), "normal")
        self.assert_no_tk_errors()

    def test_without_a_session_nothing_is_blocked(self):
        """Trang mở riêng để chạy thử (không có phiên đăng nhập): không có "chính mình" để chặn."""
        page, database, _dialogs = self.make_page(email=None)
        self.load(page, 4)
        self.select(page, "admin@example.com")
        page.activate_account_user(activate=False)
        self.assertTrue(self.pump(
            lambda: ("activate_user", "admin@example.com", False, "U001") in database.calls))
        self.settle(0.3)

    def test_unknown_role_is_rejected_before_the_database(self):
        page, database, dialogs = self.make_page()
        self.load(page, 4)
        self.select(page, "binh@example.com")
        page.optionmenu_privilege_user.set("SuperAdmin")
        page.change_role_user()
        self.settle(0.2)
        self.assertEqual(database.actions(), [])
        self.assertEqual([(kind, title) for kind, title, _message in dialogs],
                         [("error", "Thay đổi quyền hạn")])


class CreateAccountTests(HomePageTestCase):
    VALUES = {"email": "moi@example.com", "username": "Người mới", "password": "MatKhau#2026",
              "role": "Admin", "activate": True}

    def test_account_is_created_activated_and_granted_the_role(self):
        page, database, dialogs = self.make_page()
        self.load(page, 4)
        page.create_account(dict(self.VALUES))
        self.assertTrue(self.pump(lambda: len(page.treeview_account.get_children()) == 5),
                        "danh sách phải tự nạp lại sau khi tạo tài khoản")
        self.settle(0.3)
        self.assertEqual(database.actions(), [
            ("create_new_user", "Người mới", "moi@example.com"),
            ("activate_user", "moi@example.com", True, None),
            ("change_role_user", "Admin", "moi@example.com", None),
        ])
        self.assertEqual([(kind, title) for kind, title, _message in dialogs], [("info", "Tạo tài khoản")])
        self.assert_no_tk_errors()

    def test_plain_user_account_needs_no_extra_steps(self):
        page, database, _dialogs = self.make_page()
        self.load(page, 4)
        page.create_account({**self.VALUES, "role": "User", "activate": False})
        self.assertTrue(self.pump(lambda: len(page.treeview_account.get_children()) == 5))
        self.settle(0.3)
        self.assertEqual(database.actions(), [("create_new_user", "Người mới", "moi@example.com")])

    def test_partial_failure_is_reported_as_a_warning(self):
        database = HomeDatabase()
        database.failures["change_role_user"] = "Không đủ quyền"
        page, database, dialogs = self.make_page(database)
        self.load(page, 4)
        page.create_account(dict(self.VALUES))
        self.assertTrue(self.pump(lambda: bool(dialogs)))
        self.settle(0.3)
        kind, title, message = dialogs[0]
        self.assertEqual((kind, title), ("warning", "Tạo tài khoản"))
        self.assertIn("chưa cấp được quyền Admin", message)
        self.assertIn("Không đủ quyền", message)

    def test_failure_to_create_is_reported(self):
        database = HomeDatabase()
        database.failures["create_new_user"] = "Email đã được sử dụng."
        page, database, dialogs = self.make_page(database)
        self.load(page, 4)
        page.create_account(dict(self.VALUES))
        self.assertTrue(self.pump(lambda: bool(dialogs)))
        self.settle(0.3)
        self.assertEqual(dialogs, [("error", "Tạo tài khoản", "Email đã được sử dụng.")])
        self.assertEqual(database.actions(), [("create_new_user", "Người mới", "moi@example.com")])
        self.assertEqual(len(page.treeview_account.get_children()), 4)

    def test_late_result_closes_the_dialog_that_sent_it_not_a_newer_one(self):
        """Đóng hộp thoại lúc đang chờ rồi mở hộp thoại mới: kết quả về muộn không được đóng nhầm cái mới."""
        database = HomeDatabase()
        release = threading.Event()
        create = database.create_new_user

        def slow_create(username, email, password):
            release.wait(10)
            return create(username, email, password)

        database.create_new_user = slow_create
        page, database, dialogs = self.make_page(database)
        self.load(page, 4)
        page.open_create_account_dialog()
        first = page._create_dialog
        self.settle(0.3)
        page.create_account(dict(self.VALUES))       # hộp thoại thứ nhất gửi yêu cầu
        first.close()                                # ...rồi người dùng đóng nó trong lúc chờ
        page.open_create_account_dialog()            # ...và mở một hộp thoại mới để nhập tài khoản khác
        second = page._create_dialog
        self.addCleanup(second.close)
        self.settle(0.3)
        self.assertIsNot(second, first)

        release.set()
        self.assertTrue(self.pump(lambda: bool(dialogs)))
        self.settle(0.3)
        self.assertEqual([(kind, title) for kind, title, _message in dialogs], [("info", "Tạo tài khoản")])
        self.assertTrue(second.is_open, "hộp thoại mới đang nhập dở phải còn nguyên")
        self.assertIs(page._create_dialog, second)
        self.assertFalse(first.is_open)
        self.assert_no_tk_errors()

    def test_dialog_validates_the_form(self):
        page, _database, _dialogs = self.make_page()
        self.load(page, 4)
        page.open_create_account_dialog()
        dialog = page._create_dialog
        self.addCleanup(page._close_create_dialog)
        self.settle(0.3)

        def fill(email, username, password, confirm):
            for entry, value in ((dialog.ent_email, email), (dialog.ent_username, username),
                                 (dialog.ent_password, password), (dialog.ent_confirm, confirm)):
                entry.delete(0, "end")
                entry.insert(0, value)

        cases = (
            (("sai-email", "An", "Mk#12345", "Mk#12345"), "Email không hợp lệ."),
            (("an@example.com", "   ", "Mk#12345", "Mk#12345"), "Hãy nhập tên hiển thị."),
            (("an@example.com", "An", "", ""), "Hãy nhập mật khẩu."),
            (("an@example.com", "An", "Mk#12345", "Mk#khac"), "Hai lần nhập mật khẩu không khớp."),
            (("an@example.com", "An", "a" * 1025, "a" * 1025), "Mật khẩu vượt giới hạn độ dài của ứng dụng."),
            # 513 biểu tượng cảm xúc = 1026 đơn vị UTF-16: tầng CSDL đếm như vậy nên hộp thoại cũng phải từ chối
            (("an@example.com", "An", "\U0001F600" * 513, "\U0001F600" * 513),
             "Mật khẩu vượt giới hạn độ dài của ứng dụng."),
        )
        for values, expected in cases:
            with self.subTest(expected=expected):
                fill(*values)
                with self.assertRaises(ValueError) as caught:
                    dialog.collect()
                self.assertEqual(str(caught.exception), expected)

        fill("  an@example.com ", " An ", "Mk#12345", "Mk#12345")
        collected = dialog.collect()
        self.assertEqual((collected["email"], collected["username"], collected["password"]),
                         ("an@example.com", "An", "Mk#12345"))
        self.assertIn(collected["role"], ("Admin", "User", "Guest"))
        self.assertIsInstance(collected["activate"], bool)
        self.assert_no_tk_errors()
