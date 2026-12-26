"""
Kiểm thử các hàm thuần của trang chủ gui/home_window.py (không dựng cửa sổ, không cần SQL Server):
đổi giờ UTC của CSDL sang giờ máy, định dạng ngày giờ, bỏ dấu tiếng Việt để tìm kiếm, dựng danh sách tài khoản
từ kết quả của CSDL, số liệu tổng quan, và chặn "công thức Excel" khi xuất CSV.

Chạy:  python -m unittest tests.test_home_helpers -v
"""
import os
import sys
import unittest
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
from gui import home_window
from gui.home_window import (STATUS_ACTIVE, STATUS_LOCKED, STATUS_PENDING, SelectedAccount, build_accounts,
                             csv_safe, fold_text, format_moment, summarize, to_local)


def make_account(**overrides) -> SelectedAccount:
    """Một tài khoản mẫu; truyền tên trường để đổi giá trị."""
    values = {"user_id": "U001", "username": "An", "email": "an@example.com", "is_active": True,
              "activated_at": datetime(2026, 1, 5, 8, 30), "role": "User", "auth_version": 1}
    values.update(overrides)
    return SelectedAccount(**values)


class TimeTests(unittest.TestCase):
    """Giờ trong CSDL là UTC không kèm múi giờ; màn hình hiển thị giờ của máy."""

    def test_naive_value_is_treated_as_utc(self):
        moment = datetime(2026, 1, 5, 8, 30)
        expected = moment.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
        self.assertEqual(to_local(moment), expected)
        self.assertIsNone(to_local(moment).tzinfo)

    def test_aware_value_keeps_its_own_timezone(self):
        aware = datetime(2026, 1, 5, 15, 30, tzinfo=timezone(timedelta(hours=7)))
        # 15:30 (+07:00) và 08:30 UTC là cùng một thời điểm
        self.assertEqual(to_local(aware), to_local(datetime(2026, 1, 5, 8, 30)))

    def test_dates_the_system_cannot_convert_do_not_raise(self):
        """Ngày trước 1970 / quá xa: Windows không đổi được múi giờ (OSError 22) -> giữ giờ UTC, không ném lỗi."""
        for moment in (datetime(1960, 1, 1, 8, 0), datetime(1900, 6, 1), datetime(9999, 12, 31, 23, 0)):
            with self.subTest(moment=moment):
                converted = to_local(moment)
                self.assertIsInstance(converted, datetime)
                self.assertIsNone(converted.tzinfo)
                # Lệch nhiều nhất là một múi giờ so với giá trị gốc (khi hệ thống đổi được) hoặc bằng đúng nó
                self.assertLessEqual(abs(converted - moment), timedelta(hours=15))
        self.assertEqual(format_moment(datetime(1960, 1, 1, 8, 0))[-10:-6], "1960")

    def test_other_values_are_returned_unchanged(self):
        self.assertIsNone(to_local(None))
        self.assertEqual(to_local("2026"), "2026")
        self.assertEqual(to_local(date(2026, 1, 5)), date(2026, 1, 5))

    def test_format_moment(self):
        moment = datetime(2026, 1, 5, 8, 30)
        self.assertEqual(format_moment(moment), to_local(moment).strftime("%d/%m/%Y %H:%M"))
        self.assertEqual(format_moment(date(2026, 1, 5)), "05/01/2026")
        self.assertEqual(format_moment(None), "")
        self.assertEqual(format_moment("chưa rõ"), "chưa rõ")


class FoldTextTests(unittest.TestCase):
    """Tìm kiếm không phân biệt hoa/thường và dấu tiếng Việt."""

    def test_vietnamese_marks_are_removed(self):
        self.assertEqual(fold_text("Nguyễn Đức QUÂN"), "nguyen duc quan")
        self.assertEqual(fold_text("Đặng Thị Ánh"), "dang thi anh")
        self.assertEqual(fold_text("user@Example.COM"), "user@example.com")

    def test_empty_and_non_text_values(self):
        self.assertEqual(fold_text(None), "")
        self.assertEqual(fold_text(""), "")
        self.assertEqual(fold_text(123), "123")


class AccountTests(unittest.TestCase):
    """Dựng danh sách tài khoản từ dict kết quả của MyDatabase.get_information_all_user()."""

    def test_status_text(self):
        self.assertEqual(make_account(is_active=True).status_text, STATUS_ACTIVE)
        self.assertEqual(make_account(is_active=1).status_text, STATUS_ACTIVE)
        # Chưa từng được kích hoạt: đang chờ quản trị viên duyệt
        self.assertEqual(make_account(is_active=False, activated_at=None).status_text, STATUS_PENDING)
        # Từng được kích hoạt rồi bị khóa: usp_User_Deactivate giữ nguyên ActivatedAt
        self.assertEqual(make_account(is_active=0).status_text, STATUS_LOCKED)

    def test_rows_and_records_are_merged_by_user_id(self):
        result = {
            "data": [("U1", "An", "an@example.com", True, datetime(2026, 1, 5, 8, 30), "Admin", 3),
                     ("U2", "Bình", "binh@example.com", 0, None, "User", 1)],
            "records": [{"UserId": "U1", "FullName": "Nguyễn An", "PhoneNumber": "0900000000",
                         "CreatedAt": datetime(2025, 12, 1), "LastLoginAt": datetime(2026, 1, 6),
                         "HasLocalPassword": 1},
                        "không phải dict", {"FullName": "thiếu UserId"}],
        }
        first, second = build_accounts(result)
        self.assertEqual((first.user_id, first.username, first.email, first.role, first.auth_version),
                         ("U1", "An", "an@example.com", "Admin", 3))
        self.assertTrue(first.has_details)
        self.assertEqual(first.full_name, "Nguyễn An")
        self.assertEqual(first.phone_number, "0900000000")
        self.assertEqual(first.last_login_at, datetime(2026, 1, 6))
        self.assertIs(first.has_local_password, True)
        # Không có dòng `records` tương ứng: các trường thêm để None, không bịa giá trị
        self.assertFalse(second.has_details)
        self.assertIsNone(second.last_login_at)
        self.assertIsNone(second.has_local_password)

    def test_short_rows_are_skipped_with_a_warning(self):
        result = {"data": [("U1", "An", "an@example.com", True, None, "User", 1), ("thiếu", "cột")]}
        with self.assertLogs("gui.home_window", level="WARNING"):
            accounts = build_accounts(result)
        self.assertEqual([account.user_id for account in accounts], ["U1"])

    def test_missing_parts_give_an_empty_list(self):
        self.assertEqual(build_accounts({}), [])
        self.assertEqual(build_accounts({"data": None, "records": None}), [])

    def test_summarize(self):
        accounts = [
            make_account(role="Admin"),
            make_account(user_id="U2", is_active=False, activated_at=None),
            make_account(user_id="U3", is_active=False),
            make_account(user_id="U4", role="Guest"),
        ]
        self.assertEqual(summarize(accounts),
                         {"total": 4, "active": 2, "pending": 1, "locked": 1, "admins": 1})
        self.assertEqual(summarize([]), {"total": 0, "active": 0, "pending": 0, "locked": 0, "admins": 0})


class CsvSafeTests(unittest.TestCase):
    """Tên người dùng do chính họ đặt: không để Excel hiểu nó là công thức khi mở tệp CSV."""

    def test_formula_like_values_get_a_leading_quote(self):
        for value in ("=1+1", "+84123", "-5", "@SUM(A1)", "\tx", "\rx"):
            with self.subTest(value=value):
                self.assertEqual(csv_safe(value), "'" + value)

    def test_normal_values_are_unchanged(self):
        self.assertEqual(csv_safe("Nguyễn An"), "Nguyễn An")
        self.assertEqual(csv_safe("a=b"), "a=b")
        self.assertEqual(csv_safe(12), "12")
        self.assertEqual(csv_safe(None), "")
        self.assertEqual(csv_safe(""), "")


class EmailPatternTests(unittest.TestCase):
    """Mẫu kiểm tra email của hộp thoại tạo tài khoản."""

    def test_pattern(self):
        for value in ("a@b.co", "nguyen.an+tag@cong-ty.com.vn"):
            self.assertIsNotNone(home_window.EMAIL_PATTERN.fullmatch(value), value)
        for value in ("", "khong-co-a-cong", "a@b", "a b@c.d", "a@b.c d", "@b.c"):
            self.assertIsNone(home_window.EMAIL_PATTERN.fullmatch(value), value)


if __name__ == "__main__":
    unittest.main()
