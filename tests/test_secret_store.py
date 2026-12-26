"""
Kiểm thử kho khóa bí mật (services/secret_store.py), lệnh quản trị kho của máy (services/secret_cli.py)
và việc email_service lấy thông số từ kho.

Mọi kiểm thử dùng thư mục tạm: KHÔNG ghi vào %APPDATA%, %PROGRAMDATA% hay src/core, không đổi quyền NTFS.
Việc "tệp có do quản trị viên tạo ra không" được giả lập bằng self.trusted (mặc định True).

Chạy:  python -m unittest tests.test_secret_store -v
"""
import io
import json
import os
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
from services import db_machine_config, secret_cli, secret_store
from services.db_machine_config import MACHINE_PREFIX
from utils.secret_box import PROTECTED_PREFIX
from utils.secure_session_store import StoreError

# Tên khóa chỉ dùng trong kiểm thử: chắc chắn không có trong .env của máy lập trình
ALPHA = "UNITTEST_SECRET_ALPHA"
BETA = "UNITTEST_SECRET_BETA"


def load_module_from(path: Path):
    """
    Nạp tệp nhúng vừa sinh ra như một module (thay cho `from core import _embedded_secrets`).
    Biên dịch thẳng từ mã nguồn, không qua bộ nạp của importlib: hai lần sinh tệp trong cùng một giây cho ra
    tệp cùng kích thước, bộ nạp sẽ dùng lại bytecode cũ trong __pycache__ và trả về khóa của lần trước.
    """
    module = types.ModuleType("embedded_secrets_under_test")
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), module.__dict__)  # pylint: disable=exec-used
    return module


class StoreTestCase(unittest.TestCase):
    """Dựng ba kho trong thư mục tạm và tách khỏi biến môi trường của máy."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.user_file = self.folder / "user" / "secrets.json"
        self.machine_file = self.folder / "machine" / "secrets.json"
        self.embedded_file = self.folder / "_embedded_secrets.py"
        self.user_file.parent.mkdir()
        self.embedded_module = None
        self.environment = {}
        self.trusted = True         # kho của máy có do quản trị viên tạo ra không (giả lập chủ sở hữu tệp)
        self.owner_calls = []       # các tệp được đặt chủ sở hữu Administrators sau khi ghi
        for module, target, replacement in (
                (secret_store, "user_store_path", lambda: self.user_file),
                (secret_store, "machine_store_path", lambda: self.machine_file),
                (secret_store, "_embedded_module", lambda: self.embedded_module),
                (secret_store, "env_secret", lambda name, default=None: self.environment.get(name, default)),
                # Không đổi chủ sở hữu của tệp trong thư mục tạm (việc đó cần quyền Administrator)
                (secret_store, "set_admin_owner", self.owner_calls.append),
                (db_machine_config, "is_trusted", lambda path: self.trusted),
                (db_machine_config, "_warned_untrusted", set())):
            patcher = mock.patch.object(module, target, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    def embed(self, values):
        """Tạo tệp nhúng trong thư mục tạm và coi như nó đã nằm trong chương trình."""
        secret_store.create_embedded_secrets(values, target=self.embedded_file)
        self.embedded_module = load_module_from(self.embedded_file)

    def write_machine(self, values, **options):
        return secret_store.write_machine_secrets(values, path=self.machine_file, restrict_access=False, **options)


class NameTests(unittest.TestCase):
    def test_valid_and_invalid_names(self):
        for name in ("AB", "PASSWORD_EMAIL_SENDER", "API_KEY_2", "X" * 64):
            self.assertEqual(secret_store.check_name(name), name)
        for name in ("", "a", "A", "lower_case", "1ABC", "CO DAU", "KHÓA", "A-B", "X" * 65, None, 5):
            with self.assertRaises(secret_store.SecretStoreError, msg=repr(name)):
                secret_store.check_name(name)

    def test_lookup_rejects_invalid_name_instead_of_returning_empty(self):
        with self.assertRaises(secret_store.SecretStoreError):
            secret_store.get_secret("khong hop le")


class LookupTests(StoreTestCase):
    def test_missing_everywhere_returns_default(self):
        self.assertEqual(secret_store.get_secret(ALPHA), "")
        self.assertEqual(secret_store.get_secret(ALPHA, "mac-dinh"), "mac-dinh")
        self.assertFalse(secret_store.has_secret(ALPHA))
        self.assertEqual(secret_store.secret_source(ALPHA), "")
        self.assertEqual(secret_store.describe([ALPHA]), [(ALPHA, "CHƯA ĐƯỢC CẤP")])

    @unittest.skipUnless(os.name == "nt", "DPAPI chỉ có trên Windows")
    def test_priority_env_then_user_then_machine_then_embedded(self):
        self.embed({ALPHA: "nhung", BETA: "nhung-beta"})
        self.assertEqual((secret_store.get_secret(ALPHA), secret_store.secret_source(ALPHA)),
                         ("nhung", secret_store.SOURCE_EMBEDDED))
        self.write_machine({ALPHA: "may"})
        self.assertEqual((secret_store.get_secret(ALPHA), secret_store.secret_source(ALPHA)),
                         ("may", secret_store.SOURCE_MACHINE))
        secret_store.set_user_secret(ALPHA, "nguoi-dung")
        self.assertEqual((secret_store.get_secret(ALPHA), secret_store.secret_source(ALPHA)),
                         ("nguoi-dung", secret_store.SOURCE_USER))
        self.environment[ALPHA] = "bien-moi-truong"
        self.assertEqual((secret_store.get_secret(ALPHA), secret_store.secret_source(ALPHA)),
                         ("bien-moi-truong", secret_store.SOURCE_ENV))
        # include_env=False: bỏ qua biến môi trường, dùng kho đứng kế tiếp
        self.assertEqual(secret_store.get_secret(ALPHA, include_env=False), "nguoi-dung")
        # Khóa khác không bị ảnh hưởng: vẫn lấy từ kho nhúng
        self.assertEqual(secret_store.secret_source(BETA), secret_store.SOURCE_EMBEDDED)
        self.assertEqual(dict(secret_store.describe([ALPHA, BETA])), {
            ALPHA: secret_store.SOURCE_LABELS[secret_store.SOURCE_ENV],
            BETA: secret_store.SOURCE_LABELS[secret_store.SOURCE_EMBEDDED]})

    def test_describe_never_contains_values(self):
        self.embed({ALPHA: "GIA-TRI-BI-MAT"})
        self.assertNotIn("GIA-TRI-BI-MAT", repr(secret_store.describe([ALPHA])))
        self.assertEqual(secret_store.embedded_names(), [ALPHA])


@unittest.skipUnless(os.name == "nt", "DPAPI chỉ có trên Windows")
class UserStoreTests(StoreTestCase):
    def test_value_is_encrypted_on_disk_and_read_back(self):
        path = secret_store.set_user_secret(ALPHA, "Mật-khẩu-1")
        self.assertEqual(path, self.user_file)
        on_disk = json.loads(self.user_file.read_text(encoding="utf-8"))
        self.assertTrue(on_disk[ALPHA].startswith(PROTECTED_PREFIX))
        self.assertNotIn("Mật-khẩu-1", self.user_file.read_text(encoding="utf-8"))
        self.assertEqual(secret_store.get_secret(ALPHA), "Mật-khẩu-1")

    def test_other_keys_are_kept_and_delete_removes_one(self):
        secret_store.set_user_secret(ALPHA, "a")
        secret_store.set_user_secret(BETA, "b")
        self.assertTrue(secret_store.delete_user_secret(ALPHA))
        self.assertFalse(secret_store.delete_user_secret(ALPHA))
        self.assertEqual((secret_store.get_secret(ALPHA), secret_store.get_secret(BETA)), ("", "b"))

    def test_empty_value_and_bad_name_are_refused(self):
        with self.assertRaises(secret_store.SecretStoreError):
            secret_store.set_user_secret(ALPHA, "")
        with self.assertRaises(secret_store.SecretStoreError):
            secret_store.set_user_secret("ten sai", "x")
        self.assertFalse(self.user_file.exists())

    def test_broken_file_is_treated_as_empty(self):
        self.user_file.write_text("{ khong phai json", encoding="utf-8")
        with self.assertLogs(secret_store.logger, "WARNING"):
            self.assertEqual(secret_store.get_secret(ALPHA), "")

    def test_broken_file_is_never_overwritten_by_a_save(self):
        """Tệp có sẵn nhưng không đọc được: thêm/xóa một khóa không được ghi đè làm mất các khóa khác."""
        for broken in ("{ khong phai json", json.dumps(["khong", "phai", "object"])):
            with self.subTest(broken=broken):
                self.user_file.write_text(broken, encoding="utf-8")
                with self.assertRaises(secret_store.SecretStoreError) as caught:
                    secret_store.set_user_secret(ALPHA, "moi")
                self.assertIn(str(self.user_file), str(caught.exception))
                with self.assertRaises(secret_store.SecretStoreError):
                    secret_store.delete_user_secret(ALPHA)
                self.assertEqual(self.user_file.read_text(encoding="utf-8"), broken, "tệp phải còn nguyên")

    def test_plain_text_is_never_saved_when_windows_cannot_encrypt(self):
        with mock.patch.object(secret_store, "protect_text", lambda value, _purpose: value):
            with self.assertRaises(secret_store.SecretStoreError):
                secret_store.set_user_secret(ALPHA, "khong-duoc-luu-dang-thuong")
        self.assertFalse(self.user_file.exists())

    def test_value_encrypted_for_another_purpose_is_ignored(self):
        from utils.secret_box import protect_text
        self.user_file.write_text(json.dumps({ALPHA: protect_text("x", "MucDichKhac")}), encoding="utf-8")
        with self.assertLogs(level="WARNING"):
            self.assertEqual(secret_store.get_secret(ALPHA), "")


@unittest.skipUnless(os.name == "nt", "DPAPI chỉ có trên Windows")
class MachineStoreTests(StoreTestCase):
    def test_values_are_encrypted_with_machine_scope(self):
        path = self.write_machine({ALPHA: "Giá trị 1", BETA: "gia-tri-2"})
        self.assertEqual(path, self.machine_file)
        text = self.machine_file.read_text(encoding="utf-8")
        on_disk = json.loads(text)
        self.assertTrue(all(value.startswith(MACHINE_PREFIX) for value in on_disk.values()))
        self.assertNotIn("gia-tri-2", text)
        self.assertEqual((secret_store.get_secret(ALPHA), secret_store.get_secret(BETA)), ("Giá trị 1", "gia-tri-2"))

    def test_merge_by_default_and_replace_on_request(self):
        self.write_machine({ALPHA: "a"})
        self.write_machine({BETA: "b"})
        self.assertEqual((secret_store.get_secret(ALPHA), secret_store.get_secret(BETA)), ("a", "b"))
        self.write_machine({BETA: "b2"}, replace=True)
        self.assertEqual((secret_store.get_secret(ALPHA), secret_store.get_secret(BETA)), ("", "b2"))

    def test_store_planted_by_an_ordinary_user_is_ignored(self):
        """Người dùng thường tự tạo được tệp trong C:\\ProgramData: tệp của họ không được cấp khóa cho cả máy."""
        self.embed({ALPHA: "gia-tri-nhung"})
        self.machine_file.parent.mkdir()
        self.machine_file.write_text(json.dumps({ALPHA: "http://may-chu-gia", BETA: "cai-san"}), encoding="utf-8")
        self.trusted = False
        with self.assertLogs(db_machine_config.logger, "WARNING") as logs:
            self.assertEqual(secret_store.get_secret(ALPHA), "gia-tri-nhung")      # rơi xuống nguồn kế tiếp
            self.assertEqual(secret_store.get_secret(BETA), "")
        self.assertEqual(len(logs.output), 1, "mỗi tệp chỉ cảnh báo một lần")
        self.assertIn("BỎ QUA", logs.output[0])
        self.assertIn("--provision-secrets", logs.output[0])
        self.assertNotIn("may-chu-gia", logs.output[0])
        self.assertEqual(secret_store.secret_source(ALPHA), secret_store.SOURCE_EMBEDDED)
        # Cùng nội dung đó nhưng do quản trị viên ghi tay thì dùng được
        self.trusted = True
        self.assertEqual(secret_store.get_secret(ALPHA), "http://may-chu-gia")

    def test_planted_store_is_neither_merged_nor_edited(self):
        self.machine_file.parent.mkdir()
        planted = json.dumps({ALPHA: "cai-san"})
        self.machine_file.write_text(planted, encoding="utf-8")
        self.trusted = False
        # Sửa từng khóa = ghi lại tệp bằng quyền quản trị viên, khóa cài sẵn sẽ thành "của quản trị viên"
        with self.assertRaises(secret_store.SecretStoreError) as caught:
            secret_store.remove_machine_secrets([BETA], path=self.machine_file)
        self.assertIn("--remove-machine-secrets", str(caught.exception))
        self.assertEqual(self.machine_file.read_text(encoding="utf-8"), planted, "tệp phải còn nguyên")
        # Cấp thêm khóa: không gộp với tệp cài sẵn
        output = io.StringIO()
        with redirect_stdout(output):
            self.write_machine({BETA: "b"})
        self.assertIn("CẢNH BÁO", output.getvalue())
        self.assertEqual(list(json.loads(self.machine_file.read_text(encoding="utf-8"))), [BETA])
        # Xóa cả kho thì luôn được
        self.machine_file.write_text(planted, encoding="utf-8")
        self.assertEqual(secret_store.remove_machine_secrets(path=self.machine_file), 1)
        self.assertFalse(self.machine_file.exists())

    def test_real_provisioning_prepares_the_folder_and_marks_the_file(self):
        """restrict_access=True (cách chạy thật): chuẩn bị thư mục TRƯỚC khi ghi, đặt chủ sở hữu tệp SAU khi ghi."""
        steps = []

        def prepare(folder):
            steps.append(("thư mục", Path(folder), self.machine_file.exists()))
            Path(folder).mkdir(parents=True, exist_ok=True)

        with mock.patch.object(secret_store, "prepare_machine_folder", prepare), \
                mock.patch.object(secret_store, "set_admin_owner",
                                  lambda path: steps.append(("tệp", Path(path), self.machine_file.exists()))):
            secret_store.write_machine_secrets({ALPHA: "a"}, path=self.machine_file)
            self.assertEqual(steps, [("thư mục", self.machine_file.parent, False), ("tệp", self.machine_file, True)])
            # Xóa một khóa cũng ghi lại tệp (tệp mới): phải đặt lại chủ sở hữu
            secret_store.write_machine_secrets({BETA: "b"}, path=self.machine_file)
            del steps[:]
            self.assertEqual(secret_store.remove_machine_secrets([ALPHA], path=self.machine_file), 1)
            self.assertEqual(steps, [("tệp", self.machine_file, True)])

    def test_a_lock_down_failure_is_a_store_error(self):
        def refuse(_folder):
            raise db_machine_config.MachineConfigError("Không đặt được quyền truy cập")

        with mock.patch.object(secret_store, "prepare_machine_folder", refuse), \
                self.assertRaises(secret_store.SecretStoreError) as caught:
            secret_store.write_machine_secrets({ALPHA: "a"}, path=self.machine_file)
        self.assertIn("Administrator", str(caught.exception))
        self.assertFalse(self.machine_file.exists(), "không khóa được thư mục thì không ghi khóa vào đó")

    def test_remove_named_keys_or_the_whole_store(self):
        self.write_machine({ALPHA: "a", BETA: "b"})
        self.assertEqual(secret_store.remove_machine_secrets([ALPHA, "KHONG_CO"], path=self.machine_file), 1)
        self.assertEqual((secret_store.get_secret(ALPHA), secret_store.get_secret(BETA)), ("", "b"))
        self.assertEqual(secret_store.remove_machine_secrets(path=self.machine_file), 1)
        self.assertFalse(self.machine_file.exists())
        self.assertEqual(secret_store.remove_machine_secrets(path=self.machine_file), 0)

    def test_broken_store_is_kept_unless_replace_is_asked(self):
        self.machine_file.parent.mkdir()
        self.machine_file.write_text("{ khong phai json", encoding="utf-8")
        with self.assertRaises(secret_store.SecretStoreError) as caught:
            self.write_machine({BETA: "b"})
        self.assertIn("--replace", str(caught.exception))
        with self.assertRaises(secret_store.SecretStoreError):
            secret_store.remove_machine_secrets([ALPHA], path=self.machine_file)
        self.assertEqual(self.machine_file.read_text(encoding="utf-8"), "{ khong phai json", "tệp phải còn nguyên")
        # Thay toàn bộ thì không cần đọc tệp cũ
        self.write_machine({BETA: "b"}, replace=True)
        self.assertEqual(secret_store.get_secret(BETA), "b")
        # Xóa cả kho thì tệp hỏng vẫn xóa được
        self.machine_file.write_text("{ khong phai json", encoding="utf-8")
        with self.assertLogs(secret_store.logger, "WARNING"):
            self.assertEqual(secret_store.remove_machine_secrets(path=self.machine_file), 0)
        self.assertFalse(self.machine_file.exists())

    def test_encryption_failure_is_a_store_error_and_writes_nothing(self):
        def broken_dpapi(_value):
            raise StoreError("DPAPI lỗi")

        with mock.patch.object(secret_store, "protect_machine_text", broken_dpapi):
            with self.assertRaises(secret_store.SecretStoreError) as caught:
                self.write_machine({ALPHA: "gia-tri-bi-mat"})
        self.assertIn(ALPHA, str(caught.exception))
        self.assertNotIn("gia-tri-bi-mat", str(caught.exception))
        self.assertFalse(self.machine_file.exists())

    def test_plain_value_typed_by_administrator_still_works(self):
        self.machine_file.parent.mkdir()
        self.machine_file.write_text(json.dumps({ALPHA: "viet-tay"}), encoding="utf-8")
        self.assertEqual(secret_store.get_secret(ALPHA), "viet-tay")

    def test_value_from_another_machine_is_skipped_with_warning(self):
        self.machine_file.parent.mkdir()
        self.machine_file.write_text(json.dumps({ALPHA: MACHINE_PREFIX + "AAAA"}), encoding="utf-8")
        with self.assertLogs(secret_store.logger, "WARNING"):
            self.assertEqual(secret_store.get_secret(ALPHA), "")

    def test_bad_input_writes_nothing(self):
        for values in ({ALPHA: ""}, {"ten sai": "x"}, {ALPHA: 5}):
            with self.assertRaises(secret_store.SecretStoreError):
                self.write_machine(values)
        self.assertFalse(self.machine_file.exists())


class EmbeddedStoreTests(StoreTestCase):
    def test_generated_file_hides_values_and_round_trips(self):
        self.embed({ALPHA: "Mật khẩu có dấu", BETA: "abcd efgh ijkl mnop"})
        text = self.embedded_file.read_text(encoding="utf-8")
        self.assertNotIn("abcd efgh", text)
        self.assertNotIn("Mật khẩu có dấu", text)
        self.assertIn(f"NAMES = ('{ALPHA}', '{BETA}')", text)
        self.assertEqual(secret_store.embedded_names(), [ALPHA, BETA])
        self.assertEqual((secret_store.get_secret(ALPHA), secret_store.get_secret(BETA)),
                         ("Mật khẩu có dấu", "abcd efgh ijkl mnop"))

    def test_each_run_uses_a_new_key(self):
        self.embed({ALPHA: "x"})
        first = (self.embedded_module.KEY, self.embedded_module.BLOB)
        self.embed({ALPHA: "x"})
        self.assertNotEqual(first[0], self.embedded_module.KEY)
        self.assertNotEqual(first[1], self.embedded_module.BLOB)

    def test_tampered_file_gives_nothing_and_logs_error(self):
        self.embed({ALPHA: "x"})
        self.embedded_module.BLOB = self.embedded_module.BLOB[:-4] + "AAAA"
        with self.assertLogs(secret_store.logger, "ERROR"):
            self.assertEqual(secret_store.get_secret(ALPHA), "")

    def test_nothing_embedded(self):
        self.assertEqual(secret_store.embedded_names(), [])
        self.assertEqual(secret_store.get_secret(ALPHA), "")

    def test_bad_input_writes_nothing(self):
        for values in ({}, {ALPHA: ""}, {"ten sai": "x"}):
            with self.assertRaises(secret_store.SecretStoreError):
                secret_store.create_embedded_secrets(values, target=self.embedded_file)
        self.assertFalse(self.embedded_file.exists())

    def test_remove(self):
        self.embed({ALPHA: "x"})
        self.assertTrue(secret_store.remove_embedded_secrets(self.embedded_file))
        self.assertFalse(secret_store.remove_embedded_secrets(self.embedded_file))

    def test_real_embedded_file_is_ignored_by_git(self):
        """Tệp nhúng thật chứa cả khóa giải mã: tuyệt đối không được lọt vào git."""
        root = Path(__file__).resolve().parents[1]
        ignore = (root / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("src/core/_embedded_secrets.py", ignore)
        self.assertEqual(secret_store.EMBEDDED_FILE, root / "src" / "core" / "_embedded_secrets.py")


class CommandLineTests(StoreTestCase):
    """--provision-secrets / --show-machine-secrets / --remove-machine-secrets (chạy bằng exe trên máy người dùng)."""

    def setUp(self):
        super().setUp()
        self.source = self.folder / "secrets_provision.json"
        self.admin = True
        real_write = secret_store.write_machine_secrets
        for target, replacement in (
                ("machine_store_path", lambda: self.machine_file),
                ("_is_admin", lambda: self.admin),
                ("_attach_console", lambda: None),
                # Không đổi quyền NTFS của thư mục tạm
                ("write_machine_secrets", lambda values, **options: real_write(values, restrict_access=False, **options))):
            patcher = mock.patch.object(secret_cli, target, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_cli(self, *argv):
        output = io.StringIO()
        with redirect_stdout(output):
            code = secret_cli.run_cli(argv)
        return code, output.getvalue()

    def write_source(self, data):
        self.source.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def test_wants_cli(self):
        self.assertTrue(secret_cli.wants_cli(["--provision-secrets", "x.json"]))
        self.assertTrue(secret_cli.wants_cli(["--provision-secrets=x.json"]))
        self.assertTrue(secret_cli.wants_cli(["--show-machine-secrets"]))
        self.assertTrue(secret_cli.wants_cli(["--remove-machine-secrets"]))
        self.assertFalse(secret_cli.wants_cli([]))
        self.assertFalse(secret_cli.wants_cli(["--provision-db", "x.json"]))
        self.assertFalse(secret_cli.wants_cli(["--update-self-test"]))

    @unittest.skipUnless(os.name == "nt", "DPAPI chỉ có trên Windows")
    def test_provision_show_and_remove(self):
        self.write_source({ALPHA: "GIA-TRI-A", BETA: "GIA-TRI-B"})
        code, output = self.run_cli("--provision-secrets", str(self.source))
        self.assertEqual(code, 0, output)
        self.assertNotIn("GIA-TRI-A", output)
        self.assertIn("Nhớ xóa", output)
        self.assertTrue(self.source.exists())
        self.assertEqual(secret_store.get_secret(ALPHA), "GIA-TRI-A")

        code, output = self.run_cli("--show-machine-secrets")
        self.assertEqual(code, 0)
        self.assertIn(f"{ALPHA} = ********", output)
        self.assertNotIn("GIA-TRI", output)

        code, output = self.run_cli("--remove-machine-secrets", ALPHA)
        self.assertEqual(code, 0, output)
        self.assertEqual((secret_store.get_secret(ALPHA), secret_store.get_secret(BETA)), ("", "GIA-TRI-B"))
        code, output = self.run_cli("--remove-machine-secrets")
        self.assertEqual(code, 0, output)
        self.assertIn("Đã xóa cả kho", output)
        self.assertFalse(self.machine_file.exists())
        code, output = self.run_cli("--remove-machine-secrets")
        self.assertEqual(code, 0, output)
        self.assertIn("Không có khóa nào để xóa", output)

    def test_planted_store_is_reported_and_can_only_be_removed_whole(self):
        self.machine_file.parent.mkdir()
        self.machine_file.write_text(json.dumps({ALPHA: "cai-san"}), encoding="utf-8")
        self.trusted = False
        code, output = self.run_cli("--show-machine-secrets")
        self.assertEqual(code, 0)
        self.assertIn("CẢNH BÁO", output)
        self.assertIn("BỎ QUA", output)
        self.assertNotIn("cai-san", output)
        code, output = self.run_cli("--remove-machine-secrets", ALPHA)
        self.assertEqual(code, 1, output)
        self.assertIn("LỖI", output)
        self.assertTrue(self.machine_file.exists())
        code, output = self.run_cli("--remove-machine-secrets")
        self.assertEqual(code, 0, output)
        self.assertFalse(self.machine_file.exists())

    def test_removing_a_broken_store_says_what_was_done(self):
        self.machine_file.parent.mkdir()
        self.machine_file.write_text("{ khong phai json", encoding="utf-8")
        code, output = self.run_cli("--remove-machine-secrets", ALPHA)
        self.assertEqual(code, 1, output)
        self.assertIn("LỖI", output)
        self.assertTrue(self.machine_file.exists(), "xóa một khóa trong tệp hỏng thì không được đụng tới tệp")
        with self.assertLogs(secret_store.logger, "WARNING"):
            code, output = self.run_cli("--remove-machine-secrets")
        self.assertEqual(code, 0, output)
        self.assertIn("Đã xóa cả kho", output)
        self.assertNotIn("Không có khóa nào", output)
        self.assertFalse(self.machine_file.exists())

    def test_encryption_failure_is_explained_not_a_traceback(self):
        def broken_dpapi(_value):
            raise StoreError("DPAPI lỗi")

        self.write_source({ALPHA: "gia-tri-bi-mat"})
        with mock.patch.object(secret_store, "protect_machine_text", broken_dpapi):
            code, output = self.run_cli("--provision-secrets", str(self.source))
        self.assertEqual(code, 1, output)
        self.assertIn("LỖI", output)
        self.assertNotIn("gia-tri-bi-mat", output)
        self.assertFalse(self.machine_file.exists())

    @unittest.skipUnless(os.name == "nt", "DPAPI chỉ có trên Windows")
    def test_merge_replace_and_delete_source(self):
        self.write_source({ALPHA: "a"})
        self.assertEqual(self.run_cli("--provision-secrets", str(self.source))[0], 0)
        self.write_source({BETA: "b"})
        self.assertEqual(self.run_cli("--provision-secrets", str(self.source))[0], 0)
        self.assertEqual(secret_cli.stored_names(self.machine_file), [ALPHA, BETA])
        self.write_source({BETA: "b2"})
        code, output = self.run_cli("--provision-secrets", str(self.source), "--replace", "--delete-source")
        self.assertEqual(code, 0, output)
        self.assertEqual(secret_cli.stored_names(self.machine_file), [BETA])
        self.assertFalse(self.source.exists())

    def test_needs_administrator(self):
        self.admin = False
        self.write_source({ALPHA: "a"})
        code, output = self.run_cli("--provision-secrets", str(self.source))
        self.assertEqual(code, secret_cli.EXIT_NEEDS_ADMIN)
        self.assertIn("Administrator", output)
        self.assertFalse(self.machine_file.exists())
        self.assertEqual(self.run_cli("--remove-machine-secrets")[0], secret_cli.EXIT_NEEDS_ADMIN)
        # Xem tên khóa thì ai cũng chạy được
        self.assertEqual(self.run_cli("--show-machine-secrets")[0], 0)

    def test_bad_source_file_is_explained(self):
        cases = ("khong phai json", json.dumps([1]), json.dumps({}), json.dumps({"ten sai": "x"}),
                 json.dumps({ALPHA: ""}), json.dumps({ALPHA: 5}))
        for text in cases:
            with self.subTest(text=text):
                self.source.write_text(text, encoding="utf-8")
                code, output = self.run_cli("--provision-secrets", str(self.source))
                self.assertEqual(code, 1)
                self.assertIn("LỖI", output)
        code, output = self.run_cli("--provision-secrets", str(self.folder / "khong-co.json"))
        self.assertEqual(code, 1)
        self.assertFalse(self.machine_file.exists())

    def test_wrong_arguments_return_usage_error(self):
        with mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(self.run_cli("--provision-secrets")[0], 2)
            self.assertEqual(self.run_cli("--show-machine-secrets", "--remove-machine-secrets")[0], 2)

    def test_main_dispatches_secret_commands(self):
        """src/main.py phải gọi lệnh quản trị kho khóa TRƯỚC khi mở giao diện."""
        source = (Path(__file__).resolve().parents[1] / "src" / "main.py").read_text(encoding="utf-8")
        self.assertIn("secret_cli.wants_cli(sys.argv[1:])", source)
        self.assertLess(source.index("secret_cli.wants_cli(sys.argv[1:])"), source.index("sys.exit(run_app())"))


class EmailFromSecretStoreTests(unittest.TestCase):
    """email_service nạp thông số gửi mail từ kho khóa: người dùng cuối không cần biết mật khẩu hộp thư."""

    def setUp(self):
        from services import email_service
        self.email_service = email_service
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.local_file = Path(folder.name) / "email.json"
        self.store = {"EMAIL_SERVICES": "gmail", "EMAIL_SENDER": "no-reply@congty.vn",
                      "PASSWORD_EMAIL_SENDER": "abcd efgh ijkl mnop"}
        self.calls = []

        def fake_get_secret(name, default="", *, include_env=True):
            self.calls.append((name, include_env))
            return self.store.get(name, default)

        for target, attribute, replacement in (
                (email_service, "data_path", lambda *_args, **_kwargs: self.local_file),
                (email_service, "shipped_data_path", lambda *_args, **_kwargs: None),
                (secret_store, "get_secret", fake_get_secret)):
            patcher = mock.patch.object(target, attribute, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_settings_come_from_the_secret_store(self):
        settings = self.email_service.EmailSettings.load(environ={})
        self.assertIsNone(settings.problem())
        self.assertEqual((settings.service, settings.sender, settings.host), ("gmail", "no-reply@congty.vn",
                                                                             "smtp.gmail.com"))
        self.assertEqual(settings.password, "abcdefghijklmnop")     # Gmail: bỏ dấu cách của mật khẩu ứng dụng
        self.assertNotIn("abcdefghijklmnop", settings.describe())
        self.assertNotIn("abcdefghijklmnop", repr(settings))
        # Kho khóa được hỏi KHÔNG kèm biến môi trường: phần đó email_service tự đọc với ưu tiên cao hơn
        self.assertTrue(self.calls and all(include_env is False for _name, include_env in self.calls))

    def test_environment_wins_over_the_store(self):
        settings = self.email_service.EmailSettings.load(environ={"PASSWORD_EMAIL_SENDER": "tu-bien-moi-truong",
                                                                  "EMAIL_SENDER": "khac@congty.vn"})
        self.assertEqual((settings.password, settings.sender), ("tu-bien-moi-truong", "khac@congty.vn"))

    def test_machine_file_wins_over_the_store(self):
        self.local_file.write_text(json.dumps({"sender": "rieng-may-nay@congty.vn"}), encoding="utf-8")
        settings = self.email_service.EmailSettings.load(environ={})
        self.assertEqual(settings.sender, "rieng-may-nay@congty.vn")
        self.assertEqual(settings.password, "abcdefghijklmnop")

    def test_empty_store_reports_what_is_missing(self):
        self.store.clear()
        problem = self.email_service.EmailSettings.load(environ={}).problem()
        self.assertIn("EMAIL_SENDER", problem)

    def test_explicit_config_path_does_not_touch_the_store(self):
        """Kiểm thử/công cụ truyền config_path thì chỉ đọc đúng tệp đó (không lẫn cấu hình của máy)."""
        self.local_file.write_text(json.dumps({"service": "internal", "sender": "a@b.vn", "host": "mail"}),
                                   encoding="utf-8")
        settings = self.email_service.EmailSettings.load(environ={}, config_path=self.local_file)
        self.assertEqual((settings.service, settings.password), ("internal", ""))
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
