"""
Kiểm thử các luồng phụ của màn hình đăng nhập: đăng ký, quên mật khẩu, đăng nhập Google thất bại.

Chạy thật cửa sổ đăng nhập với CSDL giả lập (không cần SQL Server, không gửi email, không mở trình duyệt).
Mỗi ca kiểm thử ở đây giữ lại một lỗi vận hành đã từng xảy ra để nó không quay lại.

Chạy:  python -m unittest tests.test_gui_login_flows
"""
import unittest
from unittest import mock

from tests.test_gui_smoke import FakeAuthDatabase, FakeSessionStore, GuiTestCase

PASSWORD = "mat-khau-dung"


def not_found():
    """Kết quả của MyDatabase.get_username() khi email chưa có tài khoản."""
    return {"success": False, "code": "NOT_FOUND", "message": "Không tìm thấy tài khoản.", "data": [],
            "columns": [], "records": [], "result_sets": []}


class FlowDatabase(FakeAuthDatabase):
    """CSDL giả lập có thêm phần đăng ký và đặt lại mật khẩu."""

    def __init__(self):
        super().__init__(PASSWORD)
        self.new_account_is_active = False      # procedure đăng ký của mẫu tạo tài khoản CHƯA kích hoạt

    def get_username(self, email):
        self.calls.append(("get_username", email))
        if email != "admin@example.com":
            return not_found()
        return self._ok([("Quản trị",)])

    def create_new_user(self, username, email, password):
        self.calls.append(("create_new_user", username, email))
        result = self._ok([("U900",)])
        result["records"] = [{"UserId": "U900", "Email": email, "IsActivate": self.new_account_is_active}]
        return result

    def send_notification(self, title, body="", **options):
        self.calls.append(("send_notification", title, body, options))
        return self._ok([(1,)])

    def update_otp_and_time_expired(self, otp, time_expired, email):
        self.calls.append(("update_otp", email))
        return self._ok([(1,)])

    def verify_and_consume_otp(self, email, otp):
        self.calls.append(("verify_otp", email, otp))
        result = self._ok()
        result.update(user_id="U001", auth_version=3)
        return result

    def update_password_user(self, email, password=None, *, user_id=None, expected_auth_version=None):
        self.calls.append(("update_password", email, user_id, expected_auth_version))
        return self._ok([(user_id,)])


class FakeEmailSender:
    """Thay InternalEmailSender: không gửi thư thật."""

    def __init__(self):
        self.sent = []

    @staticmethod
    def configuration_problem():
        return ""

    def send_email_for_password_reset(self, **details):
        self.sent.append(details)
        return True


class FailingOAuthService:
    """Dịch vụ đăng nhập Google giả lập: báo lỗi ngay, như khi người dùng đóng trình duyệt hoặc mất mạng."""

    def __init__(self, error):
        self.error = error

    def start_login(self, on_success, on_error, timeout_seconds):  # pylint: disable=unused-argument
        on_error(self.error)


class LoginFlowTestCase(GuiTestCase):
    """Mở cửa sổ đăng nhập với CSDL giả lập và gom mọi hộp thoại vào danh sách thay vì hiện lên màn hình."""

    def setUp(self):
        super().setUp()
        from gui import login_gui

        self.login_gui = login_gui
        self.warnings, self.infos = [], []
        for name, target in (("showwarning", self.warnings), ("showinfo", self.infos)):
            patcher = mock.patch.object(
                login_gui.messagebox, name,
                lambda title, message, _target=target, **_options: _target.append((title, message)))
            patcher.start()
            self.addCleanup(patcher.stop)
        self.database = FlowDatabase()
        self.sessions = []
        self.oauth_error = login_gui.GoogleAuthError("Bạn đã đóng cửa sổ đăng nhập Google.")
        self.window = login_gui.LoginWindow(
            self.root, self.sessions.append, lambda: None, software_name="Kiểm thử", auto_login=False,
            session_store=FakeSessionStore(), database_service=self.database,
            oauth_factories={"google": lambda: FailingOAuthService(self.oauth_error)})
        self.addCleanup(self.close_window)
        self.window.email_sender = FakeEmailSender()
        self.settle(0.4)

    def close_window(self):
        try:
            self.window.destroy()
        except Exception:  # pylint: disable=broad-except
            pass
        self.settle(0.3)

    def idle(self):
        """Chờ tới khi cửa sổ xử lý xong thao tác đang chạy."""
        self.assertTrue(self.pump(lambda: not self.window._busy))  # pylint: disable=protected-access

    @staticmethod
    def fill(entry, text):
        entry.delete(0, "end")
        entry.insert(0, text)


class RegistrationTests(LoginFlowTestCase):
    def register(self, password=PASSWORD):
        window = self.window
        if window.email_entry is None or not window.email_entry.winfo_exists():
            window.open_create_account_frame()
            self.settle(0.2)
        self.fill(window.email_entry, "moi@example.com")
        self.fill(window.username_entry, "Người mới")
        self.fill(window.password_entry, password)
        self.fill(window.password_confirm_entry, password)
        window.create_new_account()

    def test_new_account_is_told_to_wait_for_activation(self):
        """Tài khoản mới chưa kích hoạt: không được mời "Hãy đăng nhập" vì đăng nhập ngay sẽ bị từ chối."""
        self.register()
        self.assertTrue(self.pump(lambda: len(self.infos) == 1))
        message = self.infos[0][1]
        self.assertIn("moi@example.com", message)
        self.assertIn("kích hoạt", message)
        self.assertNotIn("Hãy đăng nhập", message)
        # Quản trị viên được báo ở chuông thông báo rằng có tài khoản đang chờ họ kích hoạt
        sent = [call for call in self.database.calls if call[0] == "send_notification"]
        self.assertEqual(len(sent), 1)
        self.assertIn("Người mới (moi@example.com)", sent[0][2])
        self.assertEqual((sent[0][3]["permission"], sent[0][3]["source_id"]), ("Admin", "account.pending.U900"))
        self.idle()

        # App nào sửa procedure để tài khoản mới dùng được ngay thì lời nhắn tự đổi theo
        self.database.new_account_is_active = True
        self.register()
        self.assertTrue(self.pump(lambda: len(self.infos) == 2))
        self.assertIn("Hãy đăng nhập", self.infos[1][1])
        self.assertEqual(len([call for call in self.database.calls if call[0] == "send_notification"]), 1,
                         "tài khoản dùng được ngay thì không có gì để quản trị viên phải làm")
        self.assertEqual(self.warnings, [])
        self.assert_no_tk_errors()

    def test_too_long_password_is_refused_on_the_form(self):
        self.register(password="a" * (self.login_gui.MAX_PASSWORD_LENGTH + 1))
        self.assertEqual(len(self.warnings), 1)
        self.assertIn("giới hạn độ dài", self.warnings[0][1])
        self.assertNotIn("create_new_user", [call[0] for call in self.database.calls])


class PasswordResetTests(LoginFlowTestCase):
    def setUp(self):
        super().setUp()
        self.window.open_forgot_password_frame()
        self.settle(0.2)

    def reset(self, password):
        window = self.window
        self.fill(window.email_account, "admin@example.com")
        self.fill(window.otp_reset, "Abc2345#")
        self.fill(window.new_password, password)
        self.fill(window.new_password_again, password)
        window.reset_password()

    def test_too_long_password_does_not_use_up_the_otp(self):
        """Mã OTP chỉ dùng được một lần: mật khẩu quá dài phải bị chặn TRƯỚC khi mã bị tiêu."""
        self.reset("a" * (self.login_gui.MAX_PASSWORD_LENGTH + 1))
        self.assertEqual(len(self.warnings), 1)
        self.assertIn("giới hạn độ dài", self.warnings[0][1])
        self.assertFalse(self.window._busy)  # pylint: disable=protected-access
        self.assertNotIn("verify_otp", [call[0] for call in self.database.calls])

        # Giới hạn tính theo đơn vị UTF-16 như cột NVARCHAR: một biểu tượng cảm xúc tính là 2
        limit = self.login_gui.MAX_PASSWORD_LENGTH
        self.assertFalse(self.login_gui.LoginWindow.password_too_long("a" * limit))
        self.assertTrue(self.login_gui.LoginWindow.password_too_long("😀" * (limit // 2) + "a"))

        # Mật khẩu hợp lệ thì đi tiếp: kiểm OTP rồi đổi mật khẩu đúng tài khoản, đúng phiên bản xác thực
        self.reset("Mat-khau-moi-1")
        self.assertTrue(self.pump(lambda: len(self.infos) == 1))
        self.assertIn(("verify_otp", "admin@example.com", "Abc2345#"), self.database.calls)
        self.assertIn(("update_password", "admin@example.com", "U001", 3), self.database.calls)
        self.assert_no_tk_errors()

    def test_unknown_email_is_explained_not_reported_as_a_failure(self):
        self.fill(self.window.email_account, "khong-co@example.com")
        with self.assertLogs("gui.login_gui", level="ERROR"):
            self.window.get_otp_for_reset_password()
            self.assertTrue(self.pump(lambda: len(self.warnings) == 1))
        message = self.warnings[0][1]
        self.assertIn("chưa được đăng ký", message)
        self.assertNotIn("Xảy ra lỗi", message)
        self.assertEqual(self.window.email_sender.sent, [])
        self.assertNotIn("update_otp", [call[0] for call in self.database.calls])

    def test_otp_is_sent_to_a_registered_email(self):
        self.fill(self.window.email_account, "admin@example.com")
        self.window.get_otp_for_reset_password()
        self.assertTrue(self.pump(lambda: len(self.infos) == 1))
        self.assertEqual(len(self.window.email_sender.sent), 1)
        sent = self.window.email_sender.sent[0]
        self.assertEqual((sent["to_email"], sent["name"]), ("admin@example.com", "Quản trị"))
        self.assertEqual(len(sent["OTP"]), self.login_gui.OTP_LENGTH)
        self.assertEqual(self.warnings, [])


class OAuthFailureTests(LoginFlowTestCase):
    def test_failed_google_login_does_not_leave_the_cancel_link_armed(self):
        """
        Đăng nhập Google báo lỗi xong, lần đăng nhập bằng mật khẩu kế tiếp không được phép bị hủy lặng lẽ
        khi người dùng bấm vào dòng trạng thái "Đang xác thực…".
        """
        window = self.window
        with self.assertLogs("gui.login_gui", level="ERROR"):
            window.login_with_google_click()
            self.assertTrue(self.pump(lambda: len(self.warnings) == 1))
        self.assertIn("đóng cửa sổ đăng nhập Google", self.warnings[0][1])
        self.idle()
        self.assertFalse(window._oauth_waiting)  # pylint: disable=protected-access

        self.fill(window.email_login, "admin@example.com")
        self.fill(window.passwd_entry, PASSWORD)
        window.check_login()
        window._cancel_oauth_wait()     # pylint: disable=protected-access  # người dùng bấm vào dòng trạng thái
        self.assertTrue(self.pump(lambda: len(self.sessions) == 1), "lần đăng nhập bằng mật khẩu phải chạy tới cùng")
        self.assertEqual(self.sessions[0].email, "admin@example.com")
        self.assert_no_tk_errors()


if __name__ == "__main__":
    unittest.main()
