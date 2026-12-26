"""
Kiểm thử các chốt an toàn (không cần SQL Server, không cần giao diện):

- Tệp .cmd tạm chạy bằng quyền Administrator phải tự xóa TRƯỚC khi dừng chờ phím (tệp có thể chứa mật khẩu).
- Dọn tệp sao lưu cũ chỉ so đuôi tệp đã chuẩn hóa (luôn có dấu chấm).
- Đổi quyền chỉ nhận quyền có trong LIST_PERMISSION.
- Hạn của mã OTP gửi cho máy chủ SQL dưới dạng thời lượng, không phụ thuộc đồng hồ của máy người dùng.
- Mở phần mềm lần thứ hai khi bản đang chạy có quyền quản trị: báo "đã chạy", không ném lỗi lạ.
- Tệp cấu hình đăng nhập kiểu cũ sai bảng mã: báo "cấu hình hỏng", không làm phần mềm dừng.

Chạy:  python -m unittest tests.test_safety_guards -v
"""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
from gui.backup_page.database_admin_frame import normalize_extensions
from gui.backup_page.schedule_frame import BATCH_SELF_DELETE_LINE
from services import database_service
from services.database_service import MyDatabase
from utils import check_running
from utils.constants import LIST_PERMISSION
from utils.secure_session_store import StoreError, scrub_legacy_config


class NormalizeExtensionsTests(unittest.TestCase):
    """Đuôi tệp người dùng gõ ở mục "Dọn tệp sao lưu cũ"."""

    def test_default_text(self):
        self.assertEqual(normalize_extensions(".bak,.dif,.trn"), (".bak", ".dif", ".trn"))

    def test_missing_dot_star_and_case_are_normalized(self):
        self.assertEqual(normalize_extensions(" bak , *.DIF ,.Trn "), (".bak", ".dif", ".trn"))

    def test_duplicates_and_empty_items_are_dropped(self):
        self.assertEqual(normalize_extensions(".bak,,bak, ,*.bak"), (".bak",))

    def test_invalid_item_rejects_everything(self):
        for text in ("*", ".", ".bak,*", "..bak", "b ak", ".bak,C:\\sao luu", "*.*", ".bak;.trn", "sao/luu"):
            with self.subTest(text=text):
                self.assertEqual(normalize_extensions(text), ())

    def test_empty_text(self):
        self.assertEqual(normalize_extensions(""), ())
        self.assertEqual(normalize_extensions(None), ())

    def test_raw_suffix_no_longer_matches_other_files(self):
        """Trước đây "bak" (không chấm) khớp cả tệp "ghichu_bak": nay chỉ còn khớp đuôi ".bak"."""
        patterns = normalize_extensions("bak")
        self.assertTrue("full_2026.bak".endswith(patterns))
        self.assertFalse("ghichu_bak".endswith(patterns))


@unittest.skipUnless(sys.platform == "win32", "Chỉ chạy trên Windows (cần cmd.exe)")
class BatchSelfDeleteTests(unittest.TestCase):
    """Chạy thật một tệp .cmd có cùng cấu trúc với tệp mà _run_elevated_batch tạo ra."""

    def _batch(self, folder: str) -> Path:
        path = Path(folder) / "create_tasks_thu.cmd"
        with open(path, "w", encoding="utf-8", newline="") as stream:
            stream.write("@echo on\r\n")
            stream.write("chcp 65001 > nul\r\n")
            stream.write("echo lenh-co-mat-khau\r\n")
            stream.write(BATCH_SELF_DELETE_LINE + "\r\n")
        return path

    def test_file_is_deleted_before_waiting_for_a_key(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self._batch(folder)
            # stdin là một ống không bao giờ được ghi: lệnh pause sẽ chờ mãi, giống cửa sổ đang chờ phím
            with subprocess.Popen(["cmd.exe", "/c", str(path)], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as process:
                try:
                    deadline = time.monotonic() + 15
                    while path.exists() and time.monotonic() < deadline:
                        time.sleep(0.05)
                    self.assertFalse(path.exists(), "tệp .cmd phải bị xóa trước lệnh pause")
                    self.assertIsNone(process.poll(), "cmd phải còn đang chờ phím (chưa thoát)")
                finally:
                    # "Đóng cửa sổ bằng nút X": kết thúc cmd khi nó còn đang chờ phím
                    process.kill()
                    output = process.communicate()[0].decode("utf-8", "replace")
            self.assertIn("lenh-co-mat-khau", output)
            self.assertIn("Done. Press any key", output)
            self.assertFalse(path.exists())

    def test_runs_to_the_end_when_a_key_is_pressed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self._batch(folder)
            result = subprocess.run(["cmd.exe", "/c", str(path)], input=b"\r\n", capture_output=True,
                                    timeout=30, check=False)
            self.assertEqual(result.returncode, 0, result.stdout.decode("utf-8", "replace"))
            self.assertFalse(path.exists())


class ChangeRoleValidationTests(unittest.TestCase):
    """change_role_user từ chối quyền lạ trước khi chạm tới CSDL."""

    def setUp(self):
        # Không gọi __init__ (không mở kết nối): quyền sai phải bị chặn trước mọi truy vấn
        self.database = MyDatabase.__new__(MyDatabase)

    def test_unknown_role_is_rejected(self):
        for role in ("admin", "SuperAdmin", "Admin ; DROP", "Khách"):
            with self.subTest(role=role):
                with self.assertRaises(ValueError) as caught:
                    self.database.change_role_user(role, email="a@example.com")
                self.assertIn("Quyền không hợp lệ", str(caught.exception))

    def test_empty_or_non_text_role_is_rejected(self):
        for role in ("", "   ", None, 5):
            with self.subTest(role=role):
                with self.assertRaises(ValueError):
                    self.database.change_role_user(role, email="a@example.com")

    def test_known_roles_pass_validation(self):
        """Quyền hợp lệ đi qua bước kiểm tra, rồi mới thất bại vì đối tượng thử chưa có kết nối."""
        for role in LIST_PERMISSION:
            with self.subTest(role=role):
                with self.assertLogs("services.database_service", level="ERROR"):
                    result = self.database.change_role_user(f"  {role}  ", email="a@example.com")
                self.assertIsInstance(result, dict)
                self.assertFalse(result["success"])


class OtpExpiryTests(unittest.TestCase):
    """update_otp_and_time_expired gửi THỜI LƯỢNG cho máy chủ SQL; mốc hết hạn do đồng hồ máy chủ quyết định."""

    def setUp(self):
        self.executed = []
        database = MyDatabase.__new__(MyDatabase)       # không gọi __init__: không mở kết nối thật
        cursor = mock.Mock()
        cursor.execute.side_effect = lambda sql, params: self.executed.append((sql, params))

        @contextmanager
        def transaction():
            yield cursor

        database._transaction = transaction
        database._lock_user = lambda _cursor, _email: {"UserId": "U001", "AuthVersion": 3}
        database._otp_digest = lambda *_parts: b"digest"
        database._read_sets = lambda _cursor: []
        self.database = database

    @staticmethod
    def clock(skew):
        """Lớp datetime mà now() lệch `skew` so với giờ thật: giả lập đồng hồ máy người dùng chạy sai."""
        class SkewedClock(datetime):
            @classmethod
            def now(cls, tz=None):
                # Trả về đúng kiểu của lớp này: hàm được thử kiểm tra isinstance(..., datetime) với tên đã bị thay
                return cls.fromtimestamp((datetime.now(tz) + skew).timestamp(), tz)
        return SkewedClock

    def send(self, skew, lifetime):
        """Xin mã trên một máy có đồng hồ lệch `skew`; trả tham số đầu tiên gửi cho SQL (thời lượng, giây)."""
        clock = self.clock(skew)
        with mock.patch.object(database_service, "datetime", clock):
            expires = clock.now(timezone.utc) + lifetime                    # cách login_gui.py tính hạn
            result = self.database.update_otp_and_time_expired("a@example.com", "123456", expires)
        self.assertTrue(result["success"])
        sql, params = self.executed[-1]
        self.assertIn("DATEADD(SECOND,@Ttl,SYSUTCDATETIME())", sql)
        self.assertFalse([value for value in params if isinstance(value, datetime)],
                         "không được gửi mốc giờ của máy người dùng cho máy chủ")
        return params[0]

    def test_a_wrong_pc_clock_does_not_change_the_lifetime(self):
        """Đồng hồ nhanh 45 phút hay chậm 30 phút: máy chủ vẫn nhận đúng khoảng 10 phút."""
        for skew in (timedelta(0), timedelta(minutes=45), timedelta(minutes=-30), timedelta(days=400)):
            with self.subTest(skew=skew):
                seconds = self.send(skew, timedelta(minutes=10))
                self.assertTrue(595 <= seconds <= 600, seconds)

    def test_out_of_range_lifetimes_stay_small_enough_for_sql(self):
        """Hạn đã qua hoặc quá xa: vẫn gửi một số INT để máy chủ trả lỗi 51300 (không phải lỗi tràn số)."""
        self.assertEqual(self.send(timedelta(0), timedelta(minutes=-5)), -1)
        self.assertEqual(self.send(timedelta(0), timedelta(days=5000)), 86400)

    def test_expiry_without_a_timezone_is_rejected(self):
        with self.assertRaises(ValueError):
            self.database.update_otp_and_time_expired("a@example.com", "123456", datetime(2030, 1, 1))
        self.assertEqual(self.executed, [])


@unittest.skipUnless(sys.platform == "win32", "Chỉ chạy trên Windows")
class SingleInstanceTests(unittest.TestCase):
    """single_instance(): mutex đặt tên để chỉ một bản phần mềm chạy."""

    def _fake_kernel(self, handle):
        kernel32 = mock.Mock()
        kernel32.CreateMutexW.return_value = handle
        return kernel32

    def test_second_copy_is_refused(self):
        name = f"Local\\ThuMutex_{os.getpid()}_{time.monotonic_ns()}"
        with check_running.single_instance(name):
            with self.assertRaises(check_running.AlreadyRunningError):
                with check_running.single_instance(name):
                    self.fail("bản thứ hai không được chạy")
        # Bản đầu đã thoát: mở lại được
        with check_running.single_instance(name):
            pass

    def test_access_denied_means_already_running_elevated(self):
        """Bản đang chạy bằng quyền quản trị: CreateMutexW trả NULL + lỗi 5, phải báo "đã chạy"."""
        with mock.patch.object(check_running, "_kernel32", return_value=self._fake_kernel(None)), \
             mock.patch.object(check_running.ctypes, "get_last_error",
                               return_value=check_running.ERROR_ACCESS_DENIED):
            with self.assertRaises(check_running.AlreadyRunningError) as caught:
                with check_running.single_instance("Local\\ThuMutex"):
                    self.fail("không được chạy tiếp")
        self.assertIn("quyền quản trị", str(caught.exception))

    def test_other_failures_are_still_reported(self):
        with mock.patch.object(check_running, "_kernel32", return_value=self._fake_kernel(None)), \
             mock.patch.object(check_running.ctypes, "get_last_error", return_value=87):
            with self.assertRaises(OSError) as caught:
                with check_running.single_instance("Local\\ThuMutex"):
                    self.fail("không được chạy tiếp")
        self.assertNotIsInstance(caught.exception, check_running.AlreadyRunningError)


class LegacyLoginConfigTests(unittest.TestCase):
    """scrub_legacy_config(): dọn mật khẩu/token trong tệp cấu hình đăng nhập kiểu cũ."""

    CONTENT = '{"Login": [{"email": "a@example.com", "password": "bi-mat", "session_token": "abc"}]}'

    def _path(self, folder: str, data: bytes) -> Path:
        path = Path(folder) / "login_information.json"
        path.write_bytes(data)
        return path

    def test_secrets_are_removed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self._path(folder, self.CONTENT.encode("utf-8"))
            scrub_legacy_config(path)
            text = path.read_text(encoding="utf-8")
        self.assertIn("a@example.com", text)
        self.assertNotIn("bi-mat", text)
        self.assertNotIn("session_token", text)

    def test_file_with_bom_is_read(self):
        """Tệp lưu kèm BOM (Notepad đời cũ) vẫn được dọn, không bị coi là hỏng."""
        with tempfile.TemporaryDirectory() as folder:
            path = self._path(folder, b"\xef\xbb\xbf" + self.CONTENT.encode("utf-8"))
            scrub_legacy_config(path)
            self.assertNotIn("bi-mat", path.read_text(encoding="utf-8-sig"))

    def test_wrong_encoding_is_reported_as_broken_config(self):
        """Tệp UTF-16 hoặc bảng mã Windows cũ: StoreError (nơi gọi đã biết xử lý), không phải UnicodeDecodeError."""
        # Byte 0xE9 là chữ "é" của bảng mã Windows cũ (cp1252): không hợp lệ khi đọc theo UTF-8
        for data in (self.CONTENT.encode("utf-16"), b'{"Login": [], "ghi_chu": "caf\xe9"}'):
            with self.subTest(data=data[:8]):
                with tempfile.TemporaryDirectory() as folder:
                    path = self._path(folder, data)
                    with self.assertRaises(StoreError):
                        scrub_legacy_config(path)
                    self.assertEqual(path.read_bytes(), data, "tệp hỏng không được tự ghi đè")

    def test_missing_file_is_fine(self):
        with tempfile.TemporaryDirectory() as folder:
            scrub_legacy_config(Path(folder) / "khong_co.json")

    def test_broken_json_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self._path(folder, b"{khong phai json")
            with self.assertRaises(StoreError):
                scrub_legacy_config(path)


if __name__ == "__main__":
    unittest.main()
