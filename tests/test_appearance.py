"""
Kiểm thử gui/appearance.py: ghi nhớ chế độ sáng/tối của người dùng giữa các lần mở phần mềm
(không dựng cửa sổ; tệp cài đặt nằm trong thư mục tạm).

Chạy:  python -m unittest tests.test_appearance -v
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
from gui import appearance


class NormalizeTests(unittest.TestCase):
    def test_normalize_mode(self):
        self.assertEqual(appearance.normalize_mode("Dark"), "dark")
        self.assertEqual(appearance.normalize_mode(" LIGHT "), "light")
        self.assertEqual(appearance.normalize_mode("system"), "system")
        for value in (None, "", "xanh", 5):
            self.assertEqual(appearance.normalize_mode(value), appearance.DEFAULT_APPEARANCE_MODE)
        self.assertEqual(appearance.normalize_mode("xanh", default="Light"), "light")
        self.assertEqual(appearance.normalize_mode("xanh", default="cũng sai"), "dark")

    def test_menu_labels(self):
        self.assertEqual(appearance.menu_values(), ["Dark", "Light", "System"])
        self.assertEqual(appearance.menu_label("light"), "Light")
        # Chữ trong ô chọn đổi ngược lại được thành chế độ
        for label in appearance.menu_values():
            self.assertEqual(appearance.menu_label(appearance.normalize_mode(label)), label)


class StorageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "data" / "ui_settings.json"

    def test_nothing_saved_yet_gives_the_default(self):
        self.assertEqual(appearance.load_mode(self.path), appearance.DEFAULT_APPEARANCE_MODE)

    def test_saved_choice_is_loaded_back(self):
        self.assertTrue(appearance.save_mode("Light", self.path), "thư mục chưa có thì tự tạo")
        self.assertEqual(appearance.load_mode(self.path), "light")
        self.assertTrue(appearance.save_mode("system", self.path))
        self.assertEqual(appearance.load_mode(self.path), "system")
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), {"appearance_mode": "system"})

    def test_other_settings_in_the_file_are_kept(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps({"font_size": 13, "appearance_mode": "dark"}), encoding="utf-8")
        appearance.save_mode("light", self.path)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")),
                         {"font_size": 13, "appearance_mode": "light"})

    def test_broken_or_unexpected_files_fall_back_to_the_default(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{hỏng", encoding="utf-8")
        with self.assertLogs("gui.appearance", level="WARNING"):
            self.assertEqual(appearance.load_mode(self.path), appearance.DEFAULT_APPEARANCE_MODE)
        self.path.write_text(json.dumps(["không", "phải", "dict"]), encoding="utf-8")
        self.assertEqual(appearance.load_mode(self.path), appearance.DEFAULT_APPEARANCE_MODE)
        self.path.write_text(json.dumps({"appearance_mode": "tím"}), encoding="utf-8")
        self.assertEqual(appearance.load_mode(self.path), appearance.DEFAULT_APPEARANCE_MODE)
        # Lưu đè lên tệp hỏng vẫn được
        self.assertTrue(appearance.save_mode("light", self.path))
        self.assertEqual(appearance.load_mode(self.path), "light")

    def test_file_with_bom_is_read(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(b"\xef\xbb\xbf" + json.dumps({"appearance_mode": "light"}).encode("utf-8"))
        self.assertEqual(appearance.load_mode(self.path), "light")

    def test_unwritable_location_is_reported_not_raised(self):
        self.path.parent.mkdir(parents=True)
        self.path.mkdir()       # "tệp" đích lại là một thư mục: không ghi được
        with self.assertLogs("gui.appearance", level="WARNING"):
            self.assertFalse(appearance.save_mode("light", self.path))


class ApplyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "ui_settings.json"
        patcher = mock.patch.object(appearance.ctk, "set_appearance_mode")
        self.set_appearance_mode = patcher.start()
        self.addCleanup(patcher.stop)

    def test_set_mode_applies_and_remembers(self):
        self.assertEqual(appearance.set_mode("Light", path=self.path), "light")
        self.set_appearance_mode.assert_called_once_with("light")
        self.assertEqual(appearance.load_mode(self.path), "light")

    def test_set_mode_without_remembering(self):
        self.assertEqual(appearance.set_mode("light", remember=False, path=self.path), "light")
        self.assertFalse(self.path.exists())

    def test_apply_saved_mode_at_startup(self):
        self.assertEqual(appearance.apply_saved_mode(self.path), appearance.DEFAULT_APPEARANCE_MODE)
        appearance.save_mode("light", self.path)
        self.assertEqual(appearance.apply_saved_mode(self.path), "light")
        self.assertEqual([call.args[0] for call in self.set_appearance_mode.call_args_list],
                         [appearance.DEFAULT_APPEARANCE_MODE, "light"])

    def test_default_location_is_the_per_user_data_folder(self):
        with mock.patch.object(appearance, "data_path", return_value=self.path) as data_path:
            self.assertEqual(appearance.settings_path(), self.path)
        data_path.assert_called_once_with(appearance.FILE_PATH["UI_SETTINGS"], for_write=True)


if __name__ == "__main__":
    unittest.main()
