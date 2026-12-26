"""
Kiểm thử trang "Báo cáo" - VÍ DỤ MẪU của tài liệu docs/HUONG_DAN_THEM_TRANG_DIEU_HUONG.md.

Cách dùng: chép tệp này vào tests/test_gui_report.py (tên có chữ "gui" để run_checks.py xếp vào nhóm
kiểm thử cần màn hình), rồi chạy:

    python -m unittest tests.test_gui_report -v
"""
import unittest

# Nhập tests.test_gui_smoke trước: tệp đó thêm src vào sys.path và giữ cửa sổ gốc dùng chung
from tests.test_gui_smoke import FakeDatabase, GuiTestCase

# pylint: disable=wrong-import-position,wrong-import-order
from gui.report_window import NO_ROLE_TEXT, ReportPage, count_by_role


class CountByRoleTests(unittest.TestCase):
    """Phần tính toán tách khỏi giao diện nên thử được như một hàm thường, không cần cửa sổ."""

    def test_counts_total_and_active_per_role(self):
        rows = [
            ("U1", "An", "an@example.com", True, None, "Admin", 1),
            ("U2", "Bình", "binh@example.com", False, None, "User", 1),
            ("U3", "Cường", "cuong@example.com", True, None, "User", 1),
            ("U4", "Dung", "dung@example.com", True, None, None, 1),
        ]
        self.assertEqual(count_by_role(rows), [(NO_ROLE_TEXT, 1, 1), ("Admin", 1, 1), ("User", 2, 1)])
        self.assertEqual(count_by_role([]), [])


class ReportPageTests(GuiTestCase):
    """Dựng trang thật trên cửa sổ dùng chung, với CSDL giả lập."""

    def make_page(self, database):
        page = ReportPage(self.root, database)
        page.pack(fill="both", expand=True)
        self.addCleanup(page.destroy)
        # Không bật hộp thoại thật trong lúc kiểm thử: ghi lại để kiểm tra
        self.dialogs = []
        page.show_error = lambda title, message: self.dialogs.append((title, message))
        return page

    def rows(self, page):
        return [page.tree.item(item, "values") for item in page.tree.get_children()]

    def test_first_show_loads_the_table_in_the_background(self):
        database = FakeDatabase()
        page = self.make_page(database)
        page.on_show()
        self.assertEqual(str(page.reload_button.cget("state")), "disabled", "đang tải thì khóa nút")
        self.assertTrue(self.pump(lambda: len(self.rows(page)) == 2))
        self.assertEqual(self.rows(page), [("Admin", "1", "1"), ("User", "1", "0")])
        self.assertTrue(self.pump(lambda: str(page.reload_button.cget("state")) == "normal"))
        self.assertEqual(page.status_label.cget("text"), "2 tài khoản")

        page.on_show()      # mở lại trang: không tải lần nữa
        self.settle(0.2)
        self.assertEqual(database.calls.count("get_information_all_user"), 1)
        self.assert_no_tk_errors()

    def test_database_error_is_shown_to_the_user(self):
        database = FakeDatabase()
        database.get_information_all_user = lambda: {
            "success": False, "code": "DB_ERROR", "message": "Không kết nối được cơ sở dữ liệu.",
            "data": [], "columns": [], "records": [], "result_sets": []}
        page = self.make_page(database)
        page.reload()
        self.assertTrue(self.pump(lambda: bool(self.dialogs)))
        self.assertEqual(self.dialogs, [("Báo cáo", "Không kết nối được cơ sở dữ liệu.")])
        self.assertEqual(self.rows(page), [])
        self.assertTrue(self.pump(lambda: str(page.reload_button.cget("state")) == "normal"))
        self.assert_no_tk_errors()
