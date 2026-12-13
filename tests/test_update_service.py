"""Kiểm thử phía phần mềm chính của cập nhật tự động (services/update_service.py)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
from services import update_service as us


class UpdateServiceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.install = Path(self._tmp.name)
        (self.install / "Updater.exe").write_bytes(b"")
        (self.install / us.UPDATES_DIR).mkdir()
        patches = [
            mock.patch.object(us, "app_dir", return_value=self.install),
            mock.patch.object(us, "is_frozen", return_value=True),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(self._tmp.cleanup)
        self.service = us.UpdateService(
            us.UpdateConfig("App", "1.0.0", "\\\\server\\releases", "App.exe"), "App", "Updater.exe")

    def _stage(self, **values):
        data = {"version": "1.0.1", "attempts": 0, "force_restart": False, **values}
        (self.install / us.UPDATES_DIR / "staged.json").write_text(json.dumps(data), encoding="utf-8")

    def test_enabled_requires_frozen_updater_and_matching_name(self):
        self.assertTrue(self.service.enabled)
        other = us.UpdateService(self.service.config, "OtherApp")
        self.assertFalse(other.enabled)
        with mock.patch.object(us, "is_frozen", return_value=False):
            self.assertFalse(self.service.enabled)
        (self.install / "Updater.exe").unlink()
        self.assertFalse(self.service.enabled)

    def test_staged_update_only_when_newer(self):
        self.assertIsNone(self.service.staged_update())
        self._stage(force_restart=True)
        staged = self.service.staged_update()
        self.assertEqual(staged.version, "1.0.1")
        self.assertTrue(staged.force_restart)
        self._stage(version="1.0.0")
        self.assertIsNone(self.service.staged_update())
        self._stage(attempts=us.MAX_APPLY_ATTEMPTS)
        self.assertIsNone(self.service.staged_update())

    def test_apply_on_startup_hands_off_to_updater(self):
        self._stage()
        with mock.patch.object(us, "_spawn_detached") as spawn:
            self.assertTrue(us.apply_on_startup(self.service, ["--a"], skip=False))
        command = spawn.call_args.args[0]
        self.assertEqual(command[1], "apply")
        self.assertIn("--wait-pid", command)
        self.assertIn(str(os.getpid()), command)
        self.assertEqual(command[-3:], ["--relaunch", "--", "--a"])

    def test_apply_on_startup_respects_skip_flag(self):
        self._stage()
        with mock.patch.object(us, "_spawn_detached") as spawn:
            self.assertFalse(us.apply_on_startup(self.service, [], skip=True))
        spawn.assert_not_called()

    def test_pop_skip_update_flag(self):
        argv = ["app.exe", us.SKIP_UPDATE_FLAG, "--x"]
        self.assertTrue(us.pop_skip_update_flag(argv))
        self.assertEqual(argv, ["app.exe", "--x"])
        self.assertFalse(us.pop_skip_update_flag(argv))

    def test_config_with_bom_and_exe_name(self):
        path = self.install / "data" / "update_information.json"
        path.parent.mkdir()
        path.write_text(json.dumps({"Update_app": {
            "server": "s", "app_name": "App", "current_version": "1.0.0", "exe_name": "App.exe"}}),
            encoding="utf-8-sig")
        with mock.patch.object(us, "app_file", return_value=path):
            config = us.load_update_config("data/update_information.json")
        self.assertEqual(config.exe_name, "App.exe")

    def test_self_test_flag_matches_updater(self):
        # Hai phía phải dùng cùng một cờ, nếu không Updater sẽ mở giao diện thay vì chạy thử
        updater_apply = Path(__file__).resolve().parents[1] / "update_app" / "updater" / "apply.py"
        if updater_apply.is_file():
            self.assertIn(f'SELF_TEST_FLAG = "{us.SELF_TEST_FLAG}"', updater_apply.read_text(encoding="utf-8"))

    def test_run_self_test(self):
        (self.install / "ok.png").write_bytes(b"")
        with mock.patch.object(us, "find_resource",
                               side_effect=lambda rel: (self.install / rel) if (self.install / rel).exists() else None):
            self.assertEqual(us.run_self_test(["ok.png"], [lambda: object]), 0)
            self.assertEqual(us.run_self_test(["missing.png"]), 1)

            def broken_loader():
                raise ImportError("thiếu module")
            self.assertEqual(us.run_self_test([], [broken_loader]), 1)


if __name__ == "__main__":
    unittest.main()
