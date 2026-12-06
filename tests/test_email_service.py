"""
Kiểm thử dịch vụ gửi email với một máy chủ SMTP giả chạy ngay trong tiến trình kiểm thử
(không cần mạng, không gửi thư thật).

Chạy:  python -m unittest tests.test_email_service -v
"""
import base64
import email
import email.policy
import json
import logging
import os
import socketserver
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
from services import email_service
from services.email_service import EmailSettings, InternalEmailSender
from utils.secret_box import ENV_SECRET_PURPOSE, protect_text


def setUpModule():  # pylint: disable=invalid-name
    """Các ca kiểm thử cố ý tạo lỗi gửi thư: không để chúng in đầy màn hình."""
    logging.disable(logging.CRITICAL)


def tearDownModule():  # pylint: disable=invalid-name
    logging.disable(logging.NOTSET)


class FakeSmtpServer:
    """Máy chủ SMTP tối giản: ghi lại thư nhận được, có thể giả lập các tình huống lỗi."""

    def __init__(self, *, credentials=None, advertise_starttls=False, reject=(), drop_first=0,
                 data_reply="250 2.0.0 OK"):
        self.credentials = credentials          # (tên, mật khẩu) được chấp nhận; None = không quảng bá AUTH
        self.advertise_starttls = advertise_starttls
        self.reject = set(reject)               # Địa chỉ người nhận bị từ chối (550)
        self.drop_first = drop_first            # Số kết nối đầu tiên bị đóng ngay (lỗi tạm thời)
        self.data_reply = data_reply
        self.connections = 0
        self.auth_attempts = []
        self.messages = []                      # [{"from": ..., "to": [...], "data": bytes}]
        self._lock = threading.Lock()
        owner = self

        class Handler(socketserver.StreamRequestHandler):
            def reply(self, text):
                self.wfile.write((text + "\r\n").encode("utf-8"))

            def handle(self):  # pylint: disable=too-many-branches
                with owner._lock:  # pylint: disable=protected-access
                    owner.connections += 1
                    number = owner.connections
                if number <= owner.drop_first:
                    return
                self.reply("220 fake.local ESMTP")
                sender, recipients = None, []
                while True:
                    line = self.rfile.readline()
                    if not line:
                        return
                    command = line.decode("utf-8", "replace").rstrip("\r\n")
                    upper = command.upper()
                    if upper.startswith("EHLO"):
                        features = ["fake.local", "SIZE 52428800"]
                        if owner.credentials is not None:
                            features.append("AUTH PLAIN")
                        if owner.advertise_starttls:
                            features.append("STARTTLS")
                        for feature in features[:-1]:
                            self.reply("250-" + feature)
                        self.reply("250 " + features[-1])
                    elif upper.startswith("HELO"):
                        self.reply("250 fake.local")
                    elif upper.startswith("AUTH PLAIN"):
                        decoded = base64.b64decode(command.split(" ", 2)[2]).decode("utf-8").split("\x00")
                        owner.auth_attempts.append(decoded[1])
                        if owner.credentials == (decoded[1], decoded[2]):
                            self.reply("235 2.7.0 Authentication successful")
                        else:
                            self.reply("535 5.7.8 Username and Password not accepted")
                    elif upper.startswith("MAIL FROM:"):
                        sender = command[10:].split(" ")[0].strip("<>")
                        self.reply("250 2.1.0 OK")
                    elif upper.startswith("RCPT TO:"):
                        address = command[8:].split(" ")[0].strip("<>")
                        if address in owner.reject:
                            self.reply("550 5.1.1 User unknown")
                        else:
                            recipients.append(address)
                            self.reply("250 2.1.5 OK")
                    elif upper == "DATA":
                        self.reply("354 End data with <CR><LF>.<CR><LF>")
                        chunks = []
                        while True:
                            data_line = self.rfile.readline()
                            if not data_line or data_line == b".\r\n":
                                break
                            chunks.append(data_line[1:] if data_line.startswith(b"..") else data_line)
                        if owner.data_reply.startswith("250"):
                            owner.messages.append({"from": sender, "to": list(recipients),
                                                   "data": b"".join(chunks)})
                        self.reply(owner.data_reply)
                    elif upper in ("RSET", "NOOP"):
                        self.reply("250 OK")
                    elif upper == "QUIT":
                        self.reply("221 Bye")
                        return
                    else:
                        self.reply("502 Command not implemented")

        self._server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.port = self._server.server_address[1]
        threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.02},
                         daemon=True, name="FakeSmtp").start()

    def close(self):
        self._server.shutdown()
        self._server.server_close()

    def parsed(self, index=0):
        """Thư thứ `index` đã nhận, ở dạng email.message.EmailMessage."""
        return email.message_from_bytes(self.messages[index]["data"], policy=email.policy.default)


def settings_for(server, **overrides) -> EmailSettings:
    values = {"service": "internal", "sender": "noreply@example.com", "host": "127.0.0.1",
              "port": server.port, "security": "auto", "timeout": 5}
    values.update(overrides)
    return EmailSettings(**values)


class EmailSettingsTests(unittest.TestCase):
    def test_not_configured_reports_what_is_missing(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = EmailSettings.load(environ={}, config_path=os.path.join(folder, "email.json"))
        problem = settings.problem()
        self.assertIn("EMAIL_SENDER", problem)
        self.assertIn("SMTP_HOST", problem)

    def test_service_presets_and_security(self):
        gmail = EmailSettings.load(environ={"EMAIL_SERVICES": "Gmail", "EMAIL_SENDER": "a@gmail.com",
                                            "PASSWORD_EMAIL_SENDER": "abcd efgh ijkl mnop"},
                                   config_path="khong-co-tep.json")
        self.assertIsNone(gmail.problem())
        self.assertEqual((gmail.host, gmail.port), ("smtp.gmail.com", 587))
        self.assertEqual(gmail.effective_security(), "starttls")
        self.assertEqual(gmail.password, "abcdefghijklmnop")        # bỏ dấu cách của mật khẩu ứng dụng
        self.assertNotIn("abcdefghijklmnop", repr(gmail))            # mật khẩu không lộ qua repr
        self.assertNotIn("abcdefghijklmnop", gmail.describe())

        ssl_port = EmailSettings.load(environ={"EMAIL_SERVICES": "internal", "EMAIL_SENDER": "a@corp.vn",
                                               "SMTP_HOST": "mail.corp.vn", "SMTP_PORT": "465"},
                                      config_path="khong-co-tep.json")
        self.assertEqual(ssl_port.effective_security(), "ssl")

        without_password = EmailSettings.load(environ={"EMAIL_SERVICES": "outlook",
                                                       "EMAIL_SENDER": "a@corp.vn"},
                                              config_path="khong-co-tep.json")
        self.assertIn("PASSWORD_EMAIL_SENDER", without_password.problem())

    def test_invalid_values_are_reported_not_raised(self):
        for environ in ({"EMAIL_SERVICES": "yahoo", "EMAIL_SENDER": "a@b.vn", "SMTP_HOST": "h"},
                        {"EMAIL_SENDER": "a@b.vn", "SMTP_HOST": "h", "SMTP_PORT": "abc"},
                        {"EMAIL_SENDER": "a@b.vn", "SMTP_HOST": "h", "SMTP_SECURITY": "tls13"},
                        {"EMAIL_SENDER": "khong-phai-email", "SMTP_HOST": "h"}):
            settings = EmailSettings.load(environ=environ, config_path="khong-co-tep.json")
            self.assertIsNotNone(settings.problem(), environ)

    def test_protected_password_in_environment(self):
        protected = protect_text("mat-khau-mail", ENV_SECRET_PURPOSE)
        self.assertTrue(protected.startswith("dpapi:"))
        settings = EmailSettings.load(environ={"EMAIL_SERVICES": "gmail", "EMAIL_SENDER": "a@gmail.com",
                                               "PASSWORD_EMAIL_SENDER": protected},
                                      config_path="khong-co-tep.json")
        self.assertEqual(settings.password, "mat-khau-mail")

    def test_config_file_password_is_encrypted_in_place(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "email.json")
            with open(path, "w", encoding="utf-8") as stream:
                json.dump({"service": "internal", "sender": "noreply@corp.vn", "host": "mail.corp.vn",
                           "port": 587, "password": "bi-mat-mail"}, stream)
            settings = EmailSettings.load(environ={}, config_path=path)
            self.assertEqual(settings.password, "bi-mat-mail")
            self.assertIsNone(settings.problem())
            with open(path, encoding="utf-8") as stream:
                raw = stream.read()
            self.assertNotIn("bi-mat-mail", raw)
            self.assertIn("dpapi:", raw)
            # Lần đọc sau vẫn ra đúng mật khẩu; biến môi trường ghi đè tệp
            again = EmailSettings.load(environ={"SMTP_PORT": "2525"}, config_path=path)
            self.assertEqual((again.password, again.port), ("bi-mat-mail", 2525))


class EmailDeliveryTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(email_service, "RETRY_DELAYS_SECONDS", (0, 0))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.servers = []

    def tearDown(self):
        for server in self.servers:
            server.close()

    def start_server(self, **options) -> FakeSmtpServer:
        server = FakeSmtpServer(**options)
        self.servers.append(server)
        return server

    def test_unconfigured_sender_fails_immediately_without_network(self):
        sender = InternalEmailSender(settings=EmailSettings())
        self.assertFalse(sender.is_configured)
        started = time.perf_counter()
        result = sender.deliver("a@example.com", "Tiêu đề", "<p>Nội dung</p>")
        self.assertLess(time.perf_counter() - started, 1.0)     # bản cũ: 3 lần x 20 giây chờ
        self.assertFalse(result)
        self.assertIn("Chưa cấu hình", result.error)
        self.assertFalse(sender.send_email("a@example.com", "Tiêu đề", "<p>Nội dung</p>"))

    def test_message_structure_recipients_and_attachments(self):
        server = self.start_server()
        sender = InternalEmailSender(settings=settings_for(server, sender_name="Hệ thống thử nghiệm"))
        with tempfile.TemporaryDirectory() as folder:
            attachment = os.path.join(folder, "báo cáo tháng 12.txt")
            with open(attachment, "w", encoding="utf-8") as stream:
                stream.write("nội dung tệp")
            result = sender.deliver(
                "to1@example.com; to2@example.com", "Thông báo: tài khoản đã kích hoạt",
                "<html><body><p>Chào <b>Quân</b></p></body></html>", sender.signature_email,
                attachment_path=[attachment, os.path.join(folder, "khong-co.pdf")],
                cc_email=["cc@example.com"], bcc_email="bcc@example.com")
        self.assertTrue(result, result.error)
        self.assertEqual(result.attempts, 1)
        self.assertEqual(len(server.messages), 1)
        envelope = server.messages[0]
        self.assertEqual(envelope["from"], "noreply@example.com")
        self.assertEqual(envelope["to"], ["to1@example.com", "to2@example.com", "cc@example.com",
                                          "bcc@example.com"])

        message = server.parsed()
        self.assertEqual(message["Subject"], "Thông báo: tài khoản đã kích hoạt")
        self.assertIn("Hệ thống thử nghiệm", str(message["From"]))
        self.assertIn("noreply@example.com", str(message["From"]))
        self.assertEqual(str(message["To"]), "to1@example.com, to2@example.com")
        self.assertEqual(str(message["Cc"]), "cc@example.com")
        self.assertIsNone(message["Bcc"])                       # BCC không được lộ trong header
        self.assertNotIn(b"bcc@example.com", envelope["data"])
        self.assertTrue(message["Date"])
        self.assertTrue(str(message["Message-ID"]).endswith("@example.com>"))

        plain = message.get_body(("plain",)).get_content()
        markup = message.get_body(("html",)).get_content()
        self.assertIn("Chào Quân", plain)
        self.assertIn("<b>Quân</b>", markup)
        # Chữ ký nằm trong thân HTML (trước </body>), không nối sau </html>
        self.assertLess(markup.find("Thank and best regards"), markup.lower().find("</body>"))

        attachments = list(message.iter_attachments())
        self.assertEqual(len(attachments), 1)                   # tệp không tồn tại bị bỏ qua
        self.assertEqual(attachments[0].get_filename(), "báo cáo tháng 12.txt")
        self.assertEqual(attachments[0].get_content().strip(), "nội dung tệp")

    def test_header_injection_is_neutralised(self):
        server = self.start_server()
        sender = InternalEmailSender(settings=settings_for(server))
        self.assertTrue(sender.deliver("a@example.com", "Tiêu đề\r\nBcc: ke-xau@evil.com", "<p>x</p>"))
        self.assertEqual(server.messages[0]["to"], ["a@example.com"])
        self.assertIsNone(server.parsed()["Bcc"])

    def test_invalid_recipient_is_rejected_before_connecting(self):
        server = self.start_server()
        sender = InternalEmailSender(settings=settings_for(server))
        for recipient in ("khong-phai-email", "a@b", ["ok@example.com", "sai dia chi"], 12345, ""):
            result = sender.deliver(recipient, "Tiêu đề", "<p>x</p>")
            self.assertFalse(result, recipient)
        self.assertEqual(server.connections, 0)

    def test_authentication_failure_is_not_retried(self):
        server = self.start_server(credentials=("noreply@example.com", "dung"))
        sender = InternalEmailSender(settings=settings_for(server, security="none", password="sai"))
        result = sender.deliver("a@example.com", "Tiêu đề", "<p>x</p>")
        self.assertFalse(result)
        self.assertEqual(result.attempts, 1)
        self.assertEqual(server.connections, 1)                 # sai mật khẩu: không thử lại
        self.assertIn("535", result.error)
        self.assertNotIn("sai", result.error.split("535")[0][-5:])

    def test_login_succeeds_with_correct_credentials(self):
        server = self.start_server(credentials=("mailer", "dung"))
        sender = InternalEmailSender(settings=settings_for(server, security="none", password="dung",
                                                           username="mailer"))
        self.assertTrue(sender.deliver("a@example.com", "Tiêu đề", "<p>x</p>"))
        self.assertEqual(server.auth_attempts, ["mailer"])
        connected, message = sender.test_connection()
        self.assertTrue(connected, message)
        self.assertNotIn("dung", message)

    def test_password_is_never_sent_over_unencrypted_connection(self):
        # Máy chủ yêu cầu đăng nhập nhưng không hỗ trợ STARTTLS; cấu hình mặc định (auto) phải từ chối
        server = self.start_server(credentials=("noreply@example.com", "dung"))
        sender = InternalEmailSender(settings=settings_for(server, password="dung"))
        result = sender.deliver("a@example.com", "Tiêu đề", "<p>x</p>")
        self.assertFalse(result)
        self.assertEqual(server.auth_attempts, [])              # mật khẩu chưa hề được gửi đi
        self.assertIn("SMTP_SECURITY=none", result.error)

    def test_internal_relay_without_auth_ignores_password(self):
        server = self.start_server()                            # không quảng bá AUTH
        sender = InternalEmailSender(settings=settings_for(server, password="khong-can"))
        self.assertTrue(sender.deliver("a@example.com", "Tiêu đề", "<p>x</p>"))
        self.assertEqual(server.auth_attempts, [])

    def test_transient_failure_is_retried(self):
        server = self.start_server(drop_first=1)                # kết nối đầu tiên bị đóng ngay
        sender = InternalEmailSender(settings=settings_for(server))
        result = sender.deliver("a@example.com", "Tiêu đề", "<p>x</p>")
        self.assertTrue(result, result.error)
        self.assertEqual(result.attempts, 2)
        self.assertEqual(len(server.messages), 1)

    def test_retry_limit_and_unreachable_server(self):
        server = self.start_server(drop_first=99)
        sender = InternalEmailSender(settings=settings_for(server))
        sender.max_attempts = 2
        result = sender.deliver("a@example.com", "Tiêu đề", "<p>x</p>")
        self.assertFalse(result)
        self.assertEqual(result.attempts, 2)
        self.assertEqual(server.connections, 2)

    def test_permanent_server_rejection_is_not_retried(self):
        server = self.start_server(data_reply="552 5.3.4 Message size exceeds fixed limit")
        sender = InternalEmailSender(settings=settings_for(server))
        result = sender.deliver("a@example.com", "Tiêu đề", "<p>x</p>")
        self.assertFalse(result)
        self.assertEqual(server.connections, 1)
        self.assertIn("quá lớn", result.error)

    def test_partially_refused_recipients_are_reported(self):
        server = self.start_server(reject=["bo@example.com"])
        sender = InternalEmailSender(settings=settings_for(server))
        result = sender.deliver(["ok@example.com", "bo@example.com"], "Tiêu đề", "<p>x</p>")
        self.assertTrue(result)                                 # vẫn gửi được cho người nhận hợp lệ
        self.assertIn("bo@example.com", result.refused)
        everyone_refused = sender.deliver("bo@example.com", "Tiêu đề", "<p>x</p>")
        self.assertFalse(everyone_refused)
        self.assertIn("từ chối người nhận", everyone_refused.error)

    def test_oversized_attachment_is_skipped_but_mail_is_sent(self):
        server = self.start_server()
        sender = InternalEmailSender(settings=settings_for(server, max_attachment_mb=0.001))
        with tempfile.TemporaryDirectory() as folder:
            big = os.path.join(folder, "lon.bin")
            with open(big, "wb") as stream:
                stream.write(b"x" * 5000)
            self.assertTrue(sender.deliver("a@example.com", "Tiêu đề", "<p>x</p>", attachment_path=big))
        self.assertEqual(list(server.parsed().iter_attachments()), [])

    def test_templates_escape_user_data_and_report_result(self):
        server = self.start_server()
        sender = InternalEmailSender(settings=settings_for(server))
        result = sender.send_email_for_password_reset(
            "a@example.com", name="<script>alert(1)</script>", website_name="Phần mềm <thử>",
            OTP="Ab1<2>&", wait=True)
        self.assertTrue(result)                                 # bản cũ luôn trả về None
        markup = server.parsed().get_body(("html",)).get_content()
        self.assertNotIn("<script>", markup)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", markup)
        self.assertIn("Ab1&lt;2&gt;&amp;", markup)

    def test_async_sending_uses_queue_and_calls_callback(self):
        server = self.start_server()
        sender = InternalEmailSender(settings=settings_for(server))
        results = []
        done = threading.Event()

        def callback(address, success):
            results.append((address, success))
            if len(results) == 3:
                done.set()

        self.assertTrue(sender.send_email_for_new_account("a@example.com", "A", "Phần mềm",
                                                          callback=callback))
        self.assertTrue(sender.send_email_async("b@example.com", "Tiêu đề", "<p>x</p>",
                                                callback=callback))
        # Địa chỉ sai: bị từ chối ngay nhưng callback vẫn được gọi với success=False
        self.assertFalse(sender.send_email_async("dia-chi-sai", "Tiêu đề", "<p>x</p>",
                                                 callback=callback))
        self.assertTrue(done.wait(10))
        self.assertEqual(sorted(results, key=str), sorted([("a@example.com", True), ("b@example.com", True),
                                                           ("dia-chi-sai", False)], key=str))
        self.assertEqual(len(server.messages), 2)
        mail_threads = [thread for thread in threading.enumerate() if thread.name == "SendEmail"]
        self.assertLessEqual(len(mail_threads), 1)              # một luồng gửi duy nhất, là daemon
        self.assertTrue(all(thread.daemon for thread in mail_threads))


if __name__ == "__main__":
    unittest.main()
