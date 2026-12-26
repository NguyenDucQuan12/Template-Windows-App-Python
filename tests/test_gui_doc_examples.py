"""
Chạy thử các VÍ DỤ đi kèm tài liệu (docs/vi_du/...) để mã mẫu trong tài liệu luôn chạy được với mã nguồn
hiện tại. Hiện có: trang "Báo cáo" của docs/HUONG_DAN_THEM_TRANG_DIEU_HUONG.md.

Ví dụ được nạp thẳng từ thư mục docs dưới đúng tên module mà tài liệu hướng dẫn (gui.report_window),
không chép gì vào src. Các kiểm thử này tự bỏ qua khi thư mục ví dụ bị xóa, và khi dự án đã có
src/gui/report_window.py của riêng mình (đã làm theo tài liệu): lúc đó tests/test_gui_report.py lo việc kiểm thử.

Chạy:  python -m unittest tests.test_gui_doc_examples -v
"""
import importlib.util
import sys
import unittest
from pathlib import Path

# Nhập tests.test_gui_smoke trước: tệp đó thêm src vào sys.path
from tests import test_gui_smoke  # noqa: F401  pylint: disable=unused-import

PROJECT_DIR = Path(__file__).resolve().parents[1]
EXAMPLE_DIR = PROJECT_DIR / "docs" / "vi_du" / "them_trang"
ADOPTED_PAGE = PROJECT_DIR / "src" / "gui" / "report_window.py"     # có tệp này = dự án đã chép ví dụ vào dùng


def _load(module_name: str, path: Path):
    """Nạp một tệp .py dưới tên module cho trước (như thể nó đã được chép vào dự án)."""
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(module_name, None)
        raise
    return module


def load_tests(loader, standard_tests, _pattern):
    """unittest gọi hàm này để lấy danh sách kiểm thử của module."""
    page_file = EXAMPLE_DIR / "report_window.py"
    test_file = EXAMPLE_DIR / "test_gui_report.py"
    if not (page_file.is_file() and test_file.is_file()):
        return standard_tests       # không còn thư mục ví dụ: không có gì để chạy
    if ADOPTED_PAGE.is_file():
        # Không nạp bản trong docs đè lên gui.report_window của dự án (kiểm thử của dự án sẽ thử nhầm bản ví dụ)
        return standard_tests
    _load("gui.report_window", page_file)
    example_tests = _load("tests.doc_example_test_gui_report", test_file)
    standard_tests.addTests(loader.loadTestsFromModule(example_tests))
    return standard_tests


class ExampleFilesTests(unittest.TestCase):
    @unittest.skipUnless(EXAMPLE_DIR.is_dir(), "không có thư mục docs/vi_du/them_trang")
    def test_example_icons_exist_in_both_themes(self):
        for name in ("report_light.png", "report_dark.png"):
            self.assertTrue((EXAMPLE_DIR / name).is_file(), f"thiếu ảnh mẫu {name}")
