"""
Kiểm thử cấu hình kết nối CSDL dùng chung cho cả máy (services/db_machine_config.py).
Dùng thư mục tạm, KHÔNG ghi vào %PROGRAMDATA%. Chủ sở hữu tệp được giả lập (owner_sid), nên kết quả không phụ
thuộc việc chạy kiểm thử bằng tài khoản nào. Riêng AccessCommandTests chạy lệnh icacls thật, chỉ trên thư mục tạm.

Chạy:  python -m unittest tests.test_db_machine_config -v
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
from services import db_machine_config as machine
from services.db_config import DatabaseConfigError, DatabaseSettings
from utils.secure_session_store import StoreError

SOURCE = {"server": "MAY-CHU", "database": "UngDung", "auth_mode": "sql",
          "username": "app_runtime", "password": "Mat-khau-thu-1"}

ADMINISTRATORS = "S-1-5-32-544"
# SID giả của một tài khoản Windows thường (không phải quản trị viên)
SOMEONE = "S-1-5-21-1111111111-2222222222-3333333333-1001"
# Hàm thật, giữ lại để thử trên hệ thống tệp thật trong khi các kiểm thử khác giả lập nó
REAL_OWNER_SID = machine.owner_sid


def make_junction(link: Path, target: Path) -> bool:
    """Tạo liên kết thư mục (junction) link -> target; không cần quyền Administrator. False nếu không tạo được."""
    result = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                            capture_output=True, check=False)
    return result.returncode == 0 and os.path.isjunction(link)


@unittest.skipUnless(os.name == "nt", "DPAPI chỉ có trên Windows")
class MachineConfigTests(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.folder = Path(self._folder.name)
        self.target = self.folder / "machine" / "database.json"
        # Thư mục tạm thuộc về người đang chạy kiểm thử: coi như do quản trị viên tạo ra (TrustTests thử phần này)
        patcher = mock.patch.object(machine, "is_trusted", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)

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

    def _run_cli(self, arguments, **patches):
        """Chạy run_cli() như quản trị viên, với tệp đích nằm trong thư mục tạm. Trả (mã thoát, các dòng đã in)."""
        printed = []
        with mock.patch.object(machine, "_attach_console"), \
                mock.patch.object(machine, "_is_admin", return_value=True), \
                mock.patch.object(machine, "machine_config_path", return_value=self.target), \
                mock.patch.object(machine, "_print", side_effect=printed.append), \
                mock.patch.multiple(machine, **patches):
            return machine.run_cli(arguments), printed

    def test_cli_reports_a_file_that_cannot_be_removed(self):
        """Tệp đang bị chương trình khác giữ: in một dòng LỖI và trả mã 1, không để lộ traceback."""
        code, printed = self._run_cli(
            ["--remove-machine-db"],
            remove_machine_config=mock.Mock(side_effect=PermissionError(13, "Tệp đang được dùng")))
        self.assertEqual(code, 1)
        self.assertEqual(len(printed), 1)
        self.assertTrue(printed[0].startswith(f"LỖI: không xóa được {self.target}"), printed)

    def test_cli_reports_encryption_and_disk_errors_when_provisioning(self):
        for error in (StoreError("Windows không mã hóa được dữ liệu"), OSError(28, "Ổ đĩa đầy")):
            with self.subTest(error=type(error).__name__):
                code, printed = self._run_cli(["--provision-db", str(self._source())],
                                              provision_from_file=mock.Mock(side_effect=error))
                self.assertEqual(code, 1)
                self.assertEqual(len(printed), 1)
                self.assertTrue(printed[0].startswith("LỖI: "), printed)
        self.assertFalse(self.target.exists())

    def test_provisioning_prepares_the_folder_then_marks_the_file(self):
        """Ghi thật (restrict_access=True): chuẩn bị thư mục TRƯỚC khi ghi, đặt chủ sở hữu tệp SAU khi ghi."""
        steps = []

        def prepare(folder):
            steps.append(("thư mục", Path(folder), self.target.exists()))
            Path(folder).mkdir(parents=True, exist_ok=True)

        with mock.patch.object(machine, "prepare_machine_folder", prepare), \
                mock.patch.object(machine, "set_admin_owner",
                                  lambda path: steps.append(("tệp", Path(path), self.target.exists()))):
            machine.provision_from_file(self._source(), target=self.target)
        self.assertEqual(steps, [("thư mục", self.target.parent, False), ("tệp", self.target, True)])


@unittest.skipUnless(os.name == "nt", "Chủ sở hữu tệp (NTFS) chỉ có trên Windows")
class TrustTests(unittest.TestCase):
    """Tệp dùng chung của máy chỉ đáng tin khi do quản trị viên tạo ra, không phải do người dùng thường đặt sẵn."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.machine_folder = self.folder / "machine"
        self.target = self.machine_folder / "database.json"
        # đường dẫn -> SID giả; đường dẫn không nêu ở đây thì coi như của nhóm Administrators
        self.owners = {}
        self.restricted = []
        self.printed = []
        for name, replacement in (
                ("owner_sid", lambda path: self.owners.get(str(path), ADMINISTRATORS)),
                ("_warned_untrusted", set()),
                ("_restrict_access", self.restrict),                # không đổi quyền NTFS của thư mục tạm
                ("_print", self.printed.append)):
            patcher = mock.patch.object(machine, name, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    def restrict(self, folder):
        """Thay cho _restrict_access(): ghi nhận lời gọi; lệnh thật đặt chủ sở hữu thư mục là nhóm Administrators."""
        self.restricted.append(folder)
        self.owners.pop(str(folder), None)

    def own(self, path, sid=SOMEONE):
        """Giả lập: `path` do tài khoản `sid` tạo ra."""
        self.owners[str(path)] = sid

    def plant(self, **extra):
        """Giả lập một người dùng thường tự tạo sẵn thư mục và database.json trước khi quản trị viên cấp."""
        self.machine_folder.mkdir(exist_ok=True)
        self.target.write_text(json.dumps(dict(SOURCE, server="MAY-CHU-GIA", **extra)), encoding="utf-8")
        self.own(self.machine_folder)
        self.own(self.target)

    # ----- nhận biết -----

    def test_owner_lookup_reads_the_real_file_system(self):
        """owner_sid() thật: thư mục Windows thuộc về hệ thống; tệp không có thì trả None."""
        windows = os.environ.get("SystemRoot", r"C:\Windows")
        self.assertIn(REAL_OWNER_SID(windows), machine._TRUSTED_OWNERS)  # pylint: disable=protected-access
        mine = self.folder / "tep.txt"
        mine.write_text("x", encoding="utf-8")
        self.assertRegex(REAL_OWNER_SID(mine), r"^S-1-\d+(-\d+)+$")
        self.assertIsNone(REAL_OWNER_SID(self.folder / "khong-co"))

    def test_only_administrator_owned_objects_are_trusted(self):
        path = self.folder / "tep.json"
        path.write_text("{}", encoding="utf-8")
        for sid in machine._TRUSTED_OWNERS:  # pylint: disable=protected-access
            self.own(path, sid)
            self.assertTrue(machine.is_trusted(path), sid)
        for sid in (SOMEONE, "S-1-5-32-545", "S-1-1-0", None):
            self.own(path, sid)
            self.assertFalse(machine.is_trusted(path), sid)

    def test_a_link_is_never_trusted(self):
        real = self.folder / "that"
        real.mkdir()
        link = self.folder / "lien-ket"
        if not make_junction(link, real):
            self.skipTest("Không tạo được junction trên máy này")
        self.assertTrue(machine.is_trusted(real))
        self.assertFalse(machine.is_trusted(link), "liên kết trỏ đi nơi khác thì không tin, dù chủ sở hữu là ai")

    def test_the_folder_must_be_trusted_too(self):
        self.machine_folder.mkdir()
        self.target.write_text("{}", encoding="utf-8")
        self.assertTrue(machine.is_trusted_file(self.target))
        self.own(self.machine_folder)
        self.assertFalse(machine.is_trusted_file(self.target), "thư mục do người khác tạo")
        self.owners.clear()
        self.own(self.target)
        self.assertFalse(machine.is_trusted_file(self.target), "tệp do người khác tạo")

    # ----- đọc database.json -----

    def test_planted_config_is_still_used_but_warns_once(self):
        """Mặc định (IGNORE_UNTRUSTED_MACHINE_CONFIG = False): giữ cách chạy cũ, chỉ ghi một cảnh báo cho mỗi tệp."""
        self.plant(locked=True)
        with self.assertLogs(machine.logger, "WARNING") as logs:
            values = machine.read_machine_config(self.target)
            self.assertTrue(machine.is_machine_config_locked(self.target))
            machine.read_machine_config(self.target)
        self.assertEqual(values["server"], "MAY-CHU-GIA")
        warnings = [line for line in logs.output if "không do quản trị viên tạo ra" in line]
        self.assertEqual(len(warnings), 1, logs.output)
        self.assertIn("--provision-db", warnings[0])
        self.assertNotIn("BỎ QUA", warnings[0])

    def test_planted_config_is_ignored_when_enforcement_is_on(self):
        self.plant(locked=True)
        with mock.patch.object(machine, "IGNORE_UNTRUSTED_MACHINE_CONFIG", True):
            with self.assertLogs(machine.logger, "WARNING") as logs:
                self.assertEqual(machine.read_machine_config(self.target), {})
                self.assertFalse(machine.is_machine_config_locked(self.target))
            self.assertIn("BỎ QUA", logs.output[0])
            settings, _problem = DatabaseSettings.load_draft(
                self.folder / "khong-co.json", environ={}, machine_path=self.target)
            self.assertNotEqual(settings.server, "MAY-CHU-GIA")
            # Cùng tệp đó nhưng do quản trị viên tạo thì dùng bình thường
            self.owners.clear()
            with self.assertLogs(machine.logger, "WARNING"):       # chỉ còn lời nhắc mật khẩu dạng thường
                self.assertEqual(machine.read_machine_config(self.target)["server"], "MAY-CHU-GIA")
            self.assertTrue(machine.is_machine_config_locked(self.target))

    def test_show_command_warns_about_a_planted_config(self):
        self.plant()
        printed = []
        with mock.patch.object(machine, "_attach_console"), \
                mock.patch.object(machine, "machine_config_path", return_value=self.target), \
                mock.patch.object(machine, "_print", side_effect=printed.append), \
                self.assertLogs(machine.logger, "WARNING"):
            self.assertEqual(machine.run_cli(["--show-machine-db"]), 0)
        self.assertTrue(printed[0].startswith("CẢNH BÁO"), printed)
        self.assertIn("--provision-db", printed[0])
        self.assertNotIn("Mat-khau-thu-1", "\n".join(printed))
        # Tệp hỏng: vẫn phải thấy cảnh báo về chủ sở hữu trước dòng báo lỗi
        self.target.write_text("{ khong phai json", encoding="utf-8")
        del printed[:]
        with mock.patch.object(machine, "_attach_console"), \
                mock.patch.object(machine, "machine_config_path", return_value=self.target), \
                mock.patch.object(machine, "_print", side_effect=printed.append):
            self.assertEqual(machine.run_cli(["--show-machine-db"]), 1)
        self.assertTrue(printed[0].startswith("CẢNH BÁO"), printed)
        self.assertTrue(printed[1].startswith("LỖI"), printed)

    # ----- chuẩn bị thư mục khi cấp -----

    def test_a_new_folder_is_created_and_restricted(self):
        self.assertIsNone(machine.prepare_machine_folder(self.machine_folder))
        self.assertTrue(self.machine_folder.is_dir())
        self.assertEqual(self.restricted, [self.machine_folder])

    def test_a_folder_made_by_an_administrator_is_kept(self):
        self.machine_folder.mkdir()
        (self.machine_folder / "secrets.json").write_text("{}", encoding="utf-8")
        self.assertIsNone(machine.prepare_machine_folder(self.machine_folder))
        self.assertTrue((self.machine_folder / "secrets.json").exists(), "tệp đang có phải còn nguyên")
        self.assertEqual(self.restricted, [self.machine_folder])

    def test_a_folder_made_by_someone_else_is_set_aside(self):
        self.plant()
        aside = machine.prepare_machine_folder(self.machine_folder)
        self.assertEqual(aside, self.folder / ("machine" + machine.UNTRUSTED_SUFFIX))
        self.assertTrue((aside / "database.json").exists(), "thư mục cũ được giữ lại để quản trị viên xem")
        # Cấp một loại sẽ mang cả tệp của loại kia đi theo: phải nói rõ tệp nào vừa bị bỏ lại
        self.assertTrue(self.printed[0].startswith("CẢNH BÁO"), self.printed)
        self.assertIn("database.json", self.printed[1])
        self.assertIn("--provision-db", self.printed[1])
        self.assertEqual(list(self.machine_folder.iterdir()), [], "thư mục mới phải trống")
        self.assertEqual(self.restricted, [self.machine_folder])
        # Lần sau lại gặp thư mục lạ: tên đã dùng thì thêm số
        self.plant()
        self.assertEqual(machine.prepare_machine_folder(self.machine_folder),
                         self.folder / ("machine" + machine.UNTRUSTED_SUFFIX + "1"))

    def test_a_set_aside_folder_that_cannot_be_read_does_not_stop_the_command(self):
        """Thư mục lạ chặn cả quản trị viên đọc bên trong: vẫn gạt đi và tạo thư mục mới, chỉ thiếu dòng báo tệp."""
        self.plant()
        is_file = Path.is_file

        def guarded(path):
            if path.parent.name.endswith(machine.UNTRUSTED_SUFFIX):
                raise PermissionError(13, "Access is denied", str(path))
            return is_file(path)

        with mock.patch.object(Path, "is_file", guarded):
            aside = machine.prepare_machine_folder(self.machine_folder)
        self.assertEqual(aside, self.folder / ("machine" + machine.UNTRUSTED_SUFFIX))
        self.assertEqual(len(self.printed), 1, self.printed)
        self.assertTrue(self.printed[0].startswith("CẢNH BÁO"), self.printed)
        self.assertEqual(list(self.machine_folder.iterdir()), [], "thư mục mới vẫn được tạo")
        self.assertEqual(self.restricted, [self.machine_folder])

    def test_a_link_in_place_of_the_folder_is_set_aside_without_touching_its_target(self):
        elsewhere = self.folder / "noi-khac"
        elsewhere.mkdir()
        (elsewhere / "tai-lieu.txt").write_text("của người khác", encoding="utf-8")
        if not make_junction(self.machine_folder, elsewhere):
            self.skipTest("Không tạo được junction trên máy này")
        aside = machine.prepare_machine_folder(self.machine_folder)
        self.assertTrue(os.path.isjunction(aside), "chính liên kết bị đổi tên, không phải nơi nó trỏ tới")
        self.assertFalse(os.path.isjunction(self.machine_folder))
        self.assertEqual(list(self.machine_folder.iterdir()), [])
        self.assertEqual((elsewhere / "tai-lieu.txt").read_text(encoding="utf-8"), "của người khác")

    def test_a_folder_recreated_behind_our_back_is_checked_again(self):
        """Ai đó tạo lại thư mục ngay sau khi nó bị gạt đi: không được đặt quyền lên thứ họ vừa tạo."""
        self.plant()
        real_mkdir = os.mkdir
        calls = []

        def racing_mkdir(path, *args, **kwargs):
            if Path(path) != self.machine_folder:
                return real_mkdir(path, *args, **kwargs)
            calls.append(path)
            if len(calls) == 1:
                real_mkdir(path)                    # kẻ chen ngang tạo trước ...
                raise FileExistsError(path)         # ... nên lệnh tạo của ta thất bại
            return real_mkdir(path, *args, **kwargs)

        with mock.patch.object(machine.os, "mkdir", racing_mkdir):
            machine.prepare_machine_folder(self.machine_folder)
        self.assertEqual(len(calls), 2)
        asides = sorted(path.name for path in self.folder.iterdir() if machine.UNTRUSTED_SUFFIX in path.name)
        self.assertEqual(asides, ["machine" + machine.UNTRUSTED_SUFFIX, "machine" + machine.UNTRUSTED_SUFFIX + "1"])
        self.assertEqual(self.restricted, [self.machine_folder])

        # Cứ bị tạo lại mãi thì dừng, báo lỗi rõ ràng
        def always_taken(path, *args, **kwargs):
            if Path(path) != self.machine_folder:
                return real_mkdir(path, *args, **kwargs)
            if not os.path.lexists(path):
                real_mkdir(path)
            raise FileExistsError(path)

        self.restricted.clear()
        self.own(self.machine_folder)               # lại là thư mục do người khác tạo
        with mock.patch.object(machine.os, "mkdir", always_taken), \
                self.assertRaises(machine.MachineConfigError):
            machine.prepare_machine_folder(self.machine_folder)
        self.assertEqual(self.restricted, [])

    def test_a_folder_swapped_while_being_locked_down_is_refused(self):
        """Thư mục bị thay bằng liên kết giữa lúc kiểm tra và lúc đặt quyền: dừng lại, không ghi gì vào đó."""
        elsewhere = self.folder / "noi-khac"
        elsewhere.mkdir()
        self.machine_folder.mkdir()

        def swapping_restrict(folder):
            os.rmdir(folder)
            if not make_junction(folder, elsewhere):
                self.skipTest("Không tạo được junction trên máy này")

        with mock.patch.object(machine, "_restrict_access", swapping_restrict), \
                self.assertRaises(machine.MachineConfigError) as caught:
            machine.write_machine_config(SOURCE, path=self.target, restrict_access=True)
        self.assertIn("đã bị thay đổi trong lúc đặt quyền", str(caught.exception))
        self.assertEqual(list(elsewhere.iterdir()), [], "không được ghi tệp vào nơi liên kết trỏ tới")


@unittest.skipUnless(os.name == "nt", "icacls chỉ có trên Windows")
class AccessCommandTests(unittest.TestCase):
    """Các lệnh icacls dùng để khóa thư mục cấu hình chung."""

    def test_only_the_folder_itself_is_changed(self):
        """Không dùng /T: icacls /T đi xuyên qua liên kết thư mục và đổi quyền của nơi liên kết trỏ tới."""
        commands = []

        def fake_run(command, **_options):
            commands.append(command)
            return subprocess.CompletedProcess(command, 0, "", "")

        folder = Path(r"C:\ProgramData\UngDungThu")
        with mock.patch.object(machine.subprocess, "run", fake_run):
            machine._restrict_access(folder)  # pylint: disable=protected-access
        self.assertEqual(len(commands), 3)
        self.assertEqual(commands[0], ["icacls", str(folder), "/setowner", "*S-1-5-32-544", "/L", "/Q"])
        self.assertEqual(commands[1], ["icacls", str(folder), "/reset", "/L", "/Q"])
        self.assertIn("/inheritance:r", commands[2])
        self.assertIn("*S-1-5-32-545:(OI)(CI)RX", commands[2])
        for command in commands:
            self.assertNotIn("/T", command)
            self.assertNotIn("/C", command, "có /C thì icacls trả mã 0 cả khi thất bại")
            self.assertIn("/L", command, "đường dẫn là liên kết tượng trưng thì không được đổi quyền của nơi nó trỏ tới")

    def test_the_real_command_leaves_ordinary_users_read_only(self):
        """Chạy lệnh đặt quyền thật trên thư mục tạm: tiến trình thường xem được nhưng không tạo, không sửa được tệp."""
        if machine._is_admin():  # pylint: disable=protected-access
            self.skipTest("Đang chạy bằng quyền Administrator: không thử được quyền của người dùng thường")
        with tempfile.TemporaryDirectory() as base:
            folder = Path(base) / "machine"
            folder.mkdir()
            existing = folder / "database.json"
            existing.write_text("{}", encoding="utf-8")
            # Quyền cấp RIÊNG từ trước (ở đây: mọi người được toàn quyền) phải bị gỡ, không chỉ quyền kế thừa
            subprocess.run(["icacls", str(folder), "/grant", "*S-1-1-0:(OI)(CI)F", "/Q"],
                           capture_output=True, check=True)
            try:
                # Đổi chủ sở hữu cần quyền Administrator nên bỏ qua bước đó; phần còn lại chạy thật
                with mock.patch.object(machine, "set_admin_owner"):
                    machine._restrict_access(folder)  # pylint: disable=protected-access
                self.assertEqual([path.name for path in folder.iterdir()], ["database.json"])
                self.assertEqual(existing.read_text(encoding="utf-8"), "{}")
                with self.assertRaises(PermissionError):
                    (folder / "secrets.json").write_text("{}", encoding="utf-8")
                with self.assertRaises(PermissionError):        # tệp có sẵn cũng nhận quyền mới của thư mục
                    existing.write_text("{\"server\": \"MAY-CHU-GIA\"}", encoding="utf-8")
                listing = subprocess.run(["icacls", str(folder)], capture_output=True, text=True, check=True).stdout
                entries = [line for line in listing.splitlines() if ":(" in line]
                self.assertEqual(len(entries), 3, listing)      # đúng ba dòng: SYSTEM, Administrators, Users
            finally:
                # Trả lại quyền mặc định để xóa được thư mục tạm (người tạo ra nó luôn được phép đổi quyền)
                subprocess.run(["icacls", str(folder), "/reset", "/T", "/Q"], capture_output=True, check=False)

    def test_a_failing_command_is_reported(self):
        """Chạy icacls thật trên một tệp không tồn tại: phải thành lỗi, không được coi là đã khóa xong."""
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(machine.MachineConfigError) as caught:
                machine.set_admin_owner(Path(folder) / "khong-co-tep-nay")
        self.assertIn("Không đặt được quyền truy cập", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
