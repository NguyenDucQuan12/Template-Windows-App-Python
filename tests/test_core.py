"""
Kiểm thử các phần logic không cần giao diện:
đường dẫn, cấu hình (có mã hóa mật khẩu), cấu hình kết nối CSDL, CRON → schtasks,
ghép dòng lệnh Windows, lịch và trình quản lý tác vụ tự động.

Chạy:  python -m unittest tests.test_core -v
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import pyodbc

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
from core import env, paths
from gui.backup_page.schedule_frame import (
    cron_to_schtasks_args,
    escape_for_cmd,
    normalize_windows_directory,
)
from schedule_work.scheduler import JobScheduler
from schedule_work.tasks import (
    ScheduledTaskManager,
    ScheduleError,
    ScheduleSpec,
    TaskDefinition,
    TaskParameter,
)
from services import db_config
from services.db_config import (
    DatabaseConfigError,
    DatabaseNotConfiguredError,
    DatabaseSettings,
    environment_overrides,
)
from services.sql_server_session import (
    NotConnectedError,
    SqlConnectionInfo,
    SqlServerSession,
    describe_sql_error,
    odbc_value,
    quote_identifier,
    quote_literal,
    sql_error_numbers,
)
from utils import app_config, constants, secure_session_store
from utils.resource import resource_path
from utils.secret_box import (
    ENV_SECRET_PURPOSE,
    SecretUnavailableError,
    is_protected,
    load_protected_json,
    protect_text,
    save_protected_json,
    unprotect_text,
)


def wait_until(predicate, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


class PathsTests(unittest.TestCase):
    def test_resources_do_not_depend_on_working_directory(self):
        original = os.getcwd()
        try:
            os.chdir(tempfile.gettempdir())     # Mở chương trình từ một thư mục bất kỳ
            icon = resource_path("assets\\images\\ico\\ico.ico")
            self.assertTrue(os.path.isfile(icon))
            self.assertTrue(os.path.isabs(icon))
            # Ảnh thiếu -> ảnh mặc định; tệp khác thiếu -> None
            self.assertTrue(resource_path("assets\\images\\khong_co.png").endswith("not_found_image.png"))
            self.assertIsNone(resource_path("assets\\khong_co.txt"))
        finally:
            os.chdir(original)

    def test_data_path(self):
        self.assertTrue(paths.user_data_dir().is_absolute())
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(paths, "user_data_dir", lambda: Path(folder)):
            target = paths.data_path("backup/scheduler.json", for_write=True)
            self.assertTrue(target.parent.is_dir())
            self.assertTrue(str(target).endswith(os.path.join("backup", "scheduler.json")))

    def test_written_data_never_lives_inside_project_or_install_folder(self):
        """
        Tệp do chương trình ghi (có thể chứa thông tin kết nối) phải nằm trong thư mục dữ liệu của
        người dùng, không nằm trong thư mục dự án: nếu không, `git add .` hoặc việc đóng gói exe
        (thêm cả thư mục data) sẽ mang cấu hình của máy lập trình đi theo.
        """
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(paths, "user_data_dir", lambda: Path(folder)):
            for name in ("database.json", "email.json", "scheduled_tasks.json", "backup/scheduler.json"):
                target = paths.data_path(name, for_write=True).resolve()
                self.assertTrue(str(target).startswith(str(Path(folder).resolve())), target)
                self.assertFalse(str(target).startswith(str(paths.app_dir().resolve())), target)

            # Đọc: chưa có bản của người dùng thì lấy bản mặc định đi kèm chương trình...
            shipped = paths.shipped_data_path("update_information.json")
            self.assertIsNotNone(shipped)
            self.assertEqual(paths.data_path("update_information.json"), shipped)
            # ...có bản của người dùng thì dùng bản đó
            local = paths.data_path("update_information.json", for_write=True)
            local.write_text("{}", encoding="utf-8")
            self.assertEqual(paths.data_path("update_information.json"), local)
            self.assertIsNone(paths.shipped_data_path("khong-co-tep.json"))


class EnvironmentTests(unittest.TestCase):
    def test_env_files_are_loaded_without_overriding_real_environment(self):
        with tempfile.TemporaryDirectory() as folder:
            app_folder, user_folder = Path(folder, "app"), Path(folder, "user")
            app_folder.mkdir()
            user_folder.mkdir()
            # Ghi kèm BOM như Notepad vẫn làm: biến đầu tiên vẫn phải đọc đúng tên
            (app_folder / ".env").write_text(
                "UNITTEST_ENV_FROM_FILE=tu-tep\nUNITTEST_ENV_REAL=tu-tep\nUNITTEST_ENV_EMPTY=\n",
                encoding="utf-8-sig")
            (user_folder / ".env").write_text(
                "UNITTEST_ENV_FROM_FILE=tu-thu-muc-nguoi-dung\nUNITTEST_ENV_USER_ONLY=rieng\n",
                encoding="utf-8")
            names = ("UNITTEST_ENV_FROM_FILE", "UNITTEST_ENV_REAL", "UNITTEST_ENV_EMPTY",
                     "UNITTEST_ENV_USER_ONLY")
            try:
                os.environ["UNITTEST_ENV_REAL"] = "tu-he-thong"
                # core.env chỉ tìm .env ở app_dir() (cạnh chương trình) và user_data_dir()
                with mock.patch.object(env, "app_dir", lambda: app_folder), \
                        mock.patch.object(env, "user_data_dir", lambda: user_folder):
                    loaded = env.load_env_files(force=True)
                    self.assertEqual(len(loaded), 2)
                    self.assertEqual(env.env_text("UNITTEST_ENV_FROM_FILE"), "tu-tep")    # tệp cạnh chương trình thắng
                    self.assertEqual(env.env_text("UNITTEST_ENV_REAL"), "tu-he-thong")    # biến thật không bị ghi đè
                    self.assertEqual(env.env_text("UNITTEST_ENV_USER_ONLY"), "rieng")
                    self.assertEqual(env.env_text("UNITTEST_ENV_EMPTY", "mac-dinh"), "mac-dinh")
                    self.assertIsNone(env.env_text("UNITTEST_ENV_KHONG_CO"))
            finally:
                for name in names:
                    os.environ.pop(name, None)
                env.load_env_files(force=True)      # Nạp lại theo vị trí thật cho các ca kiểm thử sau

    def test_secret_and_flag_helpers(self):
        protected = protect_text("bí-mật", ENV_SECRET_PURPOSE)
        self.assertEqual(env.decode_secret(protected, "X"), "bí-mật")
        self.assertEqual(env.decode_secret("dang-thuong", "X"), "dang-thuong")
        self.assertIsNone(env.decode_secret("dpapi:khong-hop-le", "X"))
        with mock.patch.dict(os.environ, {"UNITTEST_FLAG_ON": "Yes", "UNITTEST_FLAG_OFF": "0",
                                          "UNITTEST_FLAG_BAD": "co le"}):
            self.assertTrue(env.env_flag("UNITTEST_FLAG_ON"))
            self.assertFalse(env.env_flag("UNITTEST_FLAG_OFF", True))
            self.assertTrue(env.env_flag("UNITTEST_FLAG_BAD", True))
            self.assertFalse(env.env_flag("UNITTEST_FLAG_KHONG_CO"))


class SecretAndConfigTests(unittest.TestCase):
    def test_secret_roundtrip(self):
        protected = protect_text("mật khẩu; có ký tự đặc biệt }", "UnitTest")
        self.assertTrue(is_protected(protected))
        self.assertNotIn("mật khẩu", protected)
        self.assertEqual(unprotect_text(protected, "UnitTest"), "mật khẩu; có ký tự đặc biệt }")
        # Sai mục đích thì không giải mã được
        self.assertEqual(unprotect_text(protected, "MucDichKhac"), "")
        # Chuỗi thường được trả lại nguyên vẹn
        self.assertEqual(unprotect_text("abc", "UnitTest"), "abc")

    def test_backup_config_encrypts_task_passwords_on_disk(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "sub", "scheduler.json")
            config = app_config.load_config(path)          # Chưa có tệp -> mặc định
            self.assertEqual(config["databases"], [])
            self.assertEqual(config["per_db"], {})
            config["connection"]["server"] = "localhost"
            config["per_db"]["DB1"] = {"scheduler": {"user": "u", "pass": "bi-mat-1", "sql_pass": ""}}
            app_config.save_config(path, config)

            # Trong bộ nhớ vẫn là chuỗi thường
            self.assertEqual(config["per_db"]["DB1"]["scheduler"]["pass"], "bi-mat-1")
            with open(path, encoding="utf-8") as stream:
                raw = stream.read()
            self.assertNotIn("bi-mat-1", raw)
            self.assertIn("dpapi:", raw)

            loaded = app_config.load_config(path)
            self.assertEqual(loaded["per_db"]["DB1"]["scheduler"]["pass"], "bi-mat-1")
            self.assertEqual(loaded["connection"]["server"], "localhost")
            self.assertEqual(loaded["schedule"]["full"], "0 0 * * 0")   # Tự bù key mặc định

    def test_legacy_plaintext_config_is_still_readable(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "scheduler.json")
            with open(path, "w", encoding="utf-8") as stream:
                json.dump({"per_db": {"DB1": {"scheduler": {"pass": "cu-chua-ma-hoa"}}}}, stream)
            loaded = app_config.load_config(path)
            self.assertEqual(loaded["per_db"]["DB1"]["scheduler"]["pass"], "cu-chua-ma-hoa")

    def test_corrupt_config_falls_back_to_defaults(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "scheduler.json")
            with open(path, "w", encoding="utf-8") as stream:
                stream.write("{ không phải json")
            loaded = app_config.load_config(path)
            self.assertEqual(loaded["databases"], [])
            # Mặc định không bị các lần đọc trước làm bẩn
            loaded["databases"].append("x")
            self.assertEqual(app_config.load_config(path)["databases"], [])


class ProtectedJsonTests(unittest.TestCase):
    def test_plaintext_secret_is_encrypted_at_first_read(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "cau-hinh.json")
            path.write_text(json.dumps({"host": "may-chu", "password": "bi-mat-123", "token": ""}),
                            encoding="utf-8")
            values = load_protected_json(path, ("password", "token"), "UnitTest")
            self.assertEqual(values, {"host": "may-chu", "password": "bi-mat-123", "token": ""})
            raw = path.read_text(encoding="utf-8")
            self.assertNotIn("bi-mat-123", raw)
            self.assertIn("dpapi:", raw)
            # Lần đọc sau giải mã ra đúng giá trị, tệp không bị ghi lại nữa
            before = path.stat().st_mtime_ns
            self.assertEqual(load_protected_json(path, ("password",), "UnitTest")["password"], "bi-mat-123")
            self.assertEqual(path.stat().st_mtime_ns, before)

    def test_missing_corrupt_and_undecryptable_files(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(load_protected_json(Path(folder, "khong-co.json"), ("password",), "UnitTest"), {})
            broken = Path(folder, "hong.json")
            broken.write_text("[1, 2]", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_protected_json(broken, ("password",), "UnitTest")
            foreign = Path(folder, "may-khac.json")
            save_protected_json(foreign, {"password": "x"}, ("password",), "MucDichKhac")
            with self.assertRaises(SecretUnavailableError) as raised:
                load_protected_json(foreign, ("password",), "UnitTest")
            self.assertEqual(raised.exception.field, "password")
            # Không yêu cầu giải mã thì vẫn đọc được các trường khác
            self.assertIn("password", load_protected_json(foreign, (), "UnitTest", encrypt_in_place=False))


class SessionStorePathTests(unittest.TestCase):
    """Phiên ghi nhớ đăng nhập nằm riêng theo tên app: các app cùng mẫu không ghi đè, không xóa của nhau."""

    RECORD = {"version": 1, "email": "a@example.com", "provider": "local", "session_token": "token-a",
              "expires_at": "2099-01-01T00:00:00+00:00"}

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.local = Path(folder.name)
        patcher = mock.patch.dict(os.environ, {"LOCALAPPDATA": folder.name})
        patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def store_of(app_name):
        """SessionStore mặc định của app có tên `app_name`."""
        with mock.patch.object(secure_session_store, "APP_NAME_SYSTEM", app_name):
            return secure_session_store.SessionStore()

    def test_default_path_uses_app_name_from_constants(self):
        self.assertEqual(secure_session_store.SessionStore().path,
                         self.local / constants.APP_NAME_SYSTEM / "Auth" / "remembered-session.bin")

    @unittest.skipUnless(os.name == "nt", "DPAPI chỉ có trên Windows")
    def test_apps_do_not_overwrite_or_clear_each_other(self):
        first, second = self.store_of("App Mot"), self.store_of("AppHai")
        first.save(self.RECORD)
        self.assertIsNone(second.load())
        second.save({**self.RECORD, "session_token": "token-b"})
        self.assertEqual(first.load()["session_token"], "token-a")
        second.clear()
        self.assertEqual(first.load(), self.RECORD)


class DatabaseSettingsTests(unittest.TestCase):
    def test_source_code_contains_no_credentials(self):
        """Mặc định trong mã nguồn không có tài khoản/mật khẩu: chúng chỉ tồn tại trên từng máy."""
        defaults = DatabaseSettings()
        self.assertIsNone(defaults.username)
        self.assertIsNone(defaults.password)
        self.assertNotIn("password=", repr(defaults))        # Mật khẩu không lộ qua repr

    def test_unconfigured_machine_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "database.json")
            with self.assertRaises(DatabaseNotConfiguredError):
                DatabaseSettings.load(path, environ={})
            # load_draft không ném lỗi: trả về giá trị mặc định để điền sẵn vào hộp thoại cấu hình
            draft, problem = DatabaseSettings.load_draft(path, environ={})
            self.assertIsInstance(problem, DatabaseNotConfiguredError)
            self.assertEqual((draft.server, draft.database), ("localhost", "DucQuanApp"))
            self.assertEqual(draft.to_database_kwargs()["max_concurrent_connections"], 4)

    def test_sql_login_without_password_is_incomplete(self):
        settings, problem = DatabaseSettings.load_draft(
            "khong-co-tep.json", environ={"DB_SERVER": "srv", "DB_USER": "u"})
        self.assertEqual((settings.server, settings.username), ("srv", "u"))
        self.assertIsInstance(problem, DatabaseConfigError)
        self.assertNotIsInstance(problem, DatabaseNotConfiguredError)

    def test_shipped_default_file_never_supplies_password(self):
        """
        Tệp data/database.json đi kèm chương trình có thể bị đóng gói vào exe hoặc đưa lên git, nên
        mật khẩu ghi trong đó phải bị bỏ qua; các thông số không bí mật vẫn được dùng làm mặc định.
        """
        with tempfile.TemporaryDirectory() as folder:
            shipped = Path(folder, "shipped", "database.json")
            local = Path(folder, "local", "database.json")
            shipped.parent.mkdir()
            shipped.write_text(json.dumps({"server": "MAY-CHU-CHUNG", "database": "UngDung",
                                           "username": "app_user", "password": "lo-mat-khau"}),
                               encoding="utf-8")
            # Cô lập khỏi cấu hình nhúng (src/core/_embedded_db.py, có thể đã tạo trên máy lập trình)
            # và cấu hình chung của máy (%PROGRAMDATA%): cả hai được ưu tiên hơn tệp đi kèm.
            with mock.patch.object(db_config, "shipped_data_path", lambda _name: shipped), \
                    mock.patch.object(DatabaseSettings, "local_config_path", staticmethod(lambda: local)), \
                    mock.patch.object(db_config.db_embedded_config, "_embedded_module", lambda: None), \
                    mock.patch.object(db_config.db_machine_config, "machine_config_path",
                                      lambda: Path(folder, "machine", "database.json")):
                settings, problem = DatabaseSettings.load_draft(environ={})
                self.assertEqual((settings.server, settings.database, settings.username),
                                 ("MAY-CHU-CHUNG", "UngDung", "app_user"))
                self.assertIsNone(settings.password)
                self.assertIsInstance(problem, DatabaseConfigError)      # thiếu mật khẩu -> hộp thoại cấu hình
                self.assertIn("lo-mat-khau", shipped.read_text(encoding="utf-8"))   # tệp đi kèm không bị sửa

                # Máy đã nhập mật khẩu (tệp của máy) thì dùng được, tệp của máy ghi đè tệp đi kèm
                DatabaseSettings(server="MAY-CHU-RIENG", database="UngDung", username="app_user",
                                 password="mat-khau-may").save(local)
                settings = DatabaseSettings.load(environ={})
                self.assertEqual((settings.server, settings.password), ("MAY-CHU-RIENG", "mat-khau-may"))

                # Đăng nhập Windows trong tệp đi kèm: dùng được ngay, không cần nhập gì trên máy
                local.unlink()
                shipped.write_text(json.dumps({"server": "MAY-CHU-CHUNG", "auth_mode": "windows"}),
                                   encoding="utf-8")
                settings = DatabaseSettings.load(environ={})
                self.assertEqual(settings.to_database_kwargs()["user_name"], "")

    def test_undecryptable_password_keeps_other_fields(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "database.json")
            save_protected_json(path, {"server": "srv1", "database": "db1", "username": "u1",
                                       "password": "x"}, ("password",), "MucDichKhac")
            settings, problem = DatabaseSettings.load_draft(path, environ={})
            self.assertEqual((settings.server, settings.database, settings.username), ("srv1", "db1", "u1"))
            self.assertIsNone(settings.password)
            self.assertIn("Không giải mã được", str(problem))

    def test_environment_password_can_be_protected(self):
        protected = protect_text("mat-khau-env", ENV_SECRET_PURPOSE)
        environ = {"DB_SERVER": "srv", "DB_USER": "u", "DB_PASSWORD": protected}
        self.assertEqual(DatabaseSettings.load("khong-co-tep.json", environ=environ).password, "mat-khau-env")
        self.assertEqual(environment_overrides(environ), ["DB_SERVER", "DB_USER", "DB_PASSWORD"])
        _settings, problem = DatabaseSettings.load_draft(
            "khong-co-tep.json", environ={"DB_SERVER": "srv", "DB_USER": "u", "DB_PASSWORD": "dpapi:hong"})
        self.assertIn("DB_PASSWORD", str(problem))

    def test_windows_login_does_not_store_sql_credentials(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "database.json")
            DatabaseSettings(server="srv", auth_mode="windows", username="con-sot",
                             password="con-sot").save(path)
            stored = json.loads(path.read_text(encoding="utf-8"))
            self.assertIsNone(stored["username"])
            self.assertIsNone(stored["password"])

    def test_file_then_environment_precedence_and_password_encryption(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "database.json")
            with open(path, "w", encoding="utf-8") as stream:
                json.dump({"server": "MAYCHU\\SQLEXPRESS", "database": "DbTuTep", "username": "u1",
                           "password": "mat-khau-tep", "max_concurrent_connections": 6}, stream)

            settings = DatabaseSettings.load(path, environ={"DB_NAME": "DbTuEnv", "DB_QUERY_TIMEOUT": "30"})
            self.assertEqual(settings.server, "MAYCHU\\SQLEXPRESS")     # từ tệp
            self.assertEqual(settings.database, "DbTuEnv")              # biến môi trường ghi đè tệp
            self.assertEqual(settings.password, "mat-khau-tep")
            self.assertEqual(settings.max_concurrent_connections, 6)
            self.assertEqual(settings.query_timeout, 30)

            # Mật khẩu trong tệp đã được mã hóa tự động, lần đọc sau vẫn ra đúng
            with open(path, encoding="utf-8") as stream:
                raw = stream.read()
            self.assertNotIn("mat-khau-tep", raw)
            self.assertEqual(DatabaseSettings.load(path, environ={}).password, "mat-khau-tep")

    def test_windows_authentication(self):
        settings = DatabaseSettings.load(os.path.join(tempfile.gettempdir(), "khong-co-tep.json"),
                                         environ={"DB_AUTH_MODE": "windows"})
        kwargs = settings.to_database_kwargs()
        self.assertEqual(kwargs["user_name"], "")
        self.assertIsNone(kwargs["password"])

    def test_invalid_values_are_rejected(self):
        missing = os.path.join(tempfile.gettempdir(), "khong-co-tep.json")
        for environ in ({"DB_AUTH_MODE": "abc"}, {"DB_CONNECT_TIMEOUT": "nhanh"},
                        {"DB_MAX_CONNECTIONS": "0"}, {"DB_TRUST_SERVER_CERTIFICATE": "co le"}):
            with self.assertRaises(DatabaseConfigError):
                DatabaseSettings.load(missing, environ=environ)

    def test_save_and_reload(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "database.json")
            DatabaseSettings(server="srv", database="db", username="u", password="p@ss").save(path)
            with open(path, encoding="utf-8") as stream:
                self.assertNotIn("p@ss", stream.read())
            self.assertEqual(DatabaseSettings.load(path, environ={}).password, "p@ss")


class SqlServerSessionTests(unittest.TestCase):
    def test_quoting(self):
        self.assertEqual(quote_identifier("My]DB"), "[My]]DB]")
        self.assertEqual(quote_literal("O'Brien"), "N'O''Brien'")
        self.assertEqual(odbc_value("a;b}c"), "{a;b}}c}")
        with self.assertRaises(ValueError):
            odbc_value("a\x00b")

    def test_sql_errors_are_explained(self):
        login = pyodbc.Error("28000", "[28000] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]"
                                      "Login failed for user 'app'. (18456) (SQLDriverConnect)")
        self.assertEqual(sql_error_numbers(login), [18456])
        text = describe_sql_error(login)
        self.assertIn("Đăng nhập bị từ chối", text)
        self.assertIn("Login failed for user 'app'", text)       # giữ lại chi tiết gốc để tra cứu
        self.assertNotIn("[Microsoft]", text)                    # nhưng bỏ các tiền tố lặp của ODBC

        cases = {
            "Không mở được cơ sở dữ liệu": pyodbc.Error(
                "42000", "[42000] Cannot open database \"X\" requested by the login. (4060)"),
            "Không kết nối được tới máy chủ": pyodbc.Error(
                "08001", "[08001] Named Pipes Provider: Could not open a connection to SQL Server [53]."),
            "chứng chỉ": pyodbc.Error(
                "08001", "[08001] SSL Provider: The certificate chain was issued by an authority "
                         "that is not trusted."),
            "ODBC Driver": pyodbc.Error(
                "IM002", "[IM002] Data source name not found and no default driver specified (0)"),
            "không đủ quyền": pyodbc.Error(
                "42000", "[42000] The EXECUTE permission was denied on the object 'xp_readerrorlog'. (229)"),
        }
        for expected, error in cases.items():
            self.assertIn(expected.lower(), describe_sql_error(error).lower(), error)
        self.assertLess(len(describe_sql_error(RuntimeError("x" * 2000))), 400)   # thông báo dài được cắt

    def test_connection_string(self):
        windows = SqlConnectionInfo(driver="ODBC Driver 18 for SQL Server", server=".\\SQLEXPRESS")
        text = windows.connection_string()
        self.assertIn("DRIVER={ODBC Driver 18 for SQL Server};", text)
        self.assertIn("Trusted_Connection=Yes;", text)
        self.assertIn("DATABASE={master};", text)

        sql = SqlConnectionInfo(driver="D", server="s", auth_mode="sql", username="sa", password="p;w}d")
        text = sql.connection_string("MyDb")
        self.assertIn("UID={sa};", text)
        self.assertIn("PWD={p;w}}d};", text)
        self.assertIn("DATABASE={MyDb};", text)
        self.assertNotIn("p;w}d", repr(sql))                    # Mật khẩu không lộ qua repr

    def test_requires_connection_first(self):
        session = SqlServerSession()
        self.assertFalse(session.is_configured)
        with self.assertRaises(NotConnectedError):
            session.query("SELECT 1")
        with self.assertRaises(NotConnectedError):
            session.execute("SELECT 1")


class CronToSchtasksTests(unittest.TestCase):
    def test_supported_patterns(self):
        self.assertEqual(cron_to_schtasks_args("*/15 * * * *"),
                         {"type": "MINUTE", "st": "00:01", "mo": "15", "du": "24:00"})
        self.assertEqual(cron_to_schtasks_args("30 0 * * *"), {"type": "DAILY", "st": "00:30"})
        self.assertEqual(cron_to_schtasks_args("0 0 * * 0"),
                         {"type": "WEEKLY", "st": "00:00", "dlist": "SUN"})
        self.assertEqual(cron_to_schtasks_args("30 0 * * 1-6")["dlist"], "MON,TUE,WED,THU,FRI,SAT")
        self.assertEqual(cron_to_schtasks_args("5 7 * * MON,WED,FRI")["dlist"], "MON,WED,FRI")
        self.assertEqual(cron_to_schtasks_args("0 2 1 * *"), {"type": "MONTHLY", "st": "02:00", "dom": "1"})

    def test_rejected_patterns(self):
        for expression in ("", "0 0 * *", "*/0 * * * *", "0 2 1,15 * *", "0 2 40 * *",
                           "0 */2 * * *", "a b * * *", "0 0 * * XYZ"):
            with self.assertRaises(ValueError, msg=expression):
                cron_to_schtasks_args(expression)


class TaskXmlTests(unittest.TestCase):
    """Tác vụ sao lưu được tạo từ XML: không còn giới hạn 261 ký tự, lịch không phụ thuộc nửa đêm."""

    @staticmethod
    def parse(xml_text):
        import xml.etree.ElementTree as ET
        root = ET.fromstring(xml_text.split("?>", 1)[1])
        namespace = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
        return root, namespace

    def test_long_arguments_and_special_characters(self):
        from gui.backup_page.schedule_frame import SCHTASKS_TR_MAX_LENGTH, build_task_xml
        arguments = subprocess.list2cmdline(
            ["-File", "C:\\Thư mục dài có dấu cách\\Backup-Db.ps1", "-Database", "A&B<C>"] * 10)
        self.assertGreater(len(arguments), SCHTASKS_TR_MAX_LENGTH)
        root, ns = self.parse(build_task_xml("30 0 * * 1-6", "powershell.exe", arguments, "DOMAIN\\user",
                                             now=datetime(2026, 12, 6, 17, 0)))
        self.assertEqual(root.find("t:Actions/t:Exec/t:Arguments", ns).text, arguments)
        self.assertEqual(root.find("t:Principals/t:Principal/t:UserId", ns).text, "DOMAIN\\user")
        days = [child.tag.split("}")[1] for child in root.find(".//t:DaysOfWeek", ns)]
        self.assertEqual(days, ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"])
        self.assertEqual(root.find(".//t:StartBoundary", ns).text, "2026-12-06T00:30:00")
        settings = root.find("t:Settings", ns)
        self.assertEqual(settings.find("t:StartWhenAvailable", ns).text, "true")      # chạy bù khi máy thức
        self.assertEqual(settings.find("t:DisallowStartIfOnBatteries", ns).text, "false")
        self.assertEqual(settings.find("t:MultipleInstancesPolicy", ns).text, "IgnoreNew")
        self.assertNotIn("Password>", build_task_xml("30 0 * * *", "a", "b", "u").replace("LogonType>Password", ""))

    def test_every_n_minutes_repeats_indefinitely(self):
        from gui.backup_page.schedule_frame import build_task_xml
        root, ns = self.parse(build_task_xml("*/15 * * * *", "powershell.exe", "-x", "u"))
        trigger = root.find("t:Triggers/t:TimeTrigger", ns)
        self.assertIsNotNone(trigger)                    # không dùng lịch DAILY + /DU 24:00 nữa
        self.assertEqual(trigger.find("t:Repetition/t:Interval", ns).text, "PT15M")
        self.assertIsNone(trigger.find("t:Repetition/t:Duration", ns))

    def test_monthly_and_invalid(self):
        from gui.backup_page.schedule_frame import build_task_xml
        root, ns = self.parse(build_task_xml("0 2 15 * *", "a", "b", "u"))
        self.assertEqual(root.find(".//t:DaysOfMonth/t:Day", ns).text, "15")
        self.assertEqual(len(list(root.find(".//t:Months", ns))), 12)
        with self.assertRaises(ValueError):
            build_task_xml("0 */2 * * *", "a", "b", "u")


class WindowsCommandLineTests(unittest.TestCase):
    def test_normalize_directory_keeps_unc_prefix(self):
        self.assertEqual(normalize_windows_directory("E:/SQL_Backup"), "E:\\SQL_Backup\\")
        self.assertEqual(normalize_windows_directory("E:\\\\SQL_Backup\\\\"), "E:\\SQL_Backup\\")
        self.assertEqual(normalize_windows_directory("\\\\server\\share\\dir"), "\\\\server\\share\\dir\\")
        self.assertEqual(normalize_windows_directory("//server/share"), "\\\\server\\share\\")
        self.assertEqual(normalize_windows_directory("  "), "")

    def test_batch_line_survives_cmd_parsing(self):
        """Dòng lệnh ghi vào tệp .cmd phải tới chương trình đích đúng từng tham số."""
        action = subprocess.list2cmdline([
            "powershell.exe", "-File", "C:\\Thư mục có dấu cách\\Backup-Db.ps1",
            "-Database", "DB & Co", "-SqlPass", "p%a^s&s(1)"])
        arguments = ["/TN", "BK_FULL_DB", "/RP", 'mật "khẩu" 100%', "/TR", action]
        line = escape_for_cmd(subprocess.list2cmdline(arguments), batch_file=True)

        with tempfile.TemporaryDirectory() as folder:
            echo_script = os.path.join(folder, "echo_args.py")
            with open(echo_script, "w", encoding="utf-8") as stream:
                stream.write("import json, sys\nsys.stdout.buffer.write(json.dumps(sys.argv[1:]).encode('utf-8'))\n")
            batch = os.path.join(folder, "run.cmd")
            with open(batch, "w", encoding="utf-8", newline="") as stream:
                stream.write("@echo off\r\nchcp 65001 > nul\r\n")
                stream.write(f'"{sys.executable}" "{echo_script}" {line}\r\n')
            result = subprocess.run(["cmd.exe", "/c", batch], capture_output=True, check=False, timeout=60)
            received = json.loads(result.stdout.decode("utf-8"))
        self.assertEqual(received, arguments)


class ScheduleSpecTests(unittest.TestCase):
    def test_normalize_and_describe(self):
        self.assertEqual(ScheduleSpec(kind="daily", time="7:5").normalized().time, "07:05")
        self.assertEqual(ScheduleSpec(kind="daily", time="07:30").describe(), "Hằng ngày lúc 07:30")
        self.assertEqual(ScheduleSpec(kind="weekly", time="08:00", weekdays=(4, 0, 0)).describe(),
                         "Thứ 2, Thứ 6 lúc 08:00")
        self.assertEqual(ScheduleSpec(kind="monthly", time="17:00", day=31).describe(),
                         "Ngày 31 hằng tháng lúc 17:00")
        self.assertEqual(ScheduleSpec(kind="interval", interval_minutes=30).describe(), "Mỗi 30 phút")
        self.assertEqual(ScheduleSpec(kind="interval", interval_minutes=120).describe(), "Mỗi 2 giờ")
        roundtrip = ScheduleSpec.from_dict(ScheduleSpec(kind="weekly", time="06:00", weekdays=(2,)).to_dict())
        self.assertEqual(roundtrip, ScheduleSpec(kind="weekly", time="06:00", weekdays=(2,)))

    def test_invalid(self):
        for spec in (ScheduleSpec(kind="yearly"), ScheduleSpec(kind="daily", time="25:00"),
                     ScheduleSpec(kind="weekly", weekdays=()), ScheduleSpec(kind="weekly", weekdays=(9,)),
                     ScheduleSpec(kind="monthly", day=0), ScheduleSpec(kind="interval", interval_minutes=0)):
            with self.assertRaises(ScheduleError):
                spec.normalized()
        with self.assertRaises(ScheduleError):
            ScheduleSpec.from_dict("khong phai dict")


class TaskManagerTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.config_path = os.path.join(self.tempdir.name, "tasks.json")
        self.scheduler = JobScheduler(state_path=os.path.join(self.tempdir.name, "state.json"),
                                      catch_up_delay_seconds=0, max_wait_seconds=0.02)
        self.scheduler.start()
        self.runs = []

    def tearDown(self):
        self.scheduler.shutdown(wait=True, timeout=2)
        self.tempdir.cleanup()

    def definition(self, **overrides) -> TaskDefinition:
        def handler(ctx):
            self.runs.append(ctx.param("to"))
            if ctx.param("to") == "loi":
                raise RuntimeError("gửi thất bại")
            return "xong"

        options = dict(key="t.mail", title="Gửi thư", description="mô tả", handler=handler,
                       default_schedule=ScheduleSpec(kind="daily", time="07:00"), default_enabled=False,
                       parameters=(TaskParameter("to", "Người nhận", required=True,
                                                 validator=lambda value: None if "@" in value or value == "loi"
                                                 else "không hợp lệ"),))
        options.update(overrides)
        return TaskDefinition(**options)

    def test_register_update_persist_and_reload(self):
        manager = ScheduledTaskManager(self.scheduler, self.config_path)
        changes = []
        manager.add_listener(changes.append)
        manager.register(self.definition())
        status = manager.status("t.mail")
        self.assertFalse(status.enabled)
        self.assertIsNone(status.next_run)
        self.assertEqual(status.schedule_text, "Hằng ngày lúc 07:00")

        # Bật khi thiếu tham số bắt buộc / tham số sai -> từ chối
        with self.assertRaises(ScheduleError):
            manager.update("t.mail", enabled=True)
        with self.assertRaises(ScheduleError):
            manager.update("t.mail", enabled=True, params={"to": "sai"})
        self.assertFalse(manager.status("t.mail").enabled)

        manager.update("t.mail", enabled=True, schedule=ScheduleSpec(kind="interval", interval_minutes=45),
                       params={"to": "a@b.c"})
        status = manager.status("t.mail")
        self.assertTrue(status.enabled)
        self.assertIsNotNone(status.next_run)
        self.assertGreater(status.next_run, datetime.now())
        self.assertEqual(status.params, {"to": "a@b.c"})
        self.assertIn("t.mail", changes)

        # Mở lại "ứng dụng": thiết lập của người dùng được nạp lại từ tệp
        reloaded = ScheduledTaskManager(self.scheduler, self.config_path)
        reloaded.register(self.definition())
        status = reloaded.status("t.mail")
        self.assertTrue(status.enabled)
        self.assertEqual(status.schedule.kind, "interval")
        self.assertEqual(status.schedule.interval_minutes, 45)
        self.assertEqual(status.params["to"], "a@b.c")

    def test_run_now_reports_result_and_errors(self):
        manager = ScheduledTaskManager(self.scheduler, self.config_path)
        manager.register(self.definition())
        manager.update("t.mail", params={"to": "a@b.c"})
        self.assertTrue(manager.run_now("t.mail"))                 # Chạy được cả khi đang tắt
        self.assertTrue(wait_until(lambda: manager.status("t.mail").last_status == "ok"))
        self.assertEqual(manager.status("t.mail").last_message, "xong")

        manager.update("t.mail", params={"to": "loi"})
        self.assertTrue(manager.run_now("t.mail"))
        self.assertTrue(wait_until(lambda: manager.status("t.mail").last_status == "error"))
        self.assertIn("gửi thất bại", manager.status("t.mail").last_message)
        self.assertEqual(self.runs, ["a@b.c", "loi"])

    def test_enabling_does_not_run_missed_occurrence(self):
        """Bật một tác vụ hằng ngày sau giờ hẹn không được làm nó chạy ngay lập tức."""
        manager = ScheduledTaskManager(self.scheduler, self.config_path)
        manager.register(self.definition(parameters=()))
        manager.update("t.mail", enabled=True, schedule=ScheduleSpec(kind="daily", time="00:00"))
        time.sleep(0.25)
        self.assertEqual(self.runs, [])

    def test_unknown_task(self):
        manager = ScheduledTaskManager(self.scheduler, self.config_path)
        with self.assertRaises(KeyError):
            manager.update("khong.co", enabled=True)
        with self.assertRaises(KeyError):
            manager.run_now("khong.co")

    def test_builtin_definitions_are_valid(self):
        from schedule_work.builtin_tasks import builtin_task_definitions, register_builtin_tasks

        manager = ScheduledTaskManager(self.scheduler, self.config_path)
        register_builtin_tasks(manager)
        keys = manager.keys()
        self.assertEqual(len(keys), len(builtin_task_definitions()))
        self.assertEqual(len(set(keys)), len(keys))
        self.assertIn("auth.session_cleanup", keys)
        for status in manager.statuses():
            self.assertTrue(status.title)
            self.assertNotEqual(status.schedule_text, "Lịch không hợp lệ")


if __name__ == "__main__":
    unittest.main()
