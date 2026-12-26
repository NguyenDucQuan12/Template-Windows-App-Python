"""
Kiểm thử khung "Phiên đăng nhập" của trang chủ (gui/home_sessions.py) với CSDL GIẢ LẬP: liệt kê phiên đang
đăng nhập, lọc theo tài khoản đang chọn, lịch sử, đăng xuất từng thiết bị, tự nạp lại, và các trường hợp CSDL
chưa hỗ trợ / chưa có bảng ghi nhịp hoạt động.

Chạy:  python -m unittest tests.test_gui_home_sessions -v
(Cần màn hình: các cửa sổ sẽ hiện lên trong vài giây rồi tự đóng.)
"""
import threading
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import mock

# Nhập tests.test_gui_home trước: tệp đó (qua tests.test_gui_smoke) thêm src vào sys.path và giữ cửa sổ gốc dùng chung
from tests.test_gui_home import HomeDatabase, HomePageTestCase

# pylint: disable=wrong-import-position,wrong-import-order,protected-access
from core.context import AppContext
from gui import home_sessions, home_window
from gui.home_sessions import VIEW_ACTIVE, VIEW_HISTORY

NOW = datetime(2026, 12, 26, 3, 0, 0)


def record(session_id, user_id, name, email, machine, *, state="ACTIVE", seen_ago=None, current=False,
           kind="Remember", revoked=None):
    """Một dòng như MyDatabase.list_login_sessions() trả về. seen_ago: số giây từ lần ghi nhịp gần nhất."""
    created = NOW - timedelta(hours=session_id)
    return {"SessionId": session_id, "UserId": user_id, "UserName": name, "UserEmail": email,
            "DeviceInfo": f"{machine} | CONGTY\\{user_id.lower()} | Windows 11 | DucQuan (local, {kind}) | 10.0.0.{session_id}",
            "CreatedAt": created, "ExpiresAt": created + timedelta(days=30), "RevokedAt": revoked,
            "LastSeenAt": None if seen_ago is None else NOW - timedelta(seconds=seen_ago),
            "State": state, "IsCurrent": 1 if current else 0, "NowUtc": NOW}


class SessionsDatabase(HomeDatabase):
    """CSDL giả lập có phiên đăng nhập. Danh sách xếp sẵn theo thứ tự mới nhất trước, như CSDL thật."""

    def __init__(self):
        super().__init__()
        self.sessions = [
            record(1, "U004", "=CMD()", "khach@example.com", "LETAN-02", seen_ago=4000),
            record(2, "U001", "Quản trị", "admin@example.com", "QUANTRI-PC", seen_ago=3, current=True),
            record(3, "U004", "=CMD()", "khach@example.com", "KHO-LAPTOP", seen_ago=10, kind="Session"),
            record(4, "U001", "Quản trị", "admin@example.com", "NHA-RIENG"),
            record(5, "U004", "=CMD()", "khach@example.com", "LETAN-02", state="REVOKED",
                   revoked=NOW - timedelta(hours=1)),
            record(6, "U003", "Đặng Thị Ánh", "anh@example.com", "KETOAN-01", state="LOCKED"),
            record(7, "U001", "Quản trị", "admin@example.com", "QUANTRI-PC", state="EXPIRED"),
        ]
        self.activity_available = True
        self.list_calls = []
        self.gates = {}         # user_id -> threading.Event: lượt nạp của tài khoản đó chờ tới khi được mở

    def list_login_sessions(self, user_id=None, *, include_ended=True, limit=300, current_token=None):
        self.list_calls.append((user_id, include_ended, limit, current_token))
        gate = self.gates.get(user_id)
        if gate is not None:
            gate.wait(5)
        if "list_login_sessions" in self.failures:
            return self._result("list_login_sessions")
        rows = [dict(row) for row in self.sessions
                if (user_id is None or row["UserId"] == user_id) and (include_ended or row["State"] == "ACTIVE")]
        result = self._ok()
        result["records"] = rows[:limit]
        result["activity_available"] = self.activity_available
        return result

    def revoke_session_by_id(self, session_id, email):
        self.calls.append(("revoke_session_by_id", session_id, email))
        result = self._result("revoke_session_by_id", [(session_id,)])
        if result["success"]:
            for row in self.sessions:
                if row["SessionId"] == session_id:
                    row.update(State="REVOKED", RevokedAt=NOW)
        return result


class SessionsPanelTestCase(HomePageTestCase):
    """Trang chủ với người đang đăng nhập là admin@example.com, phiên có token "token-admin"."""

    def make_page(self, database=None, email="Admin@Example.com", token="token-admin"):
        database = database or SessionsDatabase()
        session = SimpleNamespace(email=email, permission="Admin", token=token) if email else None
        context = AppContext(app=None, database=database, scheduler=None, ui=None, get_session=lambda: session)
        page = home_window.HomePage(self.root, database, app_context=context)
        page.pack(fill="both", expand=True)
        dialogs = []
        page.show_info = lambda title, message: dialogs.append(("info", title, message))
        page.show_warning = lambda title, message: dialogs.append(("warning", title, message))
        page.show_error = lambda title, message: dialogs.append(("error", title, message))
        page.ask_ok_cancel = lambda title, message: dialogs.append(("ask", title, message)) or True
        self.addCleanup(self._destroy, page)
        return page, database, dialogs

    def show(self, page, expected_rows):
        """Mở trang như người dùng bấm vào "Trang chủ" và chờ bảng phiên nạp xong."""
        page.on_show()
        self.addCleanup(page.on_hide)
        self.wait_rows(page, expected_rows)

    def wait_rows(self, page, expected_rows):
        panel = page.sessions_panel
        self.assertTrue(self.pump(lambda: len(panel.table.get_children()) == expected_rows and panel._loading == 0),
                        f"bảng phiên có {len(panel.table.get_children())} dòng, cần {expected_rows}")
        self.settle(0.1)

    @staticmethod
    def ids(page):
        return [session.session_id for session in page.sessions_panel.visible_sessions()]

    @staticmethod
    def cell(page, session_id, column):
        return page.sessions_panel.table.set(str(session_id), column)

    def pick(self, page, session_id):
        page.sessions_panel.table.selection_set(str(session_id))
        self.settle(0.1)


class ListingTests(SessionsPanelTestCase):
    def test_first_show_lists_who_is_logged_in_and_where(self):
        page, database, dialogs = self.make_page()
        self.show(page, 4)

        # Đang mở phần mềm đứng trước; trong mỗi nhóm giữ thứ tự mới nhất trước của CSDL
        self.assertEqual(self.ids(page), [2, 3, 1, 4])
        self.assertEqual(database.list_calls[0], (None, False, home_sessions.SESSION_LIST_LIMIT, "token-admin"))
        self.assertEqual(self.cell(page, 3, "account"), "=CMD()")
        self.assertEqual(self.cell(page, 3, "machine"), "KHO-LAPTOP")
        self.assertEqual(self.cell(page, 3, "windows_user"), "CONGTY\\u004")
        self.assertEqual(self.cell(page, 3, "address"), "10.0.0.3")
        self.assertEqual(self.cell(page, 3, "method"), "Mật khẩu")
        self.assertEqual(self.cell(page, 1, "method"), "Mật khẩu (ghi nhớ)")
        self.assertEqual(self.cell(page, 3, "created"), home_window.format_moment(NOW - timedelta(hours=3)))
        self.assertEqual(self.cell(page, 2, "status"), "● Đang mở phần mềm (máy này)")
        self.assertEqual(self.cell(page, 3, "status"), "● Đang mở phần mềm")
        self.assertEqual(self.cell(page, 1, "status"), "Không mở phần mềm · 1 giờ trước")
        self.assertEqual(self.cell(page, 4, "status"), "Còn hiệu lực")

        status = page.sessions_panel.status_label.cget("text")
        self.assertIn("4 phiên đang đăng nhập", status)
        self.assertIn("2 đang mở phần mềm", status)
        self.assertIn("mọi tài khoản", page.sessions_panel.scope_label.cget("text"))
        self.assertEqual(str(page.sessions_panel.revoke_button.cget("state")), "disabled")
        self.assertEqual(dialogs, [])
        self.assert_no_tk_errors()

    def test_selecting_an_account_shows_only_its_sessions(self):
        page, database, _dialogs = self.make_page()
        self.show(page, 4)
        self.load(page, 4)

        self.select(page, "khach@example.com")
        self.assertTrue(self.pump(lambda: database.list_calls[-1][0] == "U004"),
                        "chọn tài khoản thì phải hỏi CSDL phiên của đúng tài khoản đó")
        self.wait_rows(page, 2)
        self.assertEqual(self.ids(page), [3, 1])
        self.assertIn("=CMD()", page.sessions_panel.scope_label.cget("text"))

        page.treeview_account.selection_remove(page.treeview_account.selection())
        self.assertTrue(self.pump(lambda: database.list_calls[-1][0] is None))
        self.wait_rows(page, 4)
        self.assertIn("mọi tài khoản", page.sessions_panel.scope_label.cget("text"))
        self.assert_no_tk_errors()

    def test_reselecting_the_same_account_does_not_query_again(self):
        """Nạp lại bảng tài khoản làm sự kiện chọn dòng phát lại: không được kéo theo một lượt truy vấn phiên."""
        page, database, _dialogs = self.make_page()
        self.show(page, 4)
        self.load(page, 4)
        self.select(page, "khach@example.com")
        self.wait_rows(page, 2)
        self.settle(0.4)
        calls = len(database.list_calls)
        page.on_treeview_select()
        page.on_treeview_select()
        self.settle(0.5)
        self.assertEqual(len(database.list_calls), calls)

    def test_history_lists_ended_sessions_too(self):
        page, database, _dialogs = self.make_page()
        self.show(page, 4)
        page.sessions_panel.view_switch.set(VIEW_HISTORY)
        page.sessions_panel._on_view_changed(VIEW_HISTORY)
        self.wait_rows(page, 7)

        self.assertEqual(self.ids(page), [1, 2, 3, 4, 5, 6, 7], "lịch sử giữ thứ tự mới nhất trước của CSDL")
        self.assertTrue(database.list_calls[-1][1], "lịch sử phải hỏi cả phiên đã kết thúc")
        table = page.sessions_panel.table
        self.assertEqual(table.item("5", "tags"), ("ended",))
        self.assertEqual(table.item("1", "tags"), "")
        self.assertEqual(self.cell(page, 5, "status"),
                         "Đã đăng xuất lúc " + home_window.format_moment(NOW - timedelta(hours=1)))
        self.assertEqual(self.cell(page, 6, "status"), "Tài khoản bị khóa")
        self.assertTrue(self.cell(page, 7, "status").startswith("Hết hạn lúc "))
        self.assertIn("7 lần đăng nhập", page.sessions_panel.status_label.cget("text"))

        page.sessions_panel.view_switch.set(VIEW_ACTIVE)
        page.sessions_panel._on_view_changed(VIEW_ACTIVE)
        self.wait_rows(page, 4)
        self.assert_no_tk_errors()

    def test_session_of_an_old_version_without_machine_name(self):
        database = SessionsDatabase()
        database.sessions = [dict(record(1, "U001", "Quản trị", "admin@example.com", "X"),
                                  DeviceInfo="Quan Desktop (local, Remember)")]
        page, _database, _dialogs = self.make_page(database)
        self.show(page, 1)
        self.assertEqual(self.cell(page, 1, "machine"), "(không rõ)")
        self.assertEqual(self.cell(page, 1, "address"), "")
        self.assertEqual(self.cell(page, 1, "method"), "Mật khẩu (ghi nhớ)")

    def test_missing_activity_table_is_explained(self):
        """CSDL chưa chạy script 07: vẫn xem được phiên; dòng tóm tắt chỉ cách bật phần "đang mở phần mềm"."""
        database = SessionsDatabase()
        database.activity_available = False
        for row in database.sessions:
            row["LastSeenAt"] = None
        page, _database, _dialogs = self.make_page(database)
        self.show(page, 4)
        status = page.sessions_panel.status_label.cget("text")
        self.assertIn("07_table_auth_session_activity.sql", status)
        self.assertNotIn("đang mở phần mềm ·", status)
        self.assertEqual(self.cell(page, 1, "status"), "Còn hiệu lực")
        self.assertEqual(self.cell(page, 2, "status"), "Còn hiệu lực (máy này)")

    def test_empty_list(self):
        database = SessionsDatabase()
        database.sessions = []
        page, _database, _dialogs = self.make_page(database)
        page.on_show()
        self.addCleanup(page.on_hide)
        self.assertTrue(self.pump(lambda: "Không có phiên nào" in page.sessions_panel.status_label.cget("text")))
        self.assertEqual(self.ids(page), [])

    def test_page_without_a_session_still_lists(self):
        """Trang chạy riêng (không có người đăng nhập): không có token để đánh dấu "máy này", vẫn liệt kê được."""
        page, database, _dialogs = self.make_page(email=None)
        self.show(page, 4)
        self.assertIsNone(database.list_calls[0][3])

    def test_database_without_session_listing_is_tolerated(self):
        """Dịch vụ CSDL cũ / giả lập không có list_login_sessions: trang chủ vẫn chạy, khung báo không hỗ trợ."""
        page, _database, dialogs = self.make_page(HomeDatabase())
        page.on_show()
        self.addCleanup(page.on_hide)
        self.load(page, 4)
        self.select(page, "khach@example.com")
        page.get_info_all_user()
        self.settle(0.6)
        panel = page.sessions_panel
        self.assertFalse(panel.supported)
        self.assertIn("không hỗ trợ", panel.status_label.cget("text"))
        self.assertIsNone(panel._auto_job, "không có gì để nạp thì không hẹn giờ tự nạp")
        self.assertEqual([item for item in dialogs if item[0] != "info"], [])
        self.assert_no_tk_errors()

    def test_narrow_table_hides_the_optional_columns(self):
        page, _database, _dialogs = self.make_page()
        self.show(page, 4)
        panel = page.sessions_panel
        all_columns = [column[0] for column in home_sessions._COLUMNS]
        for width, expected in ((4000, all_columns),
                                (60, [name for name in all_columns if name not in ("method", "address")])):
            with self.subTest(width=width):
                with mock.patch.object(panel.table, "winfo_width", return_value=width):
                    panel._fit_columns()
                self.assertEqual(list(panel.table.cget("displaycolumns")), expected)
                if width == 4000:
                    self.assertEqual(sum(int(panel.table.column(name, "width")) for name in expected) // 10, 399,
                                     "các cột phải chia hết bề ngang của bảng")


class LoadingTests(SessionsPanelTestCase):
    def test_refresh_button_of_the_page_reloads_sessions_too(self):
        page, database, _dialogs = self.make_page()
        self.show(page, 4)
        self.load(page, 4)
        calls = len(database.list_calls)
        page.refresh_button.invoke()
        self.assertTrue(self.pump(lambda: len(database.list_calls) == calls + 1))
        self.settle(0.3)
        self.assertEqual(len(database.list_calls), calls + 1)

    def test_silent_first_load_asks_the_database_once(self):
        """Mở trang lần đầu: on_show nạp phiên một lần, không nạp thêm lần nữa vì bảng tài khoản cũng vừa nạp."""
        page, database, _dialogs = self.make_page()
        self.show(page, 4)
        self.assertTrue(self.pump(lambda: len(page.treeview_account.get_children()) == 4))
        self.settle(0.4)
        self.assertEqual(len(database.list_calls), 1)

    def test_selection_and_buttons_survive_a_reload(self):
        page, _database, _dialogs = self.make_page()
        self.show(page, 4)
        self.pick(page, 3)
        self.assertEqual(str(page.sessions_panel.revoke_button.cget("state")), "normal")
        page.sessions_panel.reload()
        self.settle(0.5)
        self.assertEqual(page.sessions_panel.selected_session().session_id, 3)
        self.assertEqual(str(page.sessions_panel.revoke_button.cget("state")), "normal")
        self.assertEqual(str(page.sessions_panel.refresh_button.cget("state")), "normal")

    def test_late_answer_for_a_previous_account_is_dropped(self):
        """Chọn tài khoản A rồi B thật nhanh: câu trả lời (về muộn) của A không được đè lên bảng của B."""
        database = SessionsDatabase()
        page, _database, _dialogs = self.make_page(database)
        self.show(page, 4)
        self.load(page, 4)
        panel = page.sessions_panel
        gate = database.gates["U001"] = threading.Event()
        self.addCleanup(gate.set)

        panel.set_account(SimpleNamespace(user_id="U001", username="Quản trị", email="admin@example.com"))
        panel.reload()                              # không chờ debounce: lượt của U001 bắt đầu và bị giữ lại
        self.assertTrue(self.pump(lambda: database.list_calls[-1][0] == "U001"))
        panel.set_account(SimpleNamespace(user_id="U004", username="=CMD()", email="khach@example.com"))
        self.assertTrue(self.pump(lambda: database.list_calls[-1][0] == "U004"))
        self.wait_rows_of(page, {"U004"})
        gate.set()                                  # câu trả lời của U001 về sau cùng
        self.settle(0.5)
        self.assertEqual({session.user_id for session in panel.visible_sessions()}, {"U004"})
        self.assertEqual(panel._loading, 0)
        self.assertEqual(str(panel.refresh_button.cget("state")), "normal")
        self.assert_no_tk_errors()

    def wait_rows_of(self, page, user_ids):
        panel = page.sessions_panel
        self.assertTrue(self.pump(
            lambda: panel.visible_sessions() and {session.user_id for session in panel.visible_sessions()} == user_ids))

    def test_failed_load_keeps_the_old_rows_and_says_so(self):
        page, database, dialogs = self.make_page()
        self.show(page, 4)
        database.failures["list_login_sessions"] = "Database quá thời gian xử lý."
        page.sessions_panel.reload()
        self.assertTrue(self.pump(lambda: "Không nạp được" in page.sessions_panel.status_label.cget("text")))
        self.assertIn("Database quá thời gian xử lý.", page.sessions_panel.status_label.cget("text"))
        self.assertEqual(len(self.ids(page)), 4, "lỗi nạp lại không được xóa dữ liệu đang xem")
        self.assertEqual(dialogs, [], "tự nạp lỗi thì chỉ ghi ở dòng trạng thái, không bật hộp thoại")

        database.failures.clear()
        page.sessions_panel.reload()
        self.assertTrue(self.pump(lambda: "4 phiên" in page.sessions_panel.status_label.cget("text")))

    def test_exception_in_the_database_layer_is_reported_in_the_status_line(self):
        page, database, dialogs = self.make_page()
        self.show(page, 4)
        database.list_login_sessions = mock.Mock(side_effect=RuntimeError("hỏng"))
        with self.assertLogs(level="ERROR"):
            page.sessions_panel.reload()
            self.assertTrue(self.pump(lambda: "Không nạp được" in page.sessions_panel.status_label.cget("text")))
        self.assertEqual(dialogs, [])
        self.assertEqual(page.sessions_panel._loading, 0)


class AutoRefreshTests(SessionsPanelTestCase):
    def make_recorded(self):
        """Trang mà mọi lời hẹn giờ later() của khung phiên được ghi lại thay vì chạy thật."""
        page, database, dialogs = self.make_page()
        delays = []
        real_later = page.later

        def later(delay, func, *args):
            if getattr(func, "__name__", "") == "_auto_refresh_tick":
                delays.append(delay)
                return f"job{len(delays)}"
            return real_later(delay, func, *args)

        page.later = later
        real_cancel = page.cancel_later
        page.cancel_later = lambda job: None if str(job or "").startswith("job") else real_cancel(job)
        return page, database, dialogs, delays

    def test_refreshes_only_while_the_page_is_shown(self):
        page, database, _dialogs, delays = self.make_recorded()
        panel = page.sessions_panel
        self.assertEqual(delays, [], "trang chưa hiện thì chưa hẹn giờ")
        self.show(page, 4)
        self.assertEqual(delays, [home_sessions.SESSION_LIST_REFRESH_SECONDS * 1000])

        calls = len(database.list_calls)
        panel._auto_refresh_tick()                  # tới giờ: nạp lại và hẹn lượt sau
        self.assertTrue(self.pump(lambda: len(database.list_calls) == calls + 1))
        self.assertEqual(len(delays), 2)

        page.on_hide()                              # sang trang khác: lượt đã hẹn không nạp, không hẹn tiếp
        self.assertIsNone(panel._auto_job)
        panel._auto_refresh_tick()
        self.settle(0.3)
        self.assertEqual(len(database.list_calls), calls + 1)
        self.assertEqual(len(delays), 2)

    def test_hidden_window_is_not_refreshed(self):
        """Cửa sổ đang ẩn ở khay hệ thống: không ai nhìn bảng nên không hỏi CSDL, nhưng vẫn giữ lịch hẹn."""
        page, database, _dialogs, delays = self.make_recorded()
        self.show(page, 4)
        calls = len(database.list_calls)
        with mock.patch.object(page.sessions_panel, "winfo_viewable", return_value=False):
            page.sessions_panel._auto_refresh_tick()
        self.settle(0.3)
        self.assertEqual(len(database.list_calls), calls)
        self.assertEqual(len(delays), 2)

    def test_no_second_request_while_one_is_running(self):
        page, database, _dialogs, _delays = self.make_recorded()
        self.show(page, 4)
        gate = database.gates[None] = threading.Event()
        self.addCleanup(gate.set)
        page.sessions_panel.reload()
        self.assertTrue(self.pump(lambda: page.sessions_panel._loading == 1))
        calls = len(database.list_calls)
        page.sessions_panel._auto_refresh_tick()
        self.settle(0.2)
        self.assertEqual(len(database.list_calls), calls, "lượt trước chưa xong thì không xếp thêm lượt tự nạp")
        gate.set()
        self.assertTrue(self.pump(lambda: page.sessions_panel._loading == 0))

    def test_failures_slow_the_refresh_down(self):
        """Mất kết nối CSDL: mỗi lượt lỗi ghi vài dòng log, nên các lượt tự nạp phải thưa dần rồi dừng ở mức trần."""
        page, database, _dialogs, delays = self.make_recorded()
        self.show(page, 4)
        panel = page.sessions_panel
        base = home_sessions.SESSION_LIST_REFRESH_SECONDS * 1000
        database.failures["list_login_sessions"] = "Không kết nối được database."
        for expected in (2, 4, 8, 16, 16):
            failures = panel._failures
            panel.reload()
            self.assertTrue(self.pump(lambda: panel._failures == failures + 1 and panel._loading == 0))
            panel._schedule_auto_refresh()
            self.assertEqual(delays[-1], base * expected)

        database.failures.clear()
        panel.reload()
        self.assertTrue(self.pump(lambda: panel._failures == 0))
        panel._schedule_auto_refresh()
        self.assertEqual(delays[-1], base)

    def test_real_timer_fires(self):
        """Không thay later(): lịch hẹn thật chạy được và dừng khi trang bị ẩn."""
        with mock.patch.object(home_sessions, "SESSION_LIST_REFRESH_SECONDS", 1):
            page, database, _dialogs = self.make_page()
            self.show(page, 4)
            self.assertTrue(self.pump(lambda: len(database.list_calls) >= 3, timeout=6),
                            "bảng phiên không tự nạp lại")
            page.on_hide()
            calls = len(database.list_calls)
            self.settle(1.6)
            self.assertEqual(len(database.list_calls), calls)
        self.assert_no_tk_errors()


class RevokeDeviceTests(SessionsPanelTestCase):
    def test_selected_device_is_logged_out(self):
        page, database, dialogs = self.make_page()
        self.show(page, 4)
        self.pick(page, 3)
        page.sessions_panel.revoke_button.invoke()
        self.assertTrue(self.pump(lambda: any(kind == "info" for kind, _title, _message in dialogs)))
        self.wait_rows(page, 3)

        self.assertEqual(database.actions(), [("revoke_session_by_id", 3, "khach@example.com")])
        question = next(message for kind, _title, message in dialogs if kind == "ask")
        self.assertIn("=CMD()", question)
        self.assertIn("KHO-LAPTOP", question)
        self.assertIn(f"{home_sessions.SESSION_CHECK_SECONDS} giây", question)
        self.assertEqual(self.ids(page), [2, 1, 4], "phiên vừa thu hồi rời khỏi danh sách đang đăng nhập")
        self.assertEqual(str(page.sessions_panel.revoke_button.cget("state")), "disabled")
        self.assert_no_tk_errors()

    def test_own_other_device_can_be_logged_out(self):
        """Quản trị viên đăng xuất được CHÍNH MÌNH ở một máy khác (quên đăng xuất ở máy cũ)."""
        page, database, _dialogs = self.make_page()
        self.show(page, 4)
        self.pick(page, 4)
        page.sessions_panel.revoke_selected()
        self.assertTrue(self.pump(lambda: database.actions()))
        self.assertEqual(database.actions(), [("revoke_session_by_id", 4, "admin@example.com")])

    def test_session_in_use_on_this_computer_is_refused(self):
        page, database, dialogs = self.make_page()
        self.show(page, 4)
        self.pick(page, 2)
        page.sessions_panel.revoke_selected()
        self.settle(0.3)
        self.assertEqual(database.actions(), [])
        self.assertEqual([(kind, title) for kind, title, _message in dialogs],
                         [("warning", "Không thực hiện được")])
        self.assertIn("nút Đăng xuất", dialogs[0][2])

    def test_nothing_selected_or_ended_session(self):
        page, database, dialogs = self.make_page()
        self.show(page, 4)
        page.sessions_panel.revoke_selected()
        self.assertEqual(dialogs[-1][:2], ("warning", "Chưa chọn phiên"))

        page.sessions_panel.view_switch.set(VIEW_HISTORY)
        page.sessions_panel._on_view_changed(VIEW_HISTORY)
        self.wait_rows(page, 7)
        self.pick(page, 5)
        self.assertEqual(str(page.sessions_panel.revoke_button.cget("state")), "disabled",
                         "phiên đã kết thúc thì nút đăng xuất phải khóa")
        page.sessions_panel.revoke_selected()
        self.assertEqual(dialogs[-1][:2], ("info", "Phiên đã kết thúc"))
        self.settle(0.2)
        self.assertEqual(database.actions(), [])

    def test_declined_confirmation_does_nothing(self):
        page, database, dialogs = self.make_page()
        page.ask_ok_cancel = lambda title, message: False
        self.show(page, 4)
        self.pick(page, 3)
        page.sessions_panel.revoke_selected()
        self.settle(0.3)
        self.assertEqual(database.actions(), [])
        self.assertEqual(dialogs, [])
        self.assertEqual(str(page.sessions_panel.revoke_button.cget("state")), "normal")

    def test_failure_is_reported_and_the_button_comes_back(self):
        page, database, dialogs = self.make_page()
        self.show(page, 4)
        database.failures["revoke_session_by_id"] = "Database đang bận; thử lại sau"
        self.pick(page, 3)
        page.sessions_panel.revoke_selected()
        self.assertTrue(self.pump(lambda: any(kind == "error" for kind, _title, _message in dialogs)))
        self.assertIn("Database đang bận", next(m for kind, _t, m in dialogs if kind == "error"))
        self.settle(0.5)
        self.assertEqual(self.ids(page), [2, 3, 1, 4])
        self.assertEqual(str(page.sessions_panel.revoke_button.cget("state")), "normal")

    def test_exception_is_reported_and_the_button_comes_back(self):
        page, database, dialogs = self.make_page()
        self.show(page, 4)
        database.revoke_session_by_id = mock.Mock(side_effect=RuntimeError("mất kết nối"))
        self.pick(page, 3)
        with self.assertLogs(level="ERROR"):
            page.sessions_panel.revoke_selected()
            self.assertTrue(self.pump(lambda: any(kind == "error" for kind, _title, _message in dialogs)))
        self.settle(0.2)
        self.assertEqual(str(page.sessions_panel.revoke_button.cget("state")), "normal")

    def test_logout_everywhere_reloads_the_sessions_and_warns_about_running_software(self):
        """Nút "Đăng xuất mọi thiết bị" có sẵn: lời hỏi nói rõ phần mềm đang mở sẽ bị đưa ra, xong thì bảng phiên nạp lại."""
        page, database, dialogs = self.make_page()
        self.show(page, 4)
        self.load(page, 4)
        self.select(page, "khach@example.com")
        self.wait_rows(page, 2)
        calls = len(database.list_calls)
        page.revoke_sessions_user()
        self.assertTrue(self.pump(lambda: ("revoke_all_sessions_by_email", "khach@example.com") in database.calls))
        self.assertTrue(self.pump(lambda: len(database.list_calls) > calls), "bảng phiên phải nạp lại sau khi thu hồi")
        question = next(message for kind, title, message in dialogs if kind == "ask")
        self.assertIn("màn hình đăng nhập", question)
        self.assertIn(f"{home_window.SESSION_CHECK_SECONDS} giây", question)
        self.settle(0.3)
        self.assert_no_tk_errors()
