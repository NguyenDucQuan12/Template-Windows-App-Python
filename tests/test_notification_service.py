"""
Kiểm thử services/notification_service.py (không cần giao diện, không cần Notification Server thật):

- NotificationCenter: kho thông báo dùng chung (thêm, đánh dấu đã đọc, đồng bộ theo nguồn, giới hạn số lượng).
- Đổi dữ liệu của máy chủ (dòng /feed, sự kiện WebSocket) thành Notification.
- NotificationServerSettings: đọc cấu hình qua kho khóa bí mật.
- NotificationServerClient: gọi một máy chủ HTTP GIẢ LẬP chạy ngay trong tiến trình kiểm thử.
- NotificationServerSource: luồng nền với client và WebSocket giả lập (hỏi định kỳ, tức thời, lỗi, dừng).

Chạy:  python -m unittest tests.test_notification_service -v
"""
import json
import os
import sys
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from unittest import mock
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position,protected-access
import requests

from gui.notification_bell import badge_text, format_when
from services import notification_service as service
from services.notification_service import (EVENT_ADDED, EVENT_READ, EVENT_READ_ALL, EVENT_RESET, EVENT_STATUS,
                                           SOURCE_LOCAL, SOURCE_SERVER, STATUS_ERROR, STATUS_OFF,
                                           STATUS_POLLING, STATUS_REALTIME, Notification,
                                           NotificationApiError, NotificationAuthError, NotificationCenter,
                                           NotificationServerClient, NotificationServerSettings,
                                           NotificationServerSource)
from utils.constants import NOTIFICATION_KEEP_DAYS


def wait_until(condition, timeout: float = 5.0) -> bool:
    """Chờ tới khi condition() đúng (luồng nền cần một chút thời gian)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.01)
    return bool(condition())


# Kho chỉ giữ thông báo trong NOTIFICATION_KEEP_DAYS ngày, nên thời điểm mẫu phải tính từ HÔM NAY:
# một ngày cố định sẽ làm kiểm thử tự hỏng khi ngày đó trôi quá hạn giữ.
RECENT = datetime.now().replace(microsecond=0) - timedelta(days=2)


def server_item(identifier: str, title: str = "Tiêu đề", *, read: bool = False,
                created_at: datetime = RECENT) -> Notification:
    return Notification(notification_id=identifier, title=title, created_at=created_at, read=read,
                        source=SOURCE_SERVER)


# ---------------------------------------------------------------------------
# NotificationCenter
# ---------------------------------------------------------------------------

class NotificationCenterTests(unittest.TestCase):
    def setUp(self):
        self.center = NotificationCenter()
        self.events = []
        self.center.subscribe(lambda event, item: self.events.append((event, item)))

    def test_add_orders_newest_first_and_counts_unread(self):
        old = self.center.add("Cũ", created_at=RECENT)
        new = self.center.add("Mới", "Nội dung", severity="warning", created_at=RECENT + timedelta(days=1))
        self.assertEqual([item.title for item in self.center.items()], ["Mới", "Cũ"])
        self.assertEqual(self.center.unread_count, 2)
        self.assertEqual((new.severity, new.body, new.source, new.read), ("warning", "Nội dung", SOURCE_LOCAL, False))
        self.assertEqual(self.events, [(EVENT_ADDED, old), (EVENT_ADDED, new)])

    def test_same_time_keeps_insertion_order(self):
        moment = RECENT
        for title in ("một", "hai", "ba"):
            self.center.add(title, created_at=moment)
        self.assertEqual([item.title for item in self.center.items()], ["ba", "hai", "một"])

    def test_unknown_severity_and_empty_title_are_normalized(self):
        item = self.center.add("", severity="khẩn cấp lắm")
        self.assertEqual((item.title, item.severity), ("(không có tiêu đề)", "info"))

    def test_same_id_updates_content_and_keeps_read_state(self):
        self.center.add("Bản đầu", notification_id="N1", source=SOURCE_SERVER)
        self.assertTrue(self.center.mark_read("N1"))
        self.events.clear()
        self.center.add("Bản sửa", notification_id="N1", source=SOURCE_SERVER)
        (item,) = self.center.items()
        self.assertEqual((item.title, item.read), ("Bản sửa", True))
        self.assertEqual(self.events, [(EVENT_RESET, None)], "cập nhật không phải là 'có thông báo mới'")

    def test_mark_read(self):
        item = self.center.add("A", notification_id="N1")
        self.events.clear()
        self.assertTrue(self.center.mark_read("N1"))
        self.assertFalse(self.center.mark_read("N1"), "đã đọc rồi thì không đổi gì")
        self.assertFalse(self.center.mark_read("không-có"))
        self.assertEqual(self.center.unread_count, 0)
        self.assertEqual([event for event, _item in self.events], [EVENT_READ])
        self.assertEqual(self.events[0][1].notification_id, item.notification_id)
        self.assertTrue(self.events[0][1].read)

    def test_mark_read_can_be_limited_to_a_source(self):
        self.center.add("Cục bộ", notification_id="X")
        self.center.add("Máy chủ", notification_id="X", source=SOURCE_SERVER)
        self.assertTrue(self.center.mark_read("X", SOURCE_SERVER))
        states = {item.source: item.read for item in self.center.items()}
        self.assertEqual(states, {SOURCE_LOCAL: False, SOURCE_SERVER: True})

    def test_mark_all_read(self):
        self.center.add("A")
        self.center.add("B")
        self.events.clear()
        self.assertEqual(self.center.mark_all_read(), 2)
        self.assertEqual(self.center.unread_count, 0)
        self.assertEqual(self.events, [(EVENT_READ_ALL, None)])
        self.events.clear()
        self.assertEqual(self.center.mark_all_read(), 0)
        self.assertEqual(self.events, [], "không có gì thay đổi thì không báo")

    def test_replace_source_keeps_other_sources_and_reports_new_unread(self):
        self.center.add("Của phần mềm")
        first = self.center.replace_source(SOURCE_SERVER, [server_item("S1"), server_item("S2", read=True)])
        self.assertEqual(first, [], "lần đồng bộ đầu tiên không dội thông báo mới")
        self.events.clear()
        fresh = self.center.replace_source(
            SOURCE_SERVER, [server_item("S1"), server_item("S3"), server_item("S4", read=True)])
        self.assertEqual([item.notification_id for item in fresh], ["S3"])
        self.assertEqual({item.notification_id for item in self.center.items() if item.source == SOURCE_SERVER},
                         {"S1", "S3", "S4"})
        self.assertEqual(len([item for item in self.center.items() if item.source == SOURCE_LOCAL]), 1)
        self.assertEqual([event for event, _item in self.events], [EVENT_RESET, EVENT_ADDED])

    def test_replace_source_announces_at_most_three(self):
        self.center.replace_source(SOURCE_SERVER, [])
        self.events.clear()
        fresh = self.center.replace_source(SOURCE_SERVER, [server_item(f"S{index}") for index in range(8)])
        self.assertEqual(len(fresh), 8)
        self.assertEqual([event for event, _item in self.events].count(EVENT_ADDED), 3)

    def test_unread_total_from_server_counts_items_not_loaded(self):
        self.center.replace_source(SOURCE_SERVER, [server_item("S1"), server_item("S2", read=True)],
                                   unread_total=7)
        self.assertEqual(self.center.unread_count, 7, "1 đã tải + 6 còn trên máy chủ")
        self.center.mark_all_read()
        self.assertEqual(self.center.unread_count, 0)

    def test_read_state_survives_a_stale_sync(self):
        """Người dùng vừa bấm đã đọc; kết quả tải về (lấy trước đó) vẫn ghi chưa đọc -> giữ là đã đọc."""
        self.center.replace_source(SOURCE_SERVER, [server_item("S1"), server_item("S2")], unread_total=2)
        self.center.mark_read("S1", SOURCE_SERVER)
        self.center.replace_source(SOURCE_SERVER, [server_item("S1"), server_item("S2")], unread_total=2)
        states = {item.notification_id: item.read for item in self.center.items()}
        self.assertEqual(states, {"S1": True, "S2": False})
        self.assertEqual(self.center.unread_count, 1)
        # Máy chủ đã ghi nhận -> không cần nhớ nữa; về sau máy chủ nói gì thì theo đó
        self.center.replace_source(SOURCE_SERVER, [server_item("S1", read=True), server_item("S2")])
        self.assertEqual(self.center._locally_read, set())
        self.center.mark_all_read()
        self.center.replace_source(SOURCE_SERVER, [server_item("S1", read=True), server_item("S2")])
        self.assertEqual(self.center.unread_count, 0)

    def test_bookkeeping_does_not_grow_with_items_that_left_the_feed(self):
        for round_number in range(5):
            batch = [server_item(f"S{round_number}-{index}") for index in range(20)]
            self.center.replace_source(SOURCE_SERVER, batch)
            self.center.mark_all_read()
        self.assertEqual(len(self.center._order), 20)
        self.assertEqual(len(self.center._locally_read), 20)
        self.center.clear(SOURCE_SERVER)
        self.assertEqual((self.center._order, self.center._locally_read), ({}, set()))

    def test_clear_one_source(self):
        self.center.add("Của phần mềm")
        self.center.replace_source(SOURCE_SERVER, [server_item("S1")], unread_total=5)
        self.center.clear(SOURCE_SERVER)
        self.assertEqual([item.source for item in self.center.items()], [SOURCE_LOCAL])
        self.assertEqual(self.center.unread_count, 1)
        # Sau khi xóa, lần đồng bộ kế tiếp lại được coi là "lần đầu"
        self.assertEqual(self.center.replace_source(SOURCE_SERVER, [server_item("S9")]), [])
        self.center.clear()
        self.assertEqual(self.center.items(), [])

    def test_oldest_items_are_dropped_beyond_the_limit(self):
        center = NotificationCenter(max_items=10)
        start = RECENT
        for index in range(15):
            center.add(f"T{index}", created_at=start + timedelta(minutes=index))
        self.assertEqual([item.title for item in center.items()], [f"T{index}" for index in range(14, 4, -1)])

    def test_status_is_announced_only_when_it_changes(self):
        self.assertEqual(self.center.status, (STATUS_OFF, ""))
        self.center.set_status(STATUS_POLLING)
        self.center.set_status(STATUS_POLLING)
        self.center.set_status(STATUS_ERROR, "mất mạng")
        self.assertEqual(self.events, [(EVENT_STATUS, None), (EVENT_STATUS, None)])
        self.assertEqual(self.center.status, (STATUS_ERROR, "mất mạng"))

    def test_broken_listener_does_not_stop_the_others(self):
        def broken(_event, _item):
            raise RuntimeError("hỏng")

        self.center.subscribe(broken)
        seen = []
        self.center.subscribe(lambda event, _item: seen.append(event))
        with self.assertLogs("services.notification_service", level="ERROR"):
            self.center.add("A")
        self.assertEqual(seen, [EVENT_ADDED])

    def test_unsubscribe(self):
        seen = []
        unsubscribe = self.center.subscribe(lambda event, _item: seen.append(event))
        unsubscribe()
        unsubscribe()       # gọi lần hai không lỗi
        self.center.add("A")
        self.assertEqual(seen, [])

    def test_many_threads_can_add_at_once(self):
        center = NotificationCenter(max_items=1000)

        def worker(prefix):
            for index in range(50):
                center.add(f"{prefix}-{index}")

        threads = [threading.Thread(target=worker, args=(name,)) for name in "abcdef"]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        self.assertEqual(len(center.items()), 300)
        self.assertEqual(len({item.notification_id for item in center.items()}), 300)

    # ------------------------------------------------------------ hạn giữ, lưu lại, nạp lại
    def test_generated_ids_do_not_repeat_between_runs(self):
        """Mã tự sinh không được đếm lại từ 1 ở mỗi lần mở phần mềm: thông báo cũ được nạp lại từ CSDL."""
        first, second = NotificationCenter().add("Lần chạy trước"), NotificationCenter().add("Lần chạy này")
        self.assertTrue(first.notification_id.startswith("local-"))
        self.assertNotEqual(first.notification_id, second.notification_id)

    def test_notifications_older_than_the_retention_are_not_kept(self):
        self.center.add("Quá hạn", created_at=datetime.now() - timedelta(days=NOTIFICATION_KEEP_DAYS, minutes=1))
        fresh = self.center.add("Còn hạn", created_at=datetime.now() - timedelta(days=NOTIFICATION_KEEP_DAYS - 1))
        self.assertEqual(self.center.items(), [fresh])
        self.assertEqual(self.center.unread_count, 1)
        self.assertEqual(self.events, [(EVENT_ADDED, fresh)], "thông báo quá hạn không được báo là 'mới'")

    def test_notifications_expire_while_the_app_stays_open(self):
        """Phần mềm mở nhiều ngày liền: thông báo tự rời khỏi danh sách khi quá hạn giữ, không cần thêm gì."""
        center = NotificationCenter(keep_days=1)
        center.add("Sáng nay", created_at=datetime.now() - timedelta(hours=23))
        self.assertEqual(len(center.items()), 1)
        later = datetime.now() + timedelta(hours=2)
        with mock.patch.object(center, "_cutoff", return_value=later - timedelta(days=1)):
            self.assertEqual(center.items(), [])
            self.assertEqual(center.unread_count, 0)

    def test_persist_flag(self):
        self.assertTrue(self.center.add("Lưu vào CSDL").persist)
        self.assertFalse(self.center.add("Chỉ trong lần chạy này", persist=False).persist)

    def test_restore_loads_history_in_one_step_without_announcing(self):
        saved = [Notification("a", "Đã đọc", created_at=RECENT, read=True),
                 Notification("b", "Chưa đọc", created_at=RECENT + timedelta(hours=1)),
                 Notification("c", "Quá hạn", created_at=datetime.now() - timedelta(days=NOTIFICATION_KEEP_DAYS + 1))]
        self.assertEqual(self.center.restore(saved), 2)
        self.assertEqual([(item.notification_id, item.read) for item in self.center.items()],
                         [("b", False), ("a", True)])
        self.assertEqual(self.center.unread_count, 1)
        self.assertEqual(self.events, [(EVENT_RESET, None)], "nạp lịch sử không được dội bong bóng từng thông báo")
        self.events.clear()
        self.assertEqual(self.center.restore(saved), 0)
        self.assertEqual(self.events, [])

    def test_restore_keeps_what_is_on_screen_and_only_merges_the_read_state(self):
        self.center.add("Nội dung đang hiển thị", notification_id="x", created_at=RECENT)
        self.center.restore([Notification("x", "Nội dung cũ trong CSDL", created_at=RECENT, read=True)])
        item = self.center.items()[0]
        self.assertEqual((item.title, item.read), ("Nội dung đang hiển thị", True))
        # Chiều ngược lại: đã đọc ở đây, CSDL còn ghi chưa đọc -> vẫn là đã đọc
        self.center.add("Khác", notification_id="y", created_at=RECENT, read=True)
        self.center.restore([Notification("y", "Khác", created_at=RECENT)])
        self.assertTrue(next(item for item in self.center.items() if item.notification_id == "y").read)

    def test_restored_read_state_survives_the_first_server_sync(self):
        """Đã đọc ở lần mở trước; máy chủ vẫn trả 'chưa đọc' (chưa kịp ghi nhận) -> không được bật lại."""
        self.center.restore([server_item("S1", read=True)])
        self.center.replace_source(SOURCE_SERVER, [server_item("S1")], unread_total=1, keep_missing=True)
        self.assertTrue(self.center.items()[0].read)

    def test_keep_missing_keeps_items_the_server_no_longer_returns(self):
        self.center.replace_source(SOURCE_SERVER, [server_item("S1"), server_item("S2", read=True)])
        fresh = self.center.replace_source(
            SOURCE_SERVER, [server_item("S3", created_at=RECENT + timedelta(hours=1))], unread_total=2,
            keep_missing=True)
        self.assertEqual([item.notification_id for item in fresh], ["S3"])
        self.assertEqual(sorted(item.notification_id for item in self.center.items()), ["S1", "S2", "S3"])
        # 2 chưa đọc trên máy chủ = S3 + S1 (đang giữ): không được cộng thêm phần "chưa tải về"
        self.assertEqual(self.center.unread_count, 2)
        # Không có keep_missing thì vẫn thay toàn bộ như trước
        self.center.replace_source(SOURCE_SERVER, [server_item("S3")])
        self.assertEqual([item.notification_id for item in self.center.items()], ["S3"])


# ---------------------------------------------------------------------------
# Đổi dữ liệu máy chủ -> Notification
# ---------------------------------------------------------------------------

class ConversionTests(unittest.TestCase):
    def test_parse_time_converts_to_local_naive_time(self):
        expected = datetime(2026, 12, 25, 1, 0, tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
        self.assertEqual(service.parse_time("2026-12-25T01:00:00Z"), expected)
        self.assertEqual(service.parse_time("2026-12-25T08:00:00+07:00"), expected)
        self.assertEqual(service.parse_time("2026-12-25T08:00:00"), datetime(2026, 12, 25, 8, 0))
        self.assertEqual(service.parse_time(datetime(2026, 12, 25, 8, 0)), datetime(2026, 12, 25, 8, 0))

    def test_parse_time_survives_dates_the_system_cannot_convert(self):
        """Ngày trước 1970: Windows không đổi được múi giờ. Một dòng như vậy không được làm hỏng cả lượt tải."""
        for text in ("1960-01-01T00:00:00Z", "0001-01-01T00:00:00+00:00", "9999-12-31T23:00:00Z"):
            with self.subTest(text=text):
                result = service.parse_time(text)
                self.assertIsInstance(result, datetime)
                self.assertIsNone(result.tzinfo)
        item = service.notification_from_feed({"notification_id": 1, "title": "Cũ", "created_at": "1960-01-01T00:00:00Z"})
        self.assertEqual(item.created_at.year, 1960)

    def test_parse_time_falls_back_to_now(self):
        before = datetime.now()
        result = service.parse_time("không phải ngày giờ")
        self.assertLessEqual(before, result)
        self.assertIsNone(result.tzinfo)

    def test_feed_row(self):
        item = service.notification_from_feed({
            "notification_id": 15, "title": "Máy 3 dừng", "short_body": "Quá nhiệt", "severity": "error",
            "notification_type": "machine", "created_at": "2026-12-25T08:00:00", "state": "unread"})
        self.assertEqual((item.notification_id, item.title, item.body, item.severity, item.kind, item.read,
                          item.source),
                         ("15", "Máy 3 dừng", "Quá nhiệt", "error", "machine", False, SOURCE_SERVER))
        read = service.notification_from_feed({"notification_id": "16", "state": "read", "severity": "lạ"})
        self.assertEqual((read.title, read.severity, read.read), ("(không có tiêu đề)", "info", True))

    def test_invalid_feed_rows_are_skipped(self):
        for row in (None, "chuỗi", {}, {"title": "thiếu mã"}, {"notification_id": ""}):
            self.assertIsNone(service.notification_from_feed(row))

    def test_websocket_event(self):
        item = service.notification_from_event({
            "notification_id": "N9", "severity": "warning", "event_type": "alarm",
            "content": {"title": "Máy 3 dừng", "body": "Quá nhiệt"}, "created_at": "2026-12-25T08:00:00"})
        self.assertEqual((item.notification_id, item.title, item.body, item.severity, item.kind, item.read),
                         ("N9", "Máy 3 dừng", "Quá nhiệt", "warning", "alarm", False))
        plain = service.notification_from_event({"notification_id": "N10", "title": "T", "message": "M"})
        self.assertEqual((plain.title, plain.body, plain.severity), ("T", "M", "info"))
        self.assertIsNone(service.notification_from_event({"type": "heartbeat"}))


class BellTextTests(unittest.TestCase):
    """Chữ hiển thị trên chuông và trong bảng thông báo (hàm thuần của gui/notification_bell.py)."""

    def test_badge_text(self):
        self.assertEqual([badge_text(count) for count in (-1, 0, 1, 99, 100, 5000)],
                         ["", "", "1", "99", "99+", "99+"])

    def test_format_when(self):
        now = datetime(2026, 12, 25, 15, 0)
        self.assertEqual(format_when(None, now), "")
        self.assertEqual(format_when(now - timedelta(seconds=30), now), "Vừa xong")
        self.assertEqual(format_when(now + timedelta(minutes=2), now), "Vừa xong", "đồng hồ hai máy lệch nhau")
        self.assertEqual(format_when(now - timedelta(minutes=5), now), "5 phút trước")
        self.assertEqual(format_when(now - timedelta(hours=3), now), "3 giờ trước")
        self.assertEqual(format_when(datetime(2026, 12, 24, 8, 30), now), "Hôm qua 08:30")
        self.assertEqual(format_when(datetime(2026, 1, 3, 14, 5), now), "03/01/2026 14:05")


# ---------------------------------------------------------------------------
# Cấu hình
# ---------------------------------------------------------------------------

class SettingsTests(unittest.TestCase):
    def load(self, values):
        def fake_get_secret(name, default=""):
            return values.get(name, default)

        with mock.patch.object(service, "get_secret", side_effect=fake_get_secret):
            return NotificationServerSettings.load()

    def test_full_configuration(self):
        settings = self.load({
            "NOTIFICATION_API_URL": " http://192.168.1.20:8000/ ", "NOTIFICATION_WS_URL": "ws://192.168.1.20:1234/noti/",
            "NOTIFICATION_USERNAME": " svc_app ", "NOTIFICATION_PASSWORD": " có khoảng trắng ",
            "NOTIFICATION_POLL_SECONDS": "45", "NOTIFICATION_TIMEOUT": "20", "NOTIFICATION_VERIFY_TLS": "0"})
        self.assertEqual(settings.api_url, "http://192.168.1.20:8000")
        self.assertEqual(settings.ws_url, "ws://192.168.1.20:1234/noti")
        self.assertEqual(settings.username, "svc_app")
        self.assertEqual(settings.password, " có khoảng trắng ", "mật khẩu giữ nguyên từng ký tự")
        self.assertEqual((settings.poll_seconds, settings.timeout, settings.verify_tls), (45.0, 20.0, False))
        self.assertTrue(settings.enabled)
        self.assertEqual(settings.problem(), "")

    def test_nothing_configured(self):
        settings = self.load({})
        self.assertFalse(settings.enabled)
        self.assertEqual(settings.problem(),
                         "Chưa khai báo NOTIFICATION_API_URL, NOTIFICATION_USERNAME, NOTIFICATION_PASSWORD")
        self.assertTrue(settings.verify_tls)

    def test_numbers_are_clamped_and_bad_numbers_fall_back(self):
        settings = self.load({"NOTIFICATION_POLL_SECONDS": "1", "NOTIFICATION_TIMEOUT": "0.1"})
        self.assertEqual((settings.poll_seconds, settings.timeout), (5.0, 2.0))
        with self.assertLogs("services.notification_service", level="WARNING"):
            settings = self.load({"NOTIFICATION_POLL_SECONDS": "ba mươi"})
        self.assertEqual(settings.poll_seconds, service.NOTIFICATION_POLL_SECONDS)

    def test_missing_password_is_named(self):
        settings = self.load({"NOTIFICATION_API_URL": "http://x", "NOTIFICATION_USERNAME": "u"})
        self.assertEqual(settings.problem(), "Chưa khai báo NOTIFICATION_PASSWORD")


# ---------------------------------------------------------------------------
# Client: gọi máy chủ HTTP giả lập
# ---------------------------------------------------------------------------

class FakeNotificationApi:
    """Máy chủ HTTP giả lập các API của Notification Server mà phần mềm dùng."""

    USERNAME = "svc_app"
    PASSWORD = "mật khẩu dịch vụ"

    def __init__(self):
        self.requests = []          # (method, đường dẫn, tham số, content-type, thân)
        self.valid_token = None
        self.issued = 0
        self.login_status = None    # đặt một mã HTTP để buộc đăng nhập trả mã đó
        self.fail_status = None     # đặt một mã HTTP để buộc API (đã đăng nhập) trả mã đó
        self.items = [
            {"notification_id": "N2", "title": "Mới hơn", "body": "Nội dung 2", "severity": "warning",
             "created_at": "2026-12-25T09:00:00", "state": "unread"},
            {"notification_id": "N1", "title": "Cũ hơn", "created_at": "2026-12-25T08:00:00", "state": "read"},
            {"title": "dòng hỏng, thiếu mã"},
        ]
        self.unread_count = 4
        self.clock_skew = 0.0       # đồng hồ máy chủ lệch bao nhiêu giây so với máy chạy kiểm thử
        api = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):      # không in nhật ký ra màn hình kiểm thử
                pass

            def date_time_string(self, timestamp=None):     # tiêu đề HTTP "Date" theo đồng hồ của máy chủ giả
                return formatdate(time.time() + api.clock_skew, usegmt=True)

            def _send(self, status, payload):
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _handle(self, method):
                parts = urlsplit(self.path)
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length).decode("utf-8") if length else ""
                api.requests.append((method, parts.path, parse_qs(parts.query),
                                     self.headers.get("Content-Type", ""), body))
                if parts.path == "/auth/login":
                    if api.login_status is not None:
                        return self._send(api.login_status, {"message": "lỗi"})
                    form = parse_qs(body)
                    if form.get("username") == [api.USERNAME] and form.get("password") == [api.PASSWORD]:
                        api.issued += 1
                        api.valid_token = f"token-{api.issued}"
                        return self._send(200, {"data": {"token": {"access_token": api.valid_token}}})
                    return self._send(401, {"message": "sai tài khoản"})
                if api.valid_token is None or self.headers.get("Authorization") != f"Bearer {api.valid_token}":
                    return self._send(401, {"message": "token không hợp lệ"})
                if api.fail_status is not None:
                    return self._send(api.fail_status, {"message": "lỗi máy chủ"})
                if (method, parts.path) == ("GET", "/notifications/feed"):
                    return self._send(200, {"data": {"items": api.items, "unread_count": api.unread_count}})
                if (method, parts.path) == ("POST", "/notifications/ws-ticket"):
                    return self._send(200, {"data": {"ticket": "ve-123"}})
                if method == "POST" and parts.path.startswith("/notifications/"):
                    return self._send(200, {"data": {}})
                return self._send(404, {"message": "không có"})

            def do_GET(self):   # pylint: disable=invalid-name
                self._handle("GET")

            def do_POST(self):  # pylint: disable=invalid-name
                self._handle("POST")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)

    def paths(self):
        return [(method, path) for method, path, _query, _type, _body in self.requests]


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.api = FakeNotificationApi()
        self.addCleanup(self.api.close)

    def make_client(self, **overrides):
        values = {"api_url": self.api.url, "username": self.api.USERNAME, "password": self.api.PASSWORD,
                  "timeout": 5.0}
        values.update(overrides)
        session = requests.Session()
        session.trust_env = False           # không đi qua proxy khai báo trong biến môi trường của máy
        client = NotificationServerClient(NotificationServerSettings(**values), session=session)
        self.addCleanup(client.close)
        return client

    def test_login_sends_a_form_and_feed_is_parsed(self):
        client = self.make_client()
        items, unread = client.feed()
        self.assertEqual([(item.notification_id, item.title, item.read, item.severity) for item in items],
                         [("N2", "Mới hơn", False, "warning"), ("N1", "Cũ hơn", True, "info")])
        self.assertEqual(unread, 4)
        method, path, _query, content_type, body = self.api.requests[0]
        self.assertEqual((method, path), ("POST", "/auth/login"))
        self.assertIn("application/x-www-form-urlencoded", content_type)
        self.assertEqual(parse_qs(body), {"username": [self.api.USERNAME], "password": [self.api.PASSWORD]})
        self.assertEqual(self.api.requests[1][2], {"limit": ["50"]})

    def test_token_is_reused_and_renewed_once_when_expired(self):
        client = self.make_client()
        client.feed()
        client.feed()
        self.assertEqual(self.api.paths().count(("POST", "/auth/login")), 1, "token còn hạn thì dùng lại")
        self.api.valid_token = "token-da-doi-tren-may-chu"      # token của client hết hiệu lực
        items, _unread = client.feed()
        self.assertEqual(len(items), 2)
        self.assertEqual(self.api.paths().count(("POST", "/auth/login")), 2)

    def test_wrong_account_is_an_auth_error(self):
        client = self.make_client(password="sai")
        with self.assertRaises(NotificationAuthError) as caught:
            client.feed()
        self.assertEqual(caught.exception.status, 401)
        self.assertNotIn("sai", str(caught.exception), "thông báo lỗi không được chứa mật khẩu")

    def test_missing_login_api_is_an_auth_error(self):
        self.api.login_status = 404
        with self.assertRaises(NotificationAuthError) as caught:
            self.make_client().login()
        self.assertIn("NOTIFICATION_API_URL", str(caught.exception))

    def test_server_errors_carry_the_status(self):
        client = self.make_client()
        client.login()
        self.api.fail_status = 500
        with self.assertRaises(NotificationApiError) as caught:
            client.feed()
        self.assertEqual(caught.exception.status, 500)
        self.assertNotIsInstance(caught.exception, NotificationAuthError)

    def test_login_failure_with_server_error(self):
        self.api.login_status = 503
        with self.assertRaises(NotificationApiError) as caught:
            self.make_client().login()
        self.assertEqual(caught.exception.status, 503)
        self.assertNotIsInstance(caught.exception, NotificationAuthError)

    def test_unreachable_server(self):
        self.api.close()
        client = self.make_client(timeout=2.0)
        with self.assertRaises(NotificationApiError) as caught:
            client.feed()
        self.assertIn("Không kết nối được máy chủ thông báo", str(caught.exception))

    def test_server_clock_is_learned_from_the_date_header(self):
        client = self.make_client()
        self.assertIsNone(client.server_now(), "chưa gọi máy chủ thì chưa biết giờ máy chủ")
        client.feed()
        self.assertAlmostEqual(client.server_now(), time.time(), delta=5.0)
        # Máy người dùng chạy nhanh 1 giờ so với máy chủ: server_now() vẫn là giờ máy chủ
        self.api.clock_skew = -3600.0
        client.feed()
        self.assertAlmostEqual(client.server_now(), time.time() - 3600.0, delta=5.0)

    def test_read_actions_and_ticket(self):
        client = self.make_client()
        client.mark_read("N2")
        client.mark_all_read()
        self.assertEqual(client.ws_ticket(), "ve-123")
        self.assertEqual(self.api.paths()[1:], [("POST", "/notifications/N2/read"),
                                                ("POST", "/notifications/read-all"),
                                                ("POST", "/notifications/ws-ticket")])
        self.assertEqual(self.api.requests[-1][2], {"channel": ["user"]})


# ---------------------------------------------------------------------------
# Nguồn chạy nền
# ---------------------------------------------------------------------------

class FakeClient:
    """Thay cho NotificationServerClient: không gọi mạng, ghi lại mọi lời gọi."""

    def __init__(self, items=None, unread=None):
        self.items = list(items or [])
        self.unread = unread
        self.calls = []
        self.errors = []            # mỗi lần feed() lấy ra một lỗi để ném (hết thì trả dữ liệu)
        self.block = None           # threading.Event: feed() chờ tới khi được bật
        self.read_errors = []       # mỗi lần mark_read()/mark_all_read() lấy ra một lỗi để ném
        self.on_feed = None         # hàm gọi giữa lúc feed() đang chạy (giả lập người dùng bấm lúc đang tải)
        self.clock = None           # giờ máy chủ (giây); None = máy chủ không cho biết
        self.closed = False

    def server_now(self):
        return self.clock

    def feed(self):
        self.calls.append("feed")
        if self.block is not None:
            self.block.wait(5)
        if self.errors:
            raise self.errors.pop(0)
        snapshot = list(self.items)
        unread = self.unread if self.unread is not None else sum(1 for item in snapshot if not item.read)
        if self.on_feed is not None:
            callback, self.on_feed = self.on_feed, None
            callback()
        return snapshot, unread

    def mark_read(self, notification_id):
        self.calls.append(("read", notification_id))
        if self.read_errors:
            raise self.read_errors.pop(0)
        # Máy chủ ghi nhận: các lần tải sau trả thông báo này ở trạng thái đã đọc
        self.items = [server_item(item.notification_id, item.title, read=True, created_at=item.created_at)
                      if item.notification_id == notification_id else item for item in self.items]

    def mark_all_read(self):
        self.calls.append("read_all")
        if self.read_errors:
            raise self.read_errors.pop(0)
        self.items = [server_item(item.notification_id, item.title, read=True, created_at=item.created_at)
                      for item in self.items]

    def ws_ticket(self, channel="user"):
        self.calls.append(("ticket", channel))
        return "ve-1"

    def close(self):
        self.closed = True


class FakeConnection:
    """Thay cho kết nối WebSocket: trả lần lượt các tin đã chuẩn bị, hết thì báo hết thời gian chờ."""

    def __init__(self, messages):
        self.messages = list(messages)
        self.closed = False

    def recv(self, timeout=None):   # pylint: disable=unused-argument
        if self.messages:
            message = self.messages.pop(0)
            if isinstance(message, BaseException):
                raise message
            return message
        time.sleep(0.01)
        raise TimeoutError()

    def close(self):
        self.closed = True


class ClosedByServer(Exception):
    """Giống websockets.exceptions.ConnectionClosed: mang mã đóng trong .rcvd.code."""

    def __init__(self, code):
        super().__init__(f"đóng với mã {code}")
        self.rcvd = SimpleNamespace(code=code)


SETTINGS = NotificationServerSettings(api_url="http://may-chu", username="svc", password="mk", poll_seconds=0.05)
REALTIME_SETTINGS = NotificationServerSettings(api_url="http://may-chu", ws_url="ws://may-chu/noti",
                                               username="svc", password="mk", poll_seconds=0.05)


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.center = NotificationCenter()
        self.events = []
        self.center.subscribe(lambda event, item: self.events.append((event, item)))

    def make_source(self, client, settings=SETTINGS, ws_connect=None):
        source = NotificationServerSource(self.center, settings, client_factory=lambda _settings: client,
                                          ws_connect=ws_connect)
        self.addCleanup(source.stop)
        return source

    def server_ids(self):
        return [item.notification_id for item in self.center.items() if item.source == SOURCE_SERVER]

    def test_missing_configuration_does_not_start(self):
        source = NotificationServerSource(self.center, NotificationServerSettings())
        self.assertFalse(source.start())
        self.assertFalse(source.running)
        self.assertEqual(self.center.status,
                         (STATUS_OFF, "Chưa khai báo NOTIFICATION_API_URL, NOTIFICATION_USERNAME, NOTIFICATION_PASSWORD"))

    def test_polling_loads_the_feed_and_sends_read_actions(self):
        client = FakeClient([server_item("S2"), server_item("S1", read=True)])
        source = self.make_source(client)
        self.center.add("Của phần mềm")
        self.assertTrue(source.start())
        self.assertTrue(source.start(), "gọi start() lần nữa khi đang chạy thì không sao")
        self.assertTrue(wait_until(lambda: sorted(self.server_ids()) == ["S1", "S2"]))
        self.assertTrue(wait_until(lambda: self.center.status == (STATUS_POLLING, "")))

        self.center.mark_read("S2", SOURCE_SERVER)
        self.assertTrue(wait_until(lambda: ("read", "S2") in client.calls))
        self.center.mark_all_read()
        self.assertTrue(wait_until(lambda: "read_all" in client.calls))
        # Thông báo của chính phần mềm được đánh dấu đã đọc thì không báo lên máy chủ theo từng cái
        self.assertEqual([call for call in client.calls if isinstance(call, tuple) and call[0] == "read"],
                         [("read", "S2")])

        source.stop()
        self.assertFalse(source.running)
        self.assertTrue(client.closed)
        self.assertEqual(self.server_ids(), [], "đăng xuất: thông báo của máy chủ bị xóa khỏi kho")
        self.assertEqual([item.title for item in self.center.items()], ["Của phần mềm"])
        self.assertEqual(self.center.status, (STATUS_OFF, ""))

    def test_new_server_items_are_announced_after_the_first_sync(self):
        client = FakeClient([server_item("S1")])
        source = self.make_source(client)
        source.start()
        self.assertTrue(wait_until(lambda: self.server_ids() == ["S1"]))
        self.assertEqual([item for event, item in self.events if event == EVENT_ADDED], [])
        client.items.insert(0, server_item("S2", "Mới tới", created_at=RECENT + timedelta(hours=1)))
        self.assertTrue(wait_until(
            lambda: [item.notification_id for event, item in self.events if event == EVENT_ADDED] == ["S2"]))

    def test_items_that_left_the_feed_stay_as_history(self):
        """Máy chủ chỉ trả một số thông báo gần nhất và tự xóa thông báo hết hạn; chuông vẫn giữ làm lịch sử."""
        client = FakeClient([server_item("S1"), server_item("S2")])
        source = self.make_source(client)
        source.start()
        self.assertTrue(wait_until(lambda: sorted(self.server_ids()) == ["S1", "S2"]))
        client.items[:] = [server_item("S3", created_at=RECENT + timedelta(hours=1))]
        self.assertTrue(wait_until(lambda: sorted(self.server_ids()) == ["S1", "S2", "S3"]))

    def test_wrong_account_is_shown_and_not_hammered(self):
        client = FakeClient()
        client.errors = [NotificationAuthError("Máy chủ thông báo từ chối tài khoản đã cấu hình", 401)]
        source = self.make_source(client)
        with self.assertLogs("services.notification_service", level="WARNING"):
            source.start()
            self.assertTrue(wait_until(lambda: self.center.status[0] == STATUS_ERROR))
        self.assertEqual(self.center.status[1], "Máy chủ thông báo từ chối tài khoản đã cấu hình")
        time.sleep(0.3)
        self.assertEqual(client.calls.count("feed"), 1, "sai tài khoản thì chờ lâu, không thử dồn dập")
        # Người dùng bấm "đánh dấu đã đọc tất cả" cũng không làm phần mềm đăng nhập lại ngay
        self.center.add("Thông báo của phần mềm")
        self.center.mark_all_read()
        time.sleep(0.3)
        self.assertEqual(client.calls.count("feed"), 1)
        started = time.monotonic()
        source.stop()
        self.assertLess(time.monotonic() - started, 2.0, "stop() phải đánh thức luồng đang chờ")
        self.assertFalse(source.running)

    def test_network_errors_are_retried_until_the_server_is_back(self):
        client = FakeClient([server_item("S1")])
        client.errors = [ConnectionError("mất mạng"), NotificationApiError("Máy chủ thông báo trả lỗi HTTP 502", 502)]
        source = self.make_source(client)
        with mock.patch.object(NotificationServerSource, "_retry_delay", staticmethod(lambda _exc, _failures: 0.02)):
            source.start()
            self.assertTrue(wait_until(lambda: self.server_ids() == ["S1"]))
        self.assertTrue(wait_until(lambda: self.center.status == (STATUS_POLLING, "")))
        states = [self.center.status[0]] + [event for event, _item in self.events if event == EVENT_STATUS]
        self.assertGreaterEqual(len(states), 3, "đã qua các trạng thái: đang nối -> lỗi -> hỏi định kỳ")
        self.assertGreaterEqual(client.calls.count("feed"), 3)

    def test_results_arriving_after_stop_are_ignored(self):
        client = FakeClient([server_item("S1")])
        client.block = threading.Event()
        source = self.make_source(client)
        source.start()
        self.assertTrue(wait_until(lambda: "feed" in client.calls))
        source.stop(timeout=0)              # đăng xuất khi lời gọi mạng còn dở
        client.block.set()                  # lúc này kết quả của phiên cũ mới về
        self.assertTrue(wait_until(lambda: not source.running))
        self.assertEqual(self.server_ids(), [], "dữ liệu của phiên cũ không được lọt vào kho")
        self.assertEqual(self.center.status, (STATUS_OFF, ""))

    def test_a_stopped_source_cannot_be_restarted(self):
        source = self.make_source(FakeClient())
        source.start()
        source.stop()
        with self.assertLogs("services.notification_service", level="WARNING"):
            self.assertFalse(source.start())

    def test_realtime_receives_events_over_websocket(self):
        client = FakeClient([server_item("S1")])
        connection = FakeConnection([
            json.dumps({"type": "connected"}),
            json.dumps({"type": "heartbeat"}),
            "không phải json",
            json.dumps({"stream_id": "1700000000000-1", "notification_id": "N9", "severity": "warning",
                        "content": {"title": "Máy 3 dừng", "body": "Quá nhiệt"},
                        "created_at": "2026-12-25T08:00:00"}),
        ])
        urls = []

        def connect(url):
            urls.append(url)
            return connection

        source = self.make_source(client, REALTIME_SETTINGS, ws_connect=connect)
        source.start()
        self.assertTrue(wait_until(lambda: "N9" in self.server_ids()))
        self.assertEqual(self.center.status, (STATUS_REALTIME, ""))
        item = next(item for item in self.center.items() if item.notification_id == "N9")
        self.assertEqual((item.title, item.body, item.severity, item.read), ("Máy 3 dừng", "Quá nhiệt", "warning", False))
        self.assertIn((EVENT_ADDED, item), self.events)
        self.assertGreaterEqual(client.calls.count("feed"), 2, "nối xong ('connected') thì tải lại lịch sử")
        self.assertIn(("ticket", "user"), client.calls)
        self.assertTrue(urls[0].startswith("ws://may-chu/noti/ws/events?ticket=ve-1&last_event_id="))
        self.assertEqual(source._last_event_id, "1700000000000-1")

        self.center.mark_read("N9", SOURCE_SERVER)
        self.assertTrue(wait_until(lambda: ("read", "N9") in client.calls))
        source.stop()
        self.assertTrue(connection.closed)
        self.assertFalse(source.running)

    def test_rejected_websocket_falls_back_to_polling(self):
        client = FakeClient([server_item("S1")])
        attempts = []

        def connect(url):
            attempts.append(url)
            raise ClosedByServer(4403)

        source = self.make_source(client, REALTIME_SETTINGS, ws_connect=connect)
        with self.assertLogs("services.notification_service", level="WARNING"):
            source.start()
            self.assertTrue(wait_until(lambda: self.center.status == (STATUS_POLLING, ""), timeout=8))
        self.assertEqual(len(attempts), 1, "bị từ chối thì không nối WebSocket lại nữa")
        self.assertEqual(self.server_ids(), ["S1"])

    def test_broken_websocket_with_a_working_api_falls_back_to_polling(self):
        """Cổng WebSocket sai/bị chặn nhưng API vẫn tốt: không báo lỗi, không nối lại dồn dập."""
        client = FakeClient([server_item("S1")])
        attempts = []

        def connect(url):
            attempts.append(time.monotonic())
            raise ConnectionRefusedError("cổng đóng")

        source = self.make_source(client, REALTIME_SETTINGS, ws_connect=connect)
        with mock.patch.object(NotificationServerSource, "_retry_delay", staticmethod(lambda _exc, _failures: 0.02)), \
                self.assertLogs("services.notification_service", level="WARNING"):
            source.start()
            self.assertTrue(wait_until(lambda: len(attempts) == NotificationServerSource.WS_FAILURES_BEFORE_POLLING))
            self.assertTrue(wait_until(lambda: self.center.status == (STATUS_POLLING, "")))
            time.sleep(0.4)     # vài chu kỳ hỏi định kỳ (0,05 giây) trôi qua
        self.assertEqual(len(attempts), NotificationServerSource.WS_FAILURES_BEFORE_POLLING,
                         "đang tạm hỏi định kỳ thì không thử WebSocket nữa")
        self.assertEqual(self.server_ids(), ["S1"])
        self.assertNotIn(STATUS_ERROR, [self.center.status[0]], "lịch sử vẫn tải được thì không báo lỗi")
        self.assertGreaterEqual(client.calls.count("feed"), 5, "vẫn hỏi định kỳ đều đặn")

        with self.assertLogs("services.notification_service", level="WARNING"):
            source._ws_pause_until = 0.0        # hết thời gian tạm dừng: thử nối WebSocket lại
            self.assertTrue(wait_until(
                lambda: len(attempts) > NotificationServerSource.WS_FAILURES_BEFORE_POLLING))
            source.stop()

    def test_dropped_websocket_reconnects_and_counts_from_zero_again(self):
        client = FakeClient([server_item("S1")])
        connections = []

        def connect(_url):
            connection = FakeConnection([json.dumps({"type": "connected"}), ConnectionError("rớt mạng")])
            connections.append(connection)
            return connection

        source = self.make_source(client, REALTIME_SETTINGS, ws_connect=connect)
        with mock.patch.object(NotificationServerSource, "_retry_delay", staticmethod(lambda _exc, _failures: 0.02)):
            source.start()
            # Mỗi kết nối đều nhận được tin rồi mới rớt: không bao giờ bị coi là "WebSocket hỏng hẳn"
            self.assertTrue(wait_until(lambda: len(connections) >= 6))
        self.assertEqual(source._ws_pause_until, 0.0)
        self.assertLessEqual(source._ws_failures, 1)

    def test_first_cursor_uses_the_server_clock(self):
        client = FakeClient([server_item("S1")])
        client.clock = 1_700_000_000.0          # giờ máy chủ, khác xa giờ máy này
        urls = []

        def connect(url):
            urls.append(url)
            return FakeConnection([json.dumps({"type": "connected"})])

        source = self.make_source(client, REALTIME_SETTINGS, ws_connect=connect)
        source.start()
        self.assertTrue(wait_until(lambda: bool(urls)))
        margin_ms = int(NotificationServerSource.CURSOR_MARGIN_SECONDS * 1000)
        self.assertTrue(urls[0].endswith(f"last_event_id={1_700_000_000_000 - margin_ms}-0"), urls[0])

    def test_first_cursor_falls_back_to_the_local_clock(self):
        source = NotificationServerSource(self.center, REALTIME_SETTINGS, client_factory=lambda _settings: None)
        before = time.time()
        cursor = source._initial_cursor(FakeClient())       # máy chủ không cho biết giờ
        milliseconds = int(cursor.split("-")[0])
        self.assertAlmostEqual(milliseconds / 1000, before - NotificationServerSource.CURSOR_MARGIN_SECONDS, delta=2)
        self.assertTrue(cursor.endswith("-0"))

    def test_click_during_a_sync_is_not_overwritten_by_the_stale_result(self):
        client = FakeClient([server_item("S2"), server_item("S1")])
        source = self.make_source(client)
        source.start()
        self.assertTrue(wait_until(lambda: sorted(self.server_ids()) == ["S1", "S2"]))
        # Lần tải kế tiếp: người dùng bấm "đã đọc" đúng lúc kết quả (còn ghi chưa đọc) đang trên đường về
        client.on_feed = lambda: self.center.mark_read("S2", SOURCE_SERVER)
        self.assertTrue(wait_until(lambda: ("read", "S2") in client.calls))
        for _ in range(10):         # qua vài lượt đồng bộ, trạng thái không bao giờ quay về chưa đọc
            time.sleep(0.05)
            item = next(item for item in self.center.items() if item.notification_id == "S2")
            self.assertTrue(item.read)
        self.assertEqual(self.center.unread_count, 1)

    def test_read_action_is_retried_after_a_temporary_error_only(self):
        client = FakeClient([server_item("S1"), server_item("S2")])
        client.read_errors = [NotificationApiError("Không kết nối được máy chủ thông báo (ConnectionError)"),
                              NotificationApiError("Máy chủ thông báo trả lỗi HTTP 404", 404)]
        source = self.make_source(client)
        source.start()
        self.assertTrue(wait_until(lambda: sorted(self.server_ids()) == ["S1", "S2"]))
        self.center.mark_read("S1", SOURCE_SERVER)      # lần 1: mất mạng -> gửi lại; lần 2: 404 -> bỏ
        self.assertTrue(wait_until(lambda: client.calls.count(("read", "S1")) == 2))
        time.sleep(0.3)
        self.assertEqual(client.calls.count(("read", "S1")), 2, "lỗi 404 thì không gửi lại nữa")
        item = next(item for item in self.center.items() if item.notification_id == "S1")
        self.assertTrue(item.read, "trên giao diện vẫn là đã đọc")

    def test_read_actions_are_kept_while_the_account_is_rejected(self):
        """Máy chủ từ chối tài khoản giữa phiên: thao tác "đã đọc" chưa gửi được phải còn trong hàng đợi."""
        client = FakeClient([server_item("S1"), server_item("S2")])
        client.read_errors = [NotificationApiError("Không kết nối được máy chủ thông báo (ConnectionError)"),
                              NotificationAuthError("Máy chủ thông báo từ chối tài khoản đã cấu hình", 401)]
        source = self.make_source(client)       # không start(): gọi thẳng để thứ tự hai thao tác là cố định
        source._actions.put(("read", "S1", 1))  # lỗi mạng -> chờ gửi lại (lần 2)
        source._actions.put(("read", "S2", 1))  # bị từ chối tài khoản -> dừng lượt gửi
        with self.assertRaises(NotificationAuthError):
            source._drain_actions(client)
        pending = []
        while not source._actions.empty():
            pending.append(source._actions.get_nowait())
        self.assertEqual(sorted(pending), [("read", "S1", 2), ("read", "S2", 1)],
                         "cả thao tác đang chờ gửi lại lẫn thao tác vừa bị từ chối đều phải được giữ")

    def test_retry_delay_follows_the_close_code(self):
        delay = NotificationServerSource._retry_delay
        self.assertEqual(delay(ClosedByServer(4401), 1), 0.5)
        self.assertTrue(1.0 <= delay(ClosedByServer(1012), 1) <= 5.0)
        for code in (1013, 4429):
            self.assertTrue(15.0 <= delay(ClosedByServer(code), 1) <= 30.0)
        self.assertTrue(2.0 <= delay(ConnectionError(), 1) <= 3.5)
        self.assertTrue(60.0 <= delay(ConnectionError(), 50) <= 61.5, "không chờ quá khoảng một phút")

    def test_handle_message(self):
        source = NotificationServerSource(self.center, REALTIME_SETTINGS, client_factory=lambda _settings: None)
        self.assertTrue(source._handle_message(json.dumps({"type": "connected"})))
        self.assertTrue(source._handle_message(json.dumps({"type": "replay_incomplete"})))
        for raw in (json.dumps({"type": "heartbeat"}), json.dumps({"type": "pong"}), "{hỏng", None,
                    json.dumps(["không", "phải", "dict"])):
            self.assertFalse(source._handle_message(raw))
        self.assertEqual(self.center.items(), [])

    def test_realtime_needs_the_library_and_a_ws_url(self):
        source = NotificationServerSource(self.center, SETTINGS, client_factory=lambda _settings: None,
                                          ws_connect=lambda url: None)
        self.assertIsNone(source._realtime_connect(), "không khai báo NOTIFICATION_WS_URL thì hỏi định kỳ")
        with mock.patch.dict(sys.modules, {"websockets.sync.client": None}):
            self.assertIsNone(service.default_ws_connect(), "chưa cài thư viện websockets thì trả None")

    def test_verify_tls_setting_also_applies_to_secure_websocket(self):
        """NOTIFICATION_VERIFY_TLS=0 phải có tác dụng với wss:// (chứng chỉ tự ký), không chỉ với API."""
        import ssl  # pylint: disable=import-outside-toplevel

        calls = []
        fake_module = SimpleNamespace(connect=lambda url, **options: calls.append((url, options)) or "kết nối")
        with mock.patch.dict(sys.modules, {"websockets.sync.client": fake_module}):
            self.assertEqual(service.default_ws_connect(verify_tls=False)("wss://may-chu/noti"), "kết nối")
            service.default_ws_connect(verify_tls=False)("ws://may-chu/noti")
            service.default_ws_connect(verify_tls=True)("wss://may-chu/noti")
            service.default_ws_connect()("wss://may-chu/noti")
        context = calls[0][1]["ssl"]
        self.assertEqual((context.verify_mode, context.check_hostname), (ssl.CERT_NONE, False))
        for _url, options in calls[1:]:
            self.assertNotIn("ssl", options, "chỉ tắt kiểm tra chứng chỉ khi được yêu cầu và địa chỉ là wss://")
        self.assertEqual({options["open_timeout"] for _url, options in calls}, {15})


if __name__ == "__main__":
    unittest.main()
