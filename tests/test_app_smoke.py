"""
Kiểm thử toàn bộ ứng dụng trong một tiến trình con (xem tests/app_smoke_harness.py).
Chạy riêng tiến trình vì main.App là cửa sổ gốc Tk - không dùng chung tiến trình với các ca kiểm thử
giao diện khác.

Chạy:  python -m unittest tests.test_app_smoke -v
"""
import os
import subprocess
import sys
import unittest

HARNESS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_smoke_harness.py")


class AppSmokeTest(unittest.TestCase):
    def run_harness(self, *arguments):
        environment = dict(os.environ, PYTHONUTF8="1")
        result = subprocess.run([sys.executable, HARNESS, *arguments], capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=120, env=environment,
                                check=False)
        output = (result.stdout or "") + (result.stderr or "")
        self.assertEqual(result.returncode, 0, output)
        self.assertIn("APP_SMOKE_OK", output, output)

    def test_login_navigate_logout_exit(self):
        self.run_harness()

    def test_first_run_database_setup(self):
        """Máy chưa có cấu hình kết nối CSDL: hộp thoại cấu hình -> lưu -> đăng nhập -> cấu hình lại."""
        self.run_harness("setup")

    def test_cancelling_first_run_setup_exits(self):
        """Hủy hộp thoại cấu hình ở lần chạy đầu tiên thì chương trình thoát (không có CSDL để dùng)."""
        self.run_harness("setup-cancel")

    def test_urgent_update_is_announced_even_on_the_login_screen(self):
        """Bản vá khẩn tải xong lúc chưa đăng nhập: vẫn phải báo trước khi tự khởi động lại."""
        self.run_harness("restart-notice")

    def test_session_revoked_elsewhere_returns_to_the_login_screen(self):
        """Phiên bị thu hồi từ máy khác lúc phần mềm đang mở: tự về màn hình đăng nhập, có nói lý do."""
        self.run_harness("remote-logout")

    def test_notifications_are_saved_and_come_back_at_the_next_login(self):
        """Thông báo lưu vào CSDL, nạp lại khi đăng nhập; đã cập nhật / thiết bị mới chỉ báo một lần."""
        self.run_harness("notifications")

    def test_locked_but_broken_database_config_exits_cleanly(self):
        """Cấu hình CSDL bị khóa mà không dùng được: báo người dùng rồi thoát gọn, không lỗi TclError."""
        self.run_harness("locked-config")

    def test_failure_while_building_the_main_window_is_shown(self):
        """Dựng cửa sổ chính lỗi: phải có hộp thoại báo lỗi, không tắt im lặng."""
        self.run_harness("broken-start")


if __name__ == "__main__":
    unittest.main()
