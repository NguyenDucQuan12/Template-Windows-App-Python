"""
Kiểm thử cấu hình kết nối CSDL nhúng trong exe (services/db_embedded_config.py) - tùy chọn 2.
Không ghi vào src/core/_embedded_db.py thật: dùng thư mục tạm và module giả lập.

Chạy:  python -m unittest tests.test_db_embedded_config -v
"""
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
from services import db_config, db_embedded_config as embedded
from services.db_config import DatabaseSettings

VALUES = {"server": "MAY-CHU", "database": "UngDung", "auth_mode": "sql",
          "username": "app_runtime", "password": "Mat-khau-thu-1"}


def module_from_file(path: Path) -> types.ModuleType:
    """Nạp tệp _embedded_db.py vừa sinh thành module (thay cho import core._embedded_db)."""
    module = types.ModuleType("_embedded_db")
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), module.__dict__)  # pylint: disable=exec-used
    return module


class SealTests(unittest.TestCase):
    def test_round_trip_and_tamper_detection(self):
        key = os.urandom(32)
        blob = embedded.seal(VALUES, key)
        self.assertEqual(embedded.unseal(blob, key), VALUES)
        self.assertNotEqual(embedded.seal(VALUES, key), blob)          # nonce ngẫu nhiên mỗi lần
        with self.assertRaises(embedded.EmbeddedConfigError):            # sai khóa
            embedded.unseal(blob, os.urandom(32))
        raw = bytearray(embedded.base64.b64decode(blob))
        raw[20] ^= 1                                                     # sửa 1 bit bản mã
        with self.assertRaises(embedded.EmbeddedConfigError):
            embedded.unseal(embedded.base64.b64encode(bytes(raw)).decode(), key)


class EmbeddedConfigTests(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.folder = Path(self._folder.name)
        self.generated = self.folder / "_embedded_db.py"

    def tearDown(self):
        self._folder.cleanup()

    def _load_draft(self, module, local_values=None, environ=None):
        """load_draft như khi chạy thật (không truyền config_path), cô lập khỏi máy đang chạy kiểm thử."""
        local = self.folder / "user" / "database.json"
        if local_values is not None:
            local.parent.mkdir(exist_ok=True)
            local.write_text(json.dumps(local_values), encoding="utf-8")
        with mock.patch.object(embedded, "_embedded_module", lambda: module), \
                mock.patch.object(db_config, "shipped_data_path", lambda _name: None), \
                mock.patch.object(DatabaseSettings, "local_config_path", staticmethod(lambda: local)):
            return DatabaseSettings.load_draft(environ=environ or {},
                                               machine_path=self.folder / "khong-co-tep-chung.json")

    def test_generated_file_has_no_plain_password(self):
        embedded.create_embedded_config(VALUES, target=self.generated)
        text = self.generated.read_text(encoding="utf-8")
        self.assertNotIn("Mat-khau-thu-1", text)
        self.assertNotIn("app_runtime", text)
        self.assertNotIn("MAY-CHU", text)

    def test_option_2_connects_without_asking(self):
        embedded.create_embedded_config(VALUES, target=self.generated)
        settings, problem = self._load_draft(module_from_file(self.generated))
        self.assertIsNone(problem)                       # không mở hộp thoại cấu hình
        self.assertEqual((settings.server, settings.username, settings.password),
                         ("MAY-CHU", "app_runtime", "Mat-khau-thu-1"))

    def test_option_1_when_nothing_embedded(self):
        settings, problem = self._load_draft(None)
        self.assertIsInstance(problem, db_config.DatabaseNotConfiguredError)   # hỏi người dùng
        self.assertIsNone(settings.password)

    def test_user_override_and_lock(self):
        user = {"server": "MAY-RIENG", "username": "u", "password": "p"}
        embedded.create_embedded_config(VALUES, target=self.generated)
        settings, _problem = self._load_draft(module_from_file(self.generated), user)
        self.assertEqual(settings.server, "MAY-RIENG")           # không khóa: người dùng ghi đè được

        embedded.create_embedded_config(VALUES, target=self.generated, locked=True)
        module = module_from_file(self.generated)
        settings, problem = self._load_draft(module, user, environ={"DB_SERVER": "X"})
        self.assertIsNone(problem)
        self.assertEqual(settings.server, "MAY-CHU")             # khóa: chỉ dùng cấu hình nhúng
        with mock.patch.object(embedded, "_embedded_module", lambda: module):
            self.assertTrue(embedded.is_embedded_config_locked())

    def test_corrupted_embedded_config_is_reported(self):
        module = types.SimpleNamespace(KEY=os.urandom(32).hex(), BLOB="hong", LOCKED=False)
        _settings, problem = self._load_draft(module)
        self.assertIsInstance(problem, db_config.DatabaseConfigError)
        self.assertIn("tải lại", str(problem))

    def test_source_file_validation(self):
        source = self.folder / "db_provision.json"
        source.write_text(json.dumps(dict(VALUES, password=None)), encoding="utf-8")
        values = embedded.read_source_file(source, environ={embedded.PROVISION_PASSWORD_VARIABLE: "tu-env"},
                                           ask_password=False)
        self.assertEqual(values["password"], "tu-env")
        with self.assertRaises(embedded.EmbeddedConfigError):
            embedded.read_source_file(source, environ={}, ask_password=False)


if __name__ == "__main__":
    unittest.main()
