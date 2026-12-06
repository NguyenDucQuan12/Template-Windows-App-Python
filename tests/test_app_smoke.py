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


if __name__ == "__main__":
    unittest.main()
