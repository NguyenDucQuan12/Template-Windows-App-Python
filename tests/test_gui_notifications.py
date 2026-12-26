"""
Kiểm thử chuông thông báo và thanh trên cùng (gui/notification_bell.py, gui/top_bar.py): huy hiệu số chưa đọc,
bảng thông báo, đánh dấu đã đọc, thông báo tới từ luồng nền, tên trang và tài khoản đang đăng nhập.

Chạy:  python -m unittest tests.test_gui_notifications -v
(Cần màn hình: các cửa sổ sẽ hiện lên trong vài giây rồi tự đóng.)
"""
import threading
from datetime import datetime, timedelta

# Nhập tests.test_gui_smoke trước: tệp đó thêm src vào sys.path và giữ cửa sổ gốc dùng chung
from tests.test_gui_smoke import GuiTestCase

# pylint: disable=wrong-import-position,wrong-import-order,protected-access
from gui.notification_bell import PAGE_SIZE, STATUS_TEXT
from gui.top_bar import TopBar
from services.notification_service import (SOURCE_SERVER, STATUS_ERROR, STATUS_OFF, STATUS_POLLING,
                                           Notification, NotificationCenter)


class TopBarTestCase(GuiTestCase):
    def make_bar(self):
        center = NotificationCenter()
        announced = []      # (thông báo, tên luồng đã gọi on_new)
        bar = TopBar(self.root, center,
                     on_new_notification=lambda item: announced.append((item, threading.current_thread())))
        bar.pack(fill="x", side="top")
        self.addCleanup(self._destroy, bar)
        self.settle(0.2)
        return bar, center, announced

    def _destroy(self, bar):
        try:
            if bar.winfo_exists():
                bar.destroy()
        except Exception:  # pylint: disable=broad-except
            pass
        self.settle(0.2)

    @staticmethod
    def badge(bar):
        """Chữ trên huy hiệu, hoặc None nếu huy hiệu đang ẩn."""
        return bar.bell.badge.cget("text") if bar.bell.badge.winfo_manager() else None

    @staticmethod
    def panel_text(bar):
        return bar.bell.panel.text.get("1.0", "end")


class BadgeTests(TopBarTestCase):
    def test_badge_follows_the_unread_count(self):
        bar, center, announced = self.make_bar()
        self.assertIsNone(self.badge(bar), "không có thông báo chưa đọc thì không hiện huy hiệu")

        first = center.add("Thông báo một")
        self.assertTrue(self.pump(lambda: self.badge(bar) == "1"))
        self.assertEqual([item for item, _thread in announced], [first])

        for index in range(120):
            center.add(f"Thông báo {index}")
        self.assertTrue(self.pump(lambda: self.badge(bar) == "99+"))

        center.mark_all_read()
        self.assertTrue(self.pump(lambda: self.badge(bar) is None))
        self.assert_no_tk_errors()

    def test_events_from_a_worker_thread_are_handled_on_the_ui_thread(self):
        bar, center, announced = self.make_bar()
        worker = threading.Thread(target=lambda: center.add("Từ luồng nền", severity="warning"))
        worker.start()
        worker.join(5)
        self.assertTrue(self.pump(lambda: self.badge(bar) == "1"))
        self.assertEqual(len(announced), 1)
        self.assertIs(announced[0][1], threading.main_thread(), "on_new phải chạy trên luồng giao diện")
        self.assert_no_tk_errors()

    def test_updates_and_read_events_do_not_announce(self):
        bar, center, announced = self.make_bar()
        center.replace_source(SOURCE_SERVER, [
            Notification("S1", "Có sẵn trên máy chủ", created_at=datetime.now() - timedelta(days=1),
                         source=SOURCE_SERVER)])
        center.mark_read("S1")
        self.settle(0.3)
        self.assertEqual(announced, [], "lần đồng bộ đầu và việc đánh dấu đã đọc không phải 'thông báo mới'")
        self.assertIsNone(self.badge(bar))

    def test_broken_callback_does_not_break_the_bell(self):
        center = NotificationCenter()

        def broken(_item):
            raise RuntimeError("hỏng")

        bar = TopBar(self.root, center, on_new_notification=broken)
        bar.pack(fill="x", side="top")
        self.addCleanup(self._destroy, bar)
        with self.assertLogs("gui.notification_bell", level="ERROR"):
            center.add("A")
            self.assertTrue(self.pump(lambda: self.badge(bar) == "1"))
        self.assert_no_tk_errors()


class PanelTests(TopBarTestCase):
    def test_open_read_and_close(self):
        bar, center, _announced = self.make_bar()
        now = datetime.now()
        center.add("Máy 3 dừng", "Quá nhiệt", severity="error", notification_id="N2", created_at=now)
        center.add("Đã sao lưu xong", notification_id="N1", created_at=now - timedelta(hours=2), read=True)
        self.settle(0.2)

        self.assertFalse(bar.bell.panel_open)
        self.assertIsNone(bar.bell.panel, "bảng chỉ được tạo khi mở lần đầu")
        bar.bell.toggle_panel()
        self.settle(0.3)
        self.assertTrue(bar.bell.panel_open)
        panel = bar.bell.panel
        text = self.panel_text(bar)
        self.assertLess(text.index("Máy 3 dừng"), text.index("Đã sao lưu xong"), "mới nhất đứng trước")
        self.assertIn("Quá nhiệt", text)
        self.assertIn("Vừa xong", text)
        self.assertEqual(panel.status_label.cget("text"), STATUS_TEXT[STATUS_OFF])
        self.assertEqual(str(panel.read_all_button.cget("state")), "normal")

        # Bấm vào thông báo chưa đọc: đánh dấu đã đọc, huy hiệu mất, bảng tự vẽ lại
        panel._on_item_click(panel._items[0])
        self.assertEqual(center.unread_count, 0)
        self.assertTrue(self.pump(lambda: self.badge(bar) is None))
        self.assertTrue(self.pump(lambda: "●" not in self.panel_text(bar)))
        self.assertEqual(str(panel.read_all_button.cget("state")), "disabled")

        bar.bell.toggle_panel()
        self.assertFalse(bar.bell.panel_open)
        self.assertEqual(panel.winfo_manager(), "")
        self.assert_no_tk_errors()

    def test_panel_updates_while_open(self):
        bar, center, _announced = self.make_bar()
        bar.bell.open_panel()
        self.settle(0.2)
        self.assertIn("Chưa có thông báo nào.", self.panel_text(bar))
        center.add("Tới khi bảng đang mở")
        self.assertTrue(self.pump(lambda: "Tới khi bảng đang mở" in self.panel_text(bar)))
        center.set_status(STATUS_ERROR, "HTTP 500")
        self.assertTrue(self.pump(
            lambda: bar.bell.panel.status_label.cget("text") == f"{STATUS_TEXT[STATUS_ERROR]}: HTTP 500"))
        center.set_status(STATUS_POLLING)
        self.assertTrue(self.pump(lambda: bar.bell.panel.status_label.cget("text") == STATUS_TEXT[STATUS_POLLING]))
        self.assert_no_tk_errors()

    def test_read_all_button(self):
        bar, center, _announced = self.make_bar()
        for index in range(3):
            center.add(f"Thông báo {index}")
        bar.bell.open_panel()
        self.settle(0.2)
        bar.bell.panel.read_all_button.invoke()
        self.assertEqual(center.unread_count, 0)
        self.assertTrue(self.pump(lambda: self.badge(bar) is None))

    def test_long_lists_are_shown_in_pages(self):
        bar, center, _announced = self.make_bar()
        start = datetime.now() - timedelta(days=3)      # Trong hạn giữ thông báo của kho
        for index in range(PAGE_SIZE + 10):
            center.add(f"Thông báo số {index:03d}", created_at=start + timedelta(minutes=index), read=True)
        bar.bell.open_panel()
        self.settle(0.3)
        panel = bar.bell.panel
        self.assertEqual(len(panel._items), PAGE_SIZE)
        self.assertIn("Hiện thêm 10 thông báo cũ hơn", self.panel_text(bar))
        self.assertNotIn("Thông báo số 000", self.panel_text(bar))
        # Cuộn xuống cuối rồi bấm "Hiện thêm": dòng đang ở mép trên khung nhìn phải đứng yên
        panel.text.yview_moveto(1.0)
        self.settle(0.2)
        top_before = panel.text.index("@0,0")
        self.assertNotEqual(top_before, "1.0", "đã cuộn xuống thật")
        panel._show_more()
        self.settle(0.2)
        self.assertEqual(panel.text.index("@0,0"), top_before, "danh sách dài ra không được làm nhảy chỗ đang xem")
        self.assertEqual(len(panel._items), PAGE_SIZE + 10)
        self.assertIn("Thông báo số 000", self.panel_text(bar))
        self.assertNotIn("Hiện thêm", self.panel_text(bar))
        # Mở lại bảng thì quay về lượt đầu
        bar.bell.close_panel()
        bar.bell.open_panel()
        self.settle(0.2)
        self.assertEqual(len(panel._items), PAGE_SIZE)

    def test_escape_and_close_popups(self):
        bar, _center, _announced = self.make_bar()
        bar.bell.open_panel()
        bar.bell._on_escape()
        self.assertFalse(bar.bell.panel_open)
        bar.bell.open_panel()
        bar.close_popups()
        self.assertFalse(bar.bell.panel_open)
        bar.close_popups()      # đang đóng sẵn thì không lỗi
        self.assert_no_tk_errors()

    def test_destroy_while_events_are_pending(self):
        bar, center, _announced = self.make_bar()
        bar.bell.open_panel()
        self.settle(0.2)
        worker = threading.Thread(target=lambda: [center.add(f"T{index}") for index in range(20)])
        worker.start()
        worker.join(5)
        bar.destroy()               # đăng xuất khi sự kiện còn đang chờ xử lý
        self.settle(0.4)
        self.assertEqual(center._listeners, [], "chuông đã hủy thì không còn nghe kho thông báo")
        center.add("Sau khi chuông đã hủy")     # không ai nghe, không lỗi
        self.settle(0.2)
        self.assert_no_tk_errors()


class TitleAndUserTests(TopBarTestCase):
    def test_title_and_logged_in_account(self):
        bar, _center, _announced = self.make_bar()
        bar.set_title("Trang chủ")
        self.assertEqual(bar.title_label.cget("text"), "Trang chủ")
        bar.set_title(None)
        self.assertEqual(bar.title_label.cget("text"), "")

        self.assertFalse(bar.user_label.winfo_ismapped(), "chưa đăng nhập thì không hiện thẻ tài khoản")
        bar.set_user("admin@example.com", "Admin")
        self.settle(0.2)
        self.assertEqual(bar.user_label.cget("text"), "admin@example.com  ·  Admin")
        self.assertTrue(bar.user_label.winfo_ismapped())
        bar.set_user("user@example.com")
        self.assertEqual(bar.user_label.cget("text"), "user@example.com")
        bar.set_user(None)
        self.settle(0.2)
        self.assertEqual(bar.user_label.cget("text"), "")
        self.assertFalse(bar.user_label.winfo_ismapped())
        self.assert_no_tk_errors()
