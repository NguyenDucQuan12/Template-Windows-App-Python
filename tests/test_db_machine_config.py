"""
Kiểm thử cấu hình kết nối CSDL dùng chung cho cả máy (services/db_machine_config.py).
Dùng thư mục tạm, KHÔNG ghi vào %PROGRAMDATA% và không đổi quyền NTFS (restrict_access=False).

Chạy:  python -m unittest tests.test_db_machine_config -v
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
from services import db_machine_config as machine
from services.db_config import DatabaseConfigError, DatabaseSettings

SOURCE = {"server": "MAY-CHU", "database": "UngDung", "auth_mode": "sql",
          "username": "app_runtime", "password": "Mat-khau-thu-1"}


@unittest.skipUnless(os.name == "nt", "DPAPI chỉ có trên Windows")
class MachineConfigTests(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.folder = Path(self._folder.name)
        self.target = self.folder / "machine" / "database.json"

    def tearDown(self):
        self._folder.cleanup()

    def _source(self, **changes):
        data = dict(SOURCE, **changes)
        data = {key: value for key, value in data.items() if value is not None}
        path = self.folder / "db_provision.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_password_is_encrypted_on_disk_and_read_back(self):
        machine.provision_from_file(self._source(), target=self.target, restrict_access=False)
        on_disk = json.loads(self.target.read_text(encoding="utf-8"))
        self.assertTrue(on_disk["password"].startswith(machine.MACHINE_PREFIX))
        self.assertNotIn("Mat-khau-thu-1", self.target.read_text(encoding="utf-8"))
        self.assertFalse(on_disk["locked"])
        values = machine.read_machine_config(self.target)
        self.assertEqual(values["password"], "Mat-khau-thu-1")
        self.assertEqual(machine.masked(values)["password"], "********")

    def test_password_from_environment_and_validation(self):
        machine.provision_from_file(self._source(password=None), target=self.target, restrict_access=False,
                                    environ={machine.PROVISION_PASSWORD_VARIABLE: "Tu-bien-moi-truong"})
        self.assertEqual(machine.read_machine_config(self.target)["password"], "Tu-bien-moi-truong")
        with self.assertRaises(machine.MachineConfigError):        # auth_mode=sql mà thiếu mật khẩu
            machine.provision_from_file(self._source(password=None), target=self.target,
                                        restrict_access=False, environ={})

    def test_windows_auth_stores_no_secret(self):
        machine.provision_from_file(self._source(auth_mode="windows"), target=self.target,
                                    restrict_access=False)
        on_disk = json.loads(self.target.read_text(encoding="utf-8"))
        self.assertNotIn("password", on_disk)
        self.assertNotIn("username", on_disk)

    def test_load_order_and_lock(self):
        local = self.folder / "user" / "database.json"
        local.parent.mkdir()
        local.write_text(json.dumps({"server": "MAY-RIENG"}), encoding="utf-8")
        environ = {"DB_NAME": "TuBienMoiTruong"}

        # Không khóa: tệp riêng của người dùng và biến môi trường vẫn ghi đè cấu hình chung
        machine.provision_from_file(self._source(), target=self.target, restrict_access=False)
        settings, problem = DatabaseSettings.load_draft(local, environ=environ, machine_path=self.target)
        self.assertIsNone(problem)
        self.assertEqual((settings.server, settings.database, settings.password),
                         ("MAY-RIENG", "TuBienMoiTruong", "Mat-khau-thu-1"))

        # Khóa: chỉ dùng cấu hình chung
        machine.provision_from_file(self._source(), target=self.target, restrict_access=False, locked=True)
        self.assertTrue(machine.is_machine_config_locked(self.target))
        settings, problem = DatabaseSettings.load_draft(local, environ=environ, machine_path=self.target)
        self.assertIsNone(problem)
        self.assertEqual((settings.server, settings.database), ("MAY-CHU", "UngDung"))

    def test_password_from_another_machine_is_reported(self):
        machine.provision_from_file(self._source(), target=self.target, restrict_access=False)
        data = json.loads(self.target.read_text(encoding="utf-8"))
        data["password"] = machine.MACHINE_PREFIX + "AAAA"          # giả lập tệp chép từ máy khác
        self.target.write_text(json.dumps(data), encoding="utf-8")
        settings, problem = DatabaseSettings.load_draft(
            self.folder / "khong-co.json", environ={}, machine_path=self.target)
        self.assertIsInstance(problem, DatabaseConfigError)
        self.assertIn("--provision-db", str(problem))
        self.assertEqual(settings.server, "MAY-CHU")                # vẫn điền sẵn được hộp thoại
        self.assertIsNone(settings.password)

    def test_cli_detection(self):
        self.assertTrue(machine.wants_cli(["--provision-db", "a.json", "--lock"]))
        self.assertTrue(machine.wants_cli(["--show-machine-db"]))
        self.assertFalse(machine.wants_cli([]))
        self.assertFalse(machine.wants_cli(["--debug"]))
        # Lệnh xem không cần quyền Admin; tệp mặc định không có thì vẫn thoát bình thường
        self.assertEqual(machine.read_machine_config(self.folder / "khong-co.json"), {})


if __name__ == "__main__":
    unittest.main()
