"""
Kiểm thử các công cụ "sửa thông số rồi chạy" trong thư mục tools:
  tools/embed_secrets.py    nhúng khóa bí mật vào exe
  tools/embed_db_config.py  nhúng cấu hình kết nối CSDL vào exe
  tools/_runner.py          phần dùng chung (chạy bằng .venv_source, giữ cửa sổ)

Mọi kiểm thử ghi vào thư mục tạm, không đụng src/core và không hỏi bàn phím thật.

Chạy:  python -m unittest tests.test_secret_tools -v
"""
import io
import os
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

# pylint: disable=wrong-import-position
import _runner
import embed_db_config
import embed_secrets
from services import db_embedded_config, secret_store


def load_module_from(path: Path):
    """Biên dịch thẳng tệp nhúng vừa sinh ra (không dùng bytecode cũ trong __pycache__)."""
    module = types.ModuleType("embedded_under_test")
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), module.__dict__)  # pylint: disable=exec-used
    return module


class ToolTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def settings(self, module, **values):
        """Thay tạm các thông số ở đầu tệp công cụ (tự trả lại sau mỗi kiểm thử)."""
        for name, value in values.items():
            self.assertTrue(hasattr(module, name), f"{module.__name__} không có thông số {name}")
            patcher = mock.patch.object(module, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    @staticmethod
    def run_quietly(function, *args, **kwargs):
        output = io.StringIO()
        with redirect_stdout(output):
            result = function(*args, **kwargs)
        return result, output.getvalue()


class EmbedSecretsTests(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.embedded_file = self.folder / "_embedded_secrets.py"
        self.embedded_module = None
        for target, replacement in (("EMBEDDED_FILE", self.embedded_file),
                                    ("_embedded_module", lambda: self.embedded_module)):
            patcher = mock.patch.object(secret_store, target, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_shipped_settings_are_valid(self):
        """Thông số đi kèm mẫu: chỉ có TÊN khóa, không có giá trị; mọi tên hợp lệ."""
        self.assertEqual(embed_secrets.ACTION, "create")
        names = embed_secrets.check_settings()
        self.assertIn("PASSWORD_EMAIL_SENDER", names)
        self.assertTrue(set(embed_secrets.OPTIONAL_NAMES) <= set(names))
        self.assertNotIn("PASSWORD_EMAIL_SENDER", embed_secrets.VISIBLE_NAMES, "Mật khẩu không được hiện khi gõ")
        source = (ROOT / "tools" / "embed_secrets.py").read_text(encoding="utf-8")
        self.assertNotRegex(source, r"(?im)^\s*(password|secret|token)\w*\s*=\s*[\"'][^\"']+[\"']")

    def test_collect_takes_environment_then_asks(self):
        asked = []

        def hidden(prompt):
            asked.append(("hidden", prompt))
            return "mat-khau"

        def visible(prompt):
            asked.append(("visible", prompt))
            return "  gmail  "

        values, output = self.run_quietly(
            embed_secrets.collect_values, ["EMAIL_SERVICES", "EMAIL_SENDER", "PASSWORD_EMAIL_SENDER"],
            use_env=True, visible=["EMAIL_SERVICES", "EMAIL_SENDER"],
            from_env={"EMAIL_SENDER": "a@b.vn"}.get, ask_hidden=hidden, ask_visible=visible)
        self.assertEqual(values, {"EMAIL_SERVICES": "gmail", "EMAIL_SENDER": "a@b.vn", "PASSWORD_EMAIL_SENDER": "mat-khau"})
        self.assertEqual([kind for kind, _prompt in asked], ["visible", "hidden"])
        self.assertIn("EMAIL_SENDER: lấy từ biến môi trường", output)
        self.assertNotIn("a@b.vn", output)
        self.assertNotIn("mat-khau", output)

    def test_collect_can_ignore_environment(self):
        values, _output = self.run_quietly(
            embed_secrets.collect_values, ["API_KEY"], use_env=False, from_env={"API_KEY": "tu-env"}.get,
            ask_hidden=lambda _prompt: "go-tay")
        self.assertEqual(values, {"API_KEY": "go-tay"})

    def test_collect_optional_and_required(self):
        values, output = self.run_quietly(
            embed_secrets.collect_values, ["OTP_HMAC_KEY", "API_KEY"], use_env=True, optional=["OTP_HMAC_KEY"],
            from_env={"API_KEY": "x"}.get, ask_hidden=lambda _prompt: "")
        self.assertEqual(values, {"API_KEY": "x"})
        self.assertIn("bỏ qua", output)
        with self.assertRaisesRegex(SystemExit, "API_KEY"):
            self.run_quietly(embed_secrets.collect_values, ["API_KEY"], use_env=True, from_env={}.get,
                             ask_hidden=lambda _prompt: "")

    def test_bad_settings_are_explained(self):
        self.settings(embed_secrets, ACTION="tao")
        with self.assertRaisesRegex(SystemExit, "ACTION"):
            embed_secrets.main()
        self.settings(embed_secrets, ACTION="create", SECRET_NAMES=["ten sai"])
        with self.assertRaisesRegex(SystemExit, "SECRET_NAMES"):
            embed_secrets.main()
        self.settings(embed_secrets, SECRET_NAMES=[])
        with self.assertRaisesRegex(SystemExit, "SECRET_NAMES"):
            embed_secrets.main()
        self.assertFalse(self.embedded_file.exists())

    def test_create_show_remove_end_to_end(self):
        self.settings(embed_secrets, ACTION="create", SECRET_NAMES=["API_KEY", "API_URL", "API_KEY"],
                      OPTIONAL_NAMES=[], USE_ENV_VALUES=True, VISIBLE_NAMES=["API_URL"])
        environment = {"API_KEY": "GIA-TRI-BI-MAT", "API_URL": "http://may-chu:8000"}
        with mock.patch("core.env.env_secret", lambda name, default=None: environment.get(name, default)):
            code, output = self.run_quietly(embed_secrets.main)
        self.assertEqual(code, 0)
        self.assertNotIn("GIA-TRI-BI-MAT", output)
        self.assertIn("API_KEY, API_URL", output)
        text = self.embedded_file.read_text(encoding="utf-8")
        self.assertNotIn("GIA-TRI-BI-MAT", text)
        self.assertNotIn("may-chu", text)

        # Coi như tệp vừa sinh đã nằm trong chương trình: phần mềm đọc lại được đúng giá trị
        self.embedded_module = load_module_from(self.embedded_file)
        with mock.patch.object(secret_store, "env_secret", lambda name, default=None: default), \
                mock.patch.object(secret_store, "user_store_path", lambda: self.folder / "khong-co.json"), \
                mock.patch.object(secret_store, "machine_store_path", lambda: self.folder / "khong-co-2.json"):
            self.assertEqual(secret_store.get_secret("API_KEY"), "GIA-TRI-BI-MAT")
            self.settings(embed_secrets, ACTION="show")
            code, output = self.run_quietly(embed_secrets.main)
        self.assertEqual(code, 0)
        self.assertIn("API_KEY", output)
        self.assertIn(secret_store.SOURCE_LABELS[secret_store.SOURCE_EMBEDDED], output)
        self.assertNotIn("GIA-TRI-BI-MAT", output)

        self.settings(embed_secrets, ACTION="remove")
        code, output = self.run_quietly(embed_secrets.main)
        self.assertEqual(code, 0)
        self.assertFalse(self.embedded_file.exists())
        self.assertIn("Chưa có tệp nhúng", self.run_quietly(embed_secrets.main)[1])

    def test_create_reports_names_dropped_since_last_time(self):
        secret_store.create_embedded_secrets({"OLD_KEY": "x", "API_KEY": "y"}, target=self.embedded_file)
        self.embedded_module = load_module_from(self.embedded_file)
        self.settings(embed_secrets, ACTION="create", SECRET_NAMES=["API_KEY"], OPTIONAL_NAMES=[], USE_ENV_VALUES=True)
        with mock.patch("core.env.env_secret", lambda name, default=None: "moi"):
            _code, output = self.run_quietly(embed_secrets.main)
        self.assertIn("Không còn trong tệp nhúng so với lần trước: OLD_KEY", output)


class EmbedDatabaseConfigTests(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.embedded_file = self.folder / "_embedded_db.py"
        self.embedded_module = None
        for target, replacement in (("EMBEDDED_FILE", self.embedded_file),
                                    ("_embedded_module", lambda: self.embedded_module)):
            patcher = mock.patch.object(db_embedded_config, target, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.settings(embed_db_config, SERVER="MAY-CHU\\SQL2022", DATABASE="UngDung", AUTH_MODE="sql",
                      USERNAME="app_runtime", LOCKED=True, DRIVER=None, TRUST_SERVER_CERTIFICATE=None,
                      CONNECT_TIMEOUT=None, QUERY_TIMEOUT=None, MAX_CONCURRENT_CONNECTIONS=None,
                      ACQUIRE_TIMEOUT=None, APPLICATION_NAME=None)

    def test_shipped_settings_hold_no_server_or_account(self):
        """Mẫu không được mang sẵn máy chủ/tài khoản thật; mật khẩu không bao giờ là một thông số trong tệp."""
        source = (ROOT / "tools" / "embed_db_config.py").read_text(encoding="utf-8")
        self.assertRegex(source, r'(?m)^SERVER = ""$')
        self.assertRegex(source, r'(?m)^USERNAME = ""$')
        self.assertNotRegex(source, r"(?m)^PASSWORD\s*=")

    def test_settings_become_field_values(self):
        self.settings(embed_db_config, SERVER="  MAY-CHU  ", CONNECT_TIMEOUT=7, TRUST_SERVER_CERTIFICATE=True)
        self.assertEqual(embed_db_config.settings_values(), {
            "server": "MAY-CHU", "database": "UngDung", "auth_mode": "sql", "username": "app_runtime",
            "trust_server_certificate": True, "connect_timeout": 7})

    def test_password_is_asked_or_taken_from_environment(self):
        values = embed_db_config.checked_values(embed_db_config.settings_values(), environ={},
                                                ask_password=lambda _prompt: "Mat-khau-1")
        self.assertEqual((values["server"], values["username"], values["password"]),
                         ("MAY-CHU\\SQL2022", "app_runtime", "Mat-khau-1"))
        values = embed_db_config.checked_values(
            embed_db_config.settings_values(), environ={embed_db_config.PASSWORD_VARIABLE: "Tu-bien"},
            ask_password=lambda _prompt: self.fail("Có biến môi trường thì không được hỏi"))
        self.assertEqual(values["password"], "Tu-bien")

    def test_windows_authentication_needs_no_password(self):
        self.settings(embed_db_config, AUTH_MODE="windows", USERNAME="")
        values = embed_db_config.checked_values(
            embed_db_config.settings_values(), environ={},
            ask_password=lambda _prompt: self.fail("Xác thực Windows thì không hỏi mật khẩu"))
        self.assertEqual(values["auth_mode"], "windows")
        self.assertFalse(values.get("password"))

    def test_missing_or_wrong_settings_are_explained(self):
        cases = (({"SERVER": ""}, "SERVER"), ({"DATABASE": ""}, "DATABASE"), ({"USERNAME": ""}, "USERNAME"),
                 ({"AUTH_MODE": "kerberos"}, "AUTH_MODE"))
        for changes, message in cases:
            with self.subTest(changes=changes), mock.patch.multiple(embed_db_config, **changes):
                with self.assertRaisesRegex(SystemExit, message):
                    embed_db_config.checked_values(embed_db_config.settings_values(), environ={},
                                                   ask_password=lambda _prompt: "x")
        with self.assertRaisesRegex(SystemExit, "mật khẩu"):
            embed_db_config.checked_values(embed_db_config.settings_values(), environ={},
                                           ask_password=lambda _prompt: "")
        self.settings(embed_db_config, ACTION="tao")
        with self.assertRaisesRegex(SystemExit, "ACTION"):
            embed_db_config.main()

    def test_create_show_remove_end_to_end(self):
        self.settings(embed_db_config, ACTION="create")
        with mock.patch.dict(os.environ, {embed_db_config.PASSWORD_VARIABLE: "MAT-KHAU-SQL"}):
            code, output = self.run_quietly(embed_db_config.main)
        self.assertEqual(code, 0)
        self.assertNotIn("MAT-KHAU-SQL", output)
        self.assertIn("********", output)
        self.assertIn("ĐÃ KHÓA", output)
        text = self.embedded_file.read_text(encoding="utf-8")
        self.assertNotIn("MAT-KHAU-SQL", text)
        self.assertNotIn("app_runtime", text)
        self.assertIn("LOCKED = True", text)

        self.embedded_module = load_module_from(self.embedded_file)
        loaded = db_embedded_config.load_embedded_config()
        self.assertEqual((loaded["server"], loaded["database"], loaded["username"], loaded["password"], loaded["locked"]),
                         ("MAY-CHU\\SQL2022", "UngDung", "app_runtime", "MAT-KHAU-SQL", True))

        self.settings(embed_db_config, ACTION="show")
        code, output = self.run_quietly(embed_db_config.main)
        self.assertEqual(code, 0)
        self.assertIn("app_runtime", output)
        self.assertNotIn("MAT-KHAU-SQL", output)

        self.settings(embed_db_config, ACTION="remove")
        self.assertEqual(self.run_quietly(embed_db_config.main)[0], 0)
        self.assertFalse(self.embedded_file.exists())
        self.assertIn("Chưa có cấu hình nhúng", self.run_quietly(embed_db_config.main)[1])

    def test_show_without_embedded_config(self):
        self.settings(embed_db_config, ACTION="show")
        code, output = self.run_quietly(embed_db_config.main)
        self.assertEqual(code, 0)
        self.assertIn("Chưa có cấu hình nhúng", output)


class RunnerTests(unittest.TestCase):
    def test_paths(self):
        self.assertEqual(_runner.ROOT, ROOT)
        self.assertEqual(_runner.SRC, ROOT / "src")
        self.assertEqual(_runner.VENV_PYTHON, ROOT / ".venv_source" / "Scripts" / "python.exe")

    def test_needs_project_python(self):
        with tempfile.TemporaryDirectory() as folder:
            venv_python = Path(folder) / "python.exe"
            with mock.patch.object(_runner, "VENV_PYTHON", venv_python):
                self.assertFalse(_runner.needs_project_python(), "Chưa có môi trường ảo thì chạy luôn")
                venv_python.write_bytes(b"")
                self.assertTrue(_runner.needs_project_python(), "Có môi trường ảo mà đang chạy bằng Python khác")
            with mock.patch.object(_runner, "VENV_PYTHON", Path(sys.executable)):
                self.assertFalse(_runner.needs_project_python())

    def run_main(self, main, argv=("tool.py", "--no-pause")):
        errors = io.StringIO()
        with mock.patch.object(_runner, "needs_project_python", lambda: False), \
                mock.patch.object(sys, "argv", list(argv)), \
                mock.patch.object(sys, "stdout", io.StringIO()), redirect_stderr(errors):
            with self.assertRaises(SystemExit) as stop:
                _runner.run(main, "tool.py")
        return stop.exception.code, errors.getvalue()

    def test_exit_code_and_explained_stop(self):
        self.assertEqual(self.run_main(lambda: 0)[0], 0)
        self.assertEqual(self.run_main(lambda: 3)[0], 3)

        def stop_with_message():
            raise SystemExit("Chưa điền SERVER")

        code, errors = self.run_main(stop_with_message)
        self.assertEqual(code, 1)
        self.assertIn("Chưa điền SERVER", errors)

        def interrupted():
            raise KeyboardInterrupt

        self.assertEqual(self.run_main(interrupted)[0], 1)

    def test_unexpected_error_is_printed_and_becomes_exit_code_1(self):
        def broken():
            raise RuntimeError("hỏng giữa chừng")

        code, errors = self.run_main(broken)
        self.assertEqual(code, 1)
        self.assertIn("RuntimeError: hỏng giữa chừng", errors)

    def test_window_stays_open_after_an_unexpected_error(self):
        """Nhấp đúp (có bàn phím, không có --no-pause): lỗi ngoài dự kiến vẫn phải chờ Enter rồi mới đóng."""
        prompts = []

        def broken():
            raise RuntimeError("hỏng giữa chừng")

        keyboard = mock.Mock()
        keyboard.isatty.return_value = True
        with mock.patch.object(_runner, "needs_project_python", lambda: False), \
                mock.patch.object(sys, "argv", ["tool.py"]), mock.patch.object(sys, "stdin", keyboard), \
                mock.patch.object(sys, "stdout", io.StringIO()), redirect_stderr(io.StringIO()), \
                mock.patch("builtins.input", side_effect=lambda prompt="": prompts.append(prompt)):
            with self.assertRaises(SystemExit) as stop:
                _runner.run(broken, "tool.py")
        self.assertEqual(stop.exception.code, 1)
        self.assertEqual(len(prompts), 1, "phải chờ Enter đúng một lần trước khi đóng cửa sổ")

    def test_reruns_itself_with_project_python(self):
        calls = []

        def fake_call(command, env=None):
            calls.append((command, env))
            return 7

        with mock.patch.object(_runner, "needs_project_python", lambda: True), \
                mock.patch.object(_runner.subprocess, "call", fake_call), \
                mock.patch.object(sys, "argv", ["tool.py", "--no-pause"]), \
                mock.patch.object(sys, "stdout", io.StringIO()):
            with self.assertRaises(SystemExit) as stop:
                _runner.run(lambda: self.fail("Không được chạy main bằng Python sai"), "D:/du-an/tools/tool.py")
        self.assertEqual(stop.exception.code, 7)
        (command, env), = calls
        self.assertEqual(command, [str(_runner.VENV_PYTHON), "D:/du-an/tools/tool.py", "--no-pause"])
        self.assertEqual(env["PYTHONIOENCODING"], "utf-8")


if __name__ == "__main__":
    unittest.main()
