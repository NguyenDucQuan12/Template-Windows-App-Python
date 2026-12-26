"""
Kiểm thử việc LƯU thông báo của chuông vào CSDL (không cần giao diện, không cần SQL Server):

- services/database_service : save_notification, list_notifications, mark_notifications_read,
                              send_notification, resolve_notifications, purge_notifications,
                              list_own_login_devices (kiểm tra câu lệnh và tham số gửi đi);
- services/notification_store: luồng nền nạp thông báo lúc đăng nhập, ghi phần thay đổi, nhận thông báo từ
                              máy khác, xóa thông báo quá hạn, chịu được CSDL chưa có bảng / mất kết nối.

Bảng dbo.UserNotifications được giả lập trong bộ nhớ (FakeNotificationDatabase).

Chạy:  python -m unittest tests.test_notification_store -v
"""
import os
import sys
import threading
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position,protected-access
from services import database_service
from services.notification_service import (EVENT_ADDED, EVENT_RESET, SOURCE_LOCAL, SOURCE_SERVER, Notification,
                                           NotificationCenter)
from services.notification_store import NotificationStore, notification_from_row
from tests.test_login_sessions import failed, make_database, ok
from tests.test_notification_service import wait_until
from utils.constants import NOTIFICATION_KEEP_DAYS

EMAIL = "an@example.com"
UTC_NOW = datetime(2026, 12, 26, 3, 0, 0, tzinfo=timezone.utc)


# ----------------------------------------------------------------------------------------------------------
# services/database_service.py: các hàm của bảng dbo.UserNotifications
# ----------------------------------------------------------------------------------------------------------

class SaveNotificationTests(unittest.TestCase):
    def test_merge_statement_and_parameters(self):
        database, calls = make_database()
        created = datetime(2026, 12, 26, 10, 0, 0, tzinfo=timezone(timedelta(hours=7)))
        result = database.save_notification(EMAIL, "local", "app.updated.1.2.0", "Đã cập nhật", "Nội dung",
                                            severity="success", kind="update", created_at=created, read=True)
        self.assertTrue(result["success"])
        query, params, transactional = calls[0]
        self.assertIn("MERGE dbo.UserNotifications WITH (HOLDLOCK)", query)
        self.assertIn("WHERE u.Email = ?", query)
        self.assertTrue(transactional)
        # Giờ được đổi sang UTC, không kèm múi giờ (kiểu của cột CreatedAt)
        self.assertEqual(params, (datetime(2026, 12, 26, 3, 0, 0), 1, "local", "app.updated.1.2.0", "Đã cập nhật",
                                  "Nội dung", "success", "update", EMAIL))

    def test_defaults_and_clipping(self):
        database, calls = make_database()
        database.save_notification(EMAIL, "server", "N1", "T" * 300, "B" * 3000, severity="lạ", kind="K" * 100)
        params = calls[0][1]
        self.assertEqual(params[:2], (None, 0), "không truyền giờ thì để CSDL tự lấy giờ; mặc định là chưa đọc")
        self.assertEqual((len(params[4]), len(params[5]), params[6], len(params[7])), (200, 2000, "info", 64))

    def test_read_state_is_never_written_back_to_unread(self):
        database, calls = make_database()
        database.save_notification(EMAIL, "local", "a", "Tiêu đề")
        self.assertIn("ELSE t.ReadAt END", calls[0][0])

    def test_invalid_input_is_rejected_before_any_query(self):
        database, calls = make_database()
        for arguments in ((EMAIL, "local", "", "T"), (EMAIL, "", "a", "T"), (EMAIL, "local", "a" * 129, "T"),
                          ("không phải email", "local", "a", "T")):
            with self.assertRaises(ValueError, msg=arguments):
                database.save_notification(*arguments)
        with self.assertRaises(ValueError):
            database.save_notification(EMAIL, "local", "a", "T", created_at="2026-12-26")
        self.assertEqual(calls, [])

    def test_missing_table_is_reported_once_and_not_retried_for_a_while(self):
        database, calls = make_database(failed("MISSING_SCHEMA"), ok())
        with self.assertLogs(database_service.logger, "WARNING") as logs:
            first = database.save_notification(EMAIL, "local", "a", "T")
        self.assertEqual((first["success"], first["code"]), (False, "NOTIFICATIONS_UNAVAILABLE"))
        self.assertIn("08_table_user_notifications.sql", logs.output[0])
        # Trong thời gian tạm nghỉ: mọi hàm thông báo trả lỗi ngay, không gửi câu lệnh nào
        for call in (lambda: database.save_notification(EMAIL, "local", "b", "T"),
                     lambda: database.list_notifications(EMAIL),
                     lambda: database.mark_notifications_read(EMAIL),
                     lambda: database.send_notification("T", everyone=True),
                     lambda: database.resolve_notifications("a"),
                     database.purge_notifications):
            self.assertEqual(call()["code"], "NOTIFICATIONS_UNAVAILABLE")
        self.assertEqual(len(calls), 1)
        # Hết thời gian tạm nghỉ (quản trị viên đã chạy script): tự dùng lại
        database._notification_retry_at = 1.0
        self.assertTrue(database.save_notification(EMAIL, "local", "b", "T")["success"])
        self.assertEqual(len(calls), 2)

    def test_other_errors_are_passed_through(self):
        database, _calls = make_database(failed("CONNECTION_FAILED"))
        self.assertEqual(database.save_notification(EMAIL, "local", "a", "T")["code"], "CONNECTION_FAILED")
        self.assertEqual(database._notification_retry_at, 0.0)


class ListNotificationsTests(unittest.TestCase):
    ROW = {"NotificationId": 7, "Source": "local", "SourceId": "a", "Title": "T", "Body": "", "Severity": "info",
           "Kind": "", "CreatedAt": datetime(2026, 12, 26, 2, 0, 0), "ReadAt": None,
           "NowUtc": datetime(2026, 12, 26, 3, 0, 0)}

    def test_history_query(self):
        database, calls = make_database(ok([dict(self.ROW)]))
        result = database.list_notifications(EMAIL, days=30, limit=200)
        query, params, transactional = calls[0]
        self.assertEqual(params, (200, EMAIL, 30))
        self.assertFalse(transactional)
        self.assertIn("ORDER BY n.CreatedAt DESC, n.NotificationId DESC", query)
        self.assertNotIn("n.NotificationId > ?", query)
        row = result["records"][0]
        self.assertEqual(row["CreatedAt"], datetime(2026, 12, 26, 2, 0, 0, tzinfo=timezone.utc))
        self.assertEqual(row["NowUtc"], UTC_NOW)
        self.assertIsNone(row["ReadAt"])
        self.assertEqual(result["data"][0][0], 7)

    def test_change_query(self):
        database, calls = make_database()
        since = datetime(2026, 12, 26, 10, 0, 0, tzinfo=timezone(timedelta(hours=7)))
        database.list_notifications(EMAIL, after_id=41, read_since=since)
        query, params, _transactional = calls[0]
        self.assertIn("AND (n.NotificationId > ? OR n.ReadAt >= ?)", query)
        self.assertIn("ORDER BY n.NotificationId", query)
        self.assertEqual(params, (200, EMAIL, 30, 41, datetime(2026, 12, 26, 3, 0, 0)))
        database.list_notifications(EMAIL, after_id=0)
        self.assertIn("AND (n.NotificationId > ?)", calls[1][0])
        self.assertEqual(calls[1][1], (200, EMAIL, 30, 0))

    def test_invalid_input(self):
        database, calls = make_database()
        for options in ({"days": 0}, {"limit": 0}, {"after_id": -1}, {"after_id": True}, {"after_id": "5"},
                        {"after_id": 1, "read_since": "hôm qua"}):
            with self.assertRaises(ValueError, msg=options):
                database.list_notifications(EMAIL, **options)
        self.assertEqual(calls, [])


class MarkAndSendTests(unittest.TestCase):
    def test_mark_everything_read(self):
        database, calls = make_database()
        self.assertTrue(database.mark_notifications_read(EMAIL)["success"])
        query, params, _transactional = calls[0]
        self.assertIn("SET ReadAt = SYSUTCDATETIME()", query)
        self.assertIn("n.ReadAt IS NULL", query)
        self.assertEqual(params, (EMAIL,))

    def test_mark_selected_in_batches(self):
        database, calls = make_database()
        keys = [("local", f"id-{index}") for index in range(85)]
        self.assertTrue(database.mark_notifications_read(EMAIL, keys)["success"])
        self.assertEqual([len(call[1]) for call in calls], [1 + 80, 1 + 80, 1 + 10])
        self.assertEqual(calls[2][1], (EMAIL, "local", "id-80", "local", "id-81", "local", "id-82", "local", "id-83",
                                       "local", "id-84"))
        self.assertEqual(calls[2][0].count("(n.Source = ? AND n.SourceId = ?)"), 5)

    def test_mark_nothing_sends_nothing(self):
        database, calls = make_database()
        self.assertTrue(database.mark_notifications_read(EMAIL, [])["success"])
        self.assertEqual(calls, [])

    def test_mark_stops_at_the_first_failed_batch(self):
        database, calls = make_database(failed("CONNECTION_FAILED"))
        result = database.mark_notifications_read(EMAIL, [("local", str(index)) for index in range(50)])
        self.assertFalse(result["success"])
        self.assertEqual(len(calls), 1)

    def test_send_to_everyone_with_a_permission(self):
        database, calls = make_database(ok([{"NotificationId": 11}, {"NotificationId": 12}]))
        result = database.send_notification("Tài khoản mới chờ kích hoạt", "Nội dung", permission="Admin",
                                            kind="account", source_id="account.pending.U1")
        self.assertEqual(len(result["data"]), 2)
        query, params, _transactional = calls[0]
        self.assertIn("u.IsActivate = 1", query)
        self.assertIn("AND u.Privilege = ?", query)
        self.assertIn("NOT EXISTS", query)
        self.assertEqual(params, ("local", "account.pending.U1", "Tài khoản mới chờ kích hoạt", "Nội dung", "info",
                                  "account", "Admin"))

    def test_send_to_one_account_or_everyone(self):
        database, calls = make_database()
        database.send_notification("Xin chào", email=EMAIL)
        self.assertIn("AND u.Email = ?", calls[0][0])
        self.assertEqual(calls[0][1][-1], EMAIL)
        self.assertTrue(calls[0][1][1].startswith("sent-"), "không truyền mã thì tự sinh mã mới")
        database.send_notification("Bảo trì tối nay", everyone=True, severity="warning")
        self.assertIn("AND 1 = 1", calls[1][0])
        self.assertEqual(len(calls[1][1]), 6)
        self.assertNotEqual(calls[0][1][1], calls[1][1][1])

    def test_send_needs_exactly_one_group_of_recipients(self):
        database, calls = make_database()
        for options in ({}, {"email": EMAIL, "everyone": True}, {"email": EMAIL, "permission": "Admin"},
                        {"permission": "Chủ tịch"}, {"everyone": "có"}, {"email": "sai"}):
            with self.assertRaises(ValueError, msg=options):
                database.send_notification("T", **options)
        self.assertEqual(calls, [])

    def test_resolve_for_all_recipients(self):
        database, calls = make_database()
        database.resolve_notifications("account.pending.U1")
        query, params, _transactional = calls[0]
        self.assertIn("WHERE Source = ? AND SourceId = ? AND ReadAt IS NULL", query)
        self.assertEqual(params, ("local", "account.pending.U1"))
        with self.assertRaises(ValueError):
            database.resolve_notifications("")

    def test_purge(self):
        database, calls = make_database(ok([{"NotificationId": 1}, {"NotificationId": 2}]))
        result = database.purge_notifications(days=30)
        self.assertEqual(len(result["data"]), 2)
        query, params, _transactional = calls[0]
        self.assertIn("DELETE TOP (?)", query)
        self.assertIn("WHERE CreatedAt < DATEADD(DAY, -?, SYSUTCDATETIME())", query)
        self.assertEqual(params, (1000, 30))
        for options in ({"days": 0}, {"batch_size": 0}):
            with self.assertRaises(ValueError):
                database.purge_notifications(**options)

    def test_own_login_devices(self):
        rows = [{"DeviceInfo": "MAY-A | an | Windows 11 | App (local, Session)",
                 "CreatedAt": datetime(2026, 12, 26, 2, 0, 0), "IsCurrent": 1}]
        database, calls = make_database(ok(rows))
        result = database.list_own_login_devices("token-1")
        query, params, transactional = calls[0]
        self.assertIn("ON o.UserId = s.UserId", query)
        self.assertFalse(transactional)
        self.assertEqual(params[0], 300)
        self.assertEqual(params[1], params[2])
        self.assertNotIn("token-1", [str(value) for value in params], "chỉ gửi mã băm của token")
        self.assertEqual(result["records"][0]["CreatedAt"], datetime(2026, 12, 26, 2, 0, 0, tzinfo=timezone.utc))


# ----------------------------------------------------------------------------------------------------------
# services/notification_store.py
# ----------------------------------------------------------------------------------------------------------

class FakeNotificationDatabase:
    """
    Bảng dbo.UserNotifications trong bộ nhớ, cùng tên hàm và dạng kết quả với MyDatabase.
    - failure: mã lỗi trả về cho MỌI lời gọi (giả lập chưa có bảng / mất kết nối); None = chạy bình thường.
    - Đồng hồ của "máy chủ CSDL" tăng 1 giây sau mỗi lời gọi, để thứ tự thời gian không phụ thuộc tốc độ máy.
    """

    def __init__(self):
        self.lock = threading.RLock()
        self.rows = []
        self.next_id = 1
        self.calls = []
        self.failure = None
        self.failing = set()            # Tên các hàm riêng lẻ cần giả lập lỗi kết nối
        self.bad_ids = set()            # Mã thông báo mà save_notification từ chối (ValueError)
        self._clock = datetime.now(timezone.utc)

    def now(self):
        with self.lock:
            self._clock += timedelta(seconds=1)
            return self._clock

    def _reply(self, name, records=None):
        self.calls.append(name)
        if self.failure or name in self.failing:
            return failed(self.failure or "CONNECTION_FAILED")
        return ok(records)

    def count(self, name):
        return self.calls.count(name)

    def find(self, source_id, email=EMAIL, source=SOURCE_LOCAL):
        with self.lock:
            return next((row for row in self.rows if (row["Email"], row["Source"], row["SourceId"])
                         == (email, source, source_id)), None)

    def insert(self, source_id, title="Tiêu đề", *, email=EMAIL, source=SOURCE_LOCAL, body="", severity="info",
               kind="", age=timedelta(0), read=False, notification_id=None):
        """Ghi thẳng một dòng, như thể MÁY KHÁC (hoặc send_notification) vừa ghi."""
        with self.lock:
            moment = self.now()
            row = {"NotificationId": notification_id or self.next_id, "Email": email, "Source": source,
                   "SourceId": source_id, "Title": title, "Body": body, "Severity": severity, "Kind": kind,
                   "CreatedAt": moment - age, "ReadAt": moment if read else None}
            self.next_id = max(self.next_id, row["NotificationId"]) + 1
            self.rows.append(row)
            return row

    def read_elsewhere(self, source_id, source=SOURCE_LOCAL):
        """Máy khác đánh dấu đã đọc."""
        with self.lock:
            self.find(source_id, source=source)["ReadAt"] = self.now()

    # -- các hàm của MyDatabase mà NotificationStore gọi
    def save_notification(self, email, source, source_id, title, body="", *, severity="info", kind="",
                          created_at=None, read=False):
        if source_id in self.bad_ids:
            raise ValueError("Mã thông báo quá dài")
        with self.lock:
            reply = self._reply("save")
            if not reply["success"]:
                return reply
            moment = self.now()
            created = created_at.astimezone(timezone.utc) if created_at is not None else moment
            row = self.find(source_id, email, source)
            if row is None:
                row = self.insert(source_id, email=email, source=source)
                row["ReadAt"] = None
            row.update(Title=title, Body=body, Severity=severity, Kind=kind, CreatedAt=created)
            if read and row["ReadAt"] is None:
                row["ReadAt"] = moment
            return reply

    def list_notifications(self, email, *, days=30, limit=200, after_id=None, read_since=None):
        with self.lock:
            reply = self._reply("list" if after_id is None else "changes")
            if not reply["success"]:
                return reply
            moment = self.now()
            rows = [row for row in self.rows
                    if row["Email"] == email and row["CreatedAt"] >= moment - timedelta(days=days)]
            if after_id is None:
                rows.sort(key=lambda row: (row["CreatedAt"], row["NotificationId"]), reverse=True)
            else:
                rows = [row for row in rows if row["NotificationId"] > after_id
                        or (read_since is not None and row["ReadAt"] is not None and row["ReadAt"] >= read_since)]
                rows.sort(key=lambda row: row["NotificationId"])
            return ok([{**{key: value for key, value in row.items() if key != "Email"}, "NowUtc": moment}
                       for row in rows[:limit]])

    def mark_notifications_read(self, email, keys=None):
        with self.lock:
            reply = self._reply("mark")
            if not reply["success"]:
                return reply
            moment = self.now()
            for row in self.rows:
                if row["Email"] == email and row["ReadAt"] is None and (
                        keys is None or (row["Source"], row["SourceId"]) in set(keys)):
                    row["ReadAt"] = moment
            return reply

    def purge_notifications(self, days=30, batch_size=1000):
        with self.lock:
            reply = self._reply("purge")
            if not reply["success"]:
                return reply
            limit = self.now() - timedelta(days=days)
            removed = [row for row in self.rows if row["CreatedAt"] < limit][:batch_size]
            self.rows = [row for row in self.rows if row not in removed]
            return ok([{"NotificationId": row["NotificationId"]} for row in removed])


class FastStore(NotificationStore):
    """NotificationStore thật, chỉ rút ngắn các khoảng chờ để kiểm thử chạy nhanh."""
    SETTLE_SECONDS = 0.01
    MIN_WAIT_SECONDS = 0.02
    RETRY_SECONDS = 0.05
    MAX_RETRY_SECONDS = 0.1
    UNAVAILABLE_RETRY_SECONDS = 0.1
    PURGE_RETRY_SECONDS = 0.1


class NotificationStoreTests(unittest.TestCase):
    def setUp(self):
        self.center = NotificationCenter()
        self.database = FakeNotificationDatabase()
        self.events = []
        self.center.subscribe(lambda event, item: self.events.append((event, item)))

    def start(self, store_class=FastStore, **options):
        options.setdefault("poll_seconds", 0.05)
        store = store_class(self.center, self.database, EMAIL, **options)
        self.addCleanup(store.stop, 2.0)
        self.assertTrue(store.start())
        self.assertTrue(wait_until(lambda: store._loaded), "chưa nạp xong thông báo đã lưu")
        return store

    def titles(self):
        return [item.title for item in self.center.items()]

    def added(self):
        return [item.notification_id for event, item in self.events if event == EVENT_ADDED]

    # ------------------------------------------------------------ nạp lúc đăng nhập
    def test_login_loads_saved_history_without_announcing(self):
        self.database.insert("a", "Hôm kia", age=timedelta(days=2), read=True)
        self.database.insert("b", "Hôm qua", age=timedelta(days=1), severity="warning", kind="account", body="Chi tiết")
        self.database.insert("c", "Của tài khoản khác", email="khac@example.com")
        self.database.insert("d", "Quá hạn giữ", age=timedelta(days=NOTIFICATION_KEEP_DAYS + 1))
        self.start()
        self.assertEqual(self.titles(), ["Hôm qua", "Hôm kia"])
        newest, oldest = self.center.items()
        self.assertEqual((newest.severity, newest.kind, newest.body, newest.read, newest.source),
                         ("warning", "account", "Chi tiết", False, SOURCE_LOCAL))
        self.assertTrue(oldest.read)
        self.assertEqual(self.center.unread_count, 1)
        self.assertEqual(self.added(), [], "thông báo cũ nạp lại không được coi là 'thông báo mới'")
        self.assertIn((EVENT_RESET, None), self.events)
        self.assertEqual(self.database.count("save"), 0, "vừa nạp từ CSDL thì không ghi ngược lại")

    def test_saved_times_come_back_as_local_time(self):
        row = self.database.insert("a", age=timedelta(hours=3))
        self.start()
        expected = row["CreatedAt"].astimezone().replace(tzinfo=None)
        self.assertEqual(self.center.items()[0].created_at, expected)

    def test_rows_that_cannot_be_used_are_skipped(self):
        self.assertIsNone(notification_from_row({"Source": "local", "SourceId": ""}))
        self.assertIsNone(notification_from_row(None))
        item = notification_from_row({"Source": "server", "SourceId": 15, "Title": None, "Severity": "lạ",
                                      "CreatedAt": UTC_NOW, "ReadAt": UTC_NOW})
        self.assertEqual((item.notification_id, item.title, item.severity, item.read, item.source),
                         ("15", "(không có tiêu đề)", "info", True, SOURCE_SERVER))

    # ------------------------------------------------------------ ghi phần thay đổi
    def test_new_notifications_are_saved(self):
        self.start()
        created = datetime.now().replace(microsecond=0) - timedelta(minutes=5)
        self.center.add("Đã cập nhật", "Bản 1.2.0", severity="success", kind="update",
                        notification_id="app.updated.1.2.0", created_at=created)
        self.assertTrue(wait_until(lambda: self.database.find("app.updated.1.2.0") is not None))
        row = self.database.find("app.updated.1.2.0")
        self.assertEqual((row["Title"], row["Body"], row["Severity"], row["Kind"], row["ReadAt"]),
                         ("Đã cập nhật", "Bản 1.2.0", "success", "update", None))
        self.assertEqual(row["CreatedAt"], created.astimezone(timezone.utc))

    def test_notifications_added_before_the_history_is_loaded_are_saved_too(self):
        """Thông báo "đã cập nhật" được thêm ngay lúc đăng nhập, trước khi luồng nền kịp nạp lịch sử."""
        self.center.add("Thêm sớm", notification_id="early")
        self.start()
        self.assertTrue(wait_until(lambda: self.database.find("early") is not None))

    def test_memory_only_notifications_are_not_saved(self):
        self.start()
        self.center.add("Chỉ trong lần chạy này", notification_id="temp", persist=False)
        self.center.add("Lưu lại", notification_id="kept")
        self.assertTrue(wait_until(lambda: self.database.find("kept") is not None))
        self.assertIsNone(self.database.find("temp"))

    def test_reading_is_saved(self):
        self.database.insert("a")
        self.database.insert("b")
        self.database.insert("c")
        self.start()
        self.center.mark_read("a")
        self.assertTrue(wait_until(lambda: self.database.find("a")["ReadAt"] is not None))
        self.assertIsNone(self.database.find("b")["ReadAt"])
        self.center.mark_all_read()
        self.assertTrue(wait_until(lambda: all(row["ReadAt"] is not None for row in self.database.rows)))
        self.assertEqual(self.database.count("save"), 0, "đánh dấu đã đọc không cần ghi lại cả thông báo")

    def test_changed_content_updates_the_same_row(self):
        self.start()
        self.center.add("Tác vụ lỗi", "Lần 1", notification_id="scheduler.error.x")
        self.assertTrue(wait_until(lambda: self.database.find("scheduler.error.x") is not None))
        self.center.add("Tác vụ lỗi", "Lần 2", notification_id="scheduler.error.x")
        self.assertTrue(wait_until(lambda: self.database.find("scheduler.error.x")["Body"] == "Lần 2"))
        self.assertEqual(len(self.database.rows), 1)

    def test_server_notifications_are_saved_with_their_own_source(self):
        self.start()
        self.center.replace_source(SOURCE_SERVER, [
            Notification("N1", "Từ máy chủ", created_at=datetime.now() - timedelta(hours=1), source=SOURCE_SERVER)])
        self.assertTrue(wait_until(lambda: self.database.find("N1", source=SOURCE_SERVER) is not None))
        self.assertIsNone(self.database.find("N1"))

    def test_an_identifier_the_database_rejects_is_skipped_once(self):
        self.database.bad_ids.add("quá-dài")
        self.start()
        with self.assertLogs("services.notification_store", "WARNING") as logs:
            self.center.add("Không lưu được", notification_id="quá-dài")
            self.center.add("Lưu được", notification_id="ok")
            self.assertTrue(wait_until(lambda: self.database.find("ok") is not None))
            self.center.add("Thêm nữa", notification_id="ok2")
            self.assertTrue(wait_until(lambda: self.database.find("ok2") is not None))
        self.assertEqual(len(logs.output), 1, "chỉ cảnh báo một lần cho một thông báo")
        self.assertEqual(len(self.center.items()), 3, "thông báo vẫn hiện ở chuông")

    # ------------------------------------------------------------ nhận thay đổi từ máy khác
    def test_a_notification_written_by_another_machine_arrives(self):
        self.start()
        self.database.insert("account.pending.U9", "Tài khoản mới chờ kích hoạt", kind="account")
        self.assertTrue(wait_until(lambda: self.titles() == ["Tài khoản mới chờ kích hoạt"]))
        self.assertEqual(self.added(), ["account.pending.U9"], "thông báo mới tới thì phải báo (dội bong bóng)")
        wait_until(lambda: False, 0.3)
        self.assertEqual(self.database.count("save"), 0, "thông báo lấy từ CSDL không được ghi ngược lại CSDL")

    def test_reading_on_another_machine_is_applied_here(self):
        self.database.insert("a")
        self.start()
        self.assertEqual(self.center.unread_count, 1)
        self.database.read_elsewhere("a")
        self.assertTrue(wait_until(lambda: self.center.unread_count == 0))
        wait_until(lambda: False, 0.2)
        self.assertEqual(self.database.count("mark"), 0)

    def test_own_writes_are_not_announced_again(self):
        self.start()
        self.center.add("Của máy này", notification_id="mine")
        self.assertTrue(wait_until(lambda: self.database.find("mine") is not None))
        wait_until(lambda: False, 0.3)
        self.assertEqual(self.added(), ["mine"])
        self.assertEqual(self.database.count("save"), 1)

    def test_full_resync_finds_rows_the_quick_poll_missed(self):
        class ResyncingStore(FastStore):
            RESYNC_SECONDS = 0.1

        self.database.insert("a")
        self.database.insert("b")
        store = self.start(ResyncingStore)
        # Một dòng được ghi xong muộn: mã số nhỏ hơn mốc mà lượt hỏi nhanh đã đi qua
        self.database.insert("late", "Ghi xong muộn", notification_id=store._last_id)
        self.assertTrue(wait_until(lambda: "Ghi xong muộn" in self.titles()))
        self.assertGreaterEqual(self.database.count("list"), 2)

    # ------------------------------------------------------------ dừng
    def test_stop_saves_what_is_pending_and_then_writes_nothing_more(self):
        store = self.start()
        self.database.insert("a")
        self.assertTrue(wait_until(lambda: len(self.center.items()) == 1))
        self.center.mark_read("a")
        self.center.add("Vừa tới lúc đăng xuất", notification_id="last")
        store.stop(timeout=2.0)
        self.center.clear()             # main.py xóa kho ngay sau khi dừng
        self.assertIsNotNone(self.database.find("last"), "thông báo chưa kịp lưu phải được ghi nốt lúc dừng")
        self.assertIsNotNone(self.database.find("a")["ReadAt"])
        self.assertFalse(store.running)
        self.database.insert("after", "Tới sau khi đăng xuất")
        wait_until(lambda: False, 0.3)
        self.assertEqual(self.center.items(), [], "đã dừng thì không được ghi thêm gì vào kho của người đăng nhập sau")
        self.assertFalse(store.start(), "mỗi đối tượng chỉ chạy một lượt")

    def test_start_needs_an_account_and_a_capable_database(self):
        self.assertFalse(NotificationStore.supported(object()))
        self.assertTrue(NotificationStore.supported(self.database))
        self.assertFalse(NotificationStore(self.center, self.database, "").start())
        self.assertFalse(NotificationStore(self.center, object(), EMAIL).start())
        store = NotificationStore(self.center, self.database, EMAIL)
        store.stop()
        self.assertFalse(store.start())

    # ------------------------------------------------------------ CSDL chưa sẵn sàng
    def test_missing_table_leaves_the_bell_working_and_turns_on_later(self):
        self.database.failure = "NOTIFICATIONS_UNAVAILABLE"
        store = FastStore(self.center, self.database, EMAIL, poll_seconds=0.05)
        self.addCleanup(store.stop, 2.0)
        with self.assertNoLogs("services.notification_store", "WARNING"):
            self.assertTrue(store.start())
            self.center.add("Vẫn hiện ở chuông", notification_id="x")
            self.assertTrue(wait_until(lambda: self.database.count("list") >= 2), "phải thử lại sau một lúc")
            self.assertEqual(self.titles(), ["Vẫn hiện ở chuông"])
            self.assertFalse(store._loaded)
            # Quản trị viên chạy script tạo bảng: tính năng tự bật, thông báo đang có được lưu
            self.database.failure = None
            self.assertTrue(wait_until(lambda: self.database.find("x") is not None))

    def test_outage_is_retried_and_nothing_is_lost(self):
        store = self.start()
        self.database.failure = "CONNECTION_FAILED"
        self.center.add("Trong lúc mất kết nối", notification_id="offline")
        self.center.add("Đã đọc trong lúc mất kết nối", notification_id="offline-read", read=True)
        self.assertTrue(wait_until(lambda: self.database.count("save") >= 2))
        self.assertTrue(store.running)
        self.database.failure = None
        self.assertTrue(wait_until(lambda: self.database.find("offline-read") is not None
                                   and self.database.find("offline") is not None))
        self.assertIsNotNone(self.database.find("offline-read")["ReadAt"])

    def test_unexpected_errors_do_not_kill_the_worker(self):
        store = self.start()
        with mock.patch.object(self.database, "save_notification", side_effect=RuntimeError("lỗi lạ")), \
                self.assertLogs("services.notification_store", "ERROR") as logs:
            self.center.add("Gặp lỗi lạ", notification_id="odd")
            self.assertTrue(wait_until(lambda: logs.output))
        self.assertTrue(store.running)
        self.assertTrue(wait_until(lambda: self.database.find("odd") is not None))

    # ------------------------------------------------------------ xóa thông báo quá hạn
    def test_expired_rows_are_purged_at_login(self):
        self.database.insert("old-1", age=timedelta(days=NOTIFICATION_KEEP_DAYS + 1))
        self.database.insert("old-2", age=timedelta(days=45), email="khac@example.com")
        self.database.insert("fresh", age=timedelta(days=NOTIFICATION_KEEP_DAYS - 1))
        self.start()
        self.assertTrue(wait_until(lambda: [row["SourceId"] for row in self.database.rows] == ["fresh"]))
        self.assertEqual(self.titles(), ["Tiêu đề"])

    def test_a_reissued_notification_becomes_a_new_row_after_the_retention(self):
        """Thông báo có mã cố định được báo lại sau hạn giữ: dòng cũ (đã đọc) bị xóa trước, không bị ghi đè."""
        self.database.insert("auth.new_device.MAY-A", "Cũ", age=timedelta(days=40), read=True)
        self.center.add("Đăng nhập trên thiết bị mới", notification_id="auth.new_device.MAY-A")
        self.start()
        self.assertTrue(wait_until(lambda: (self.database.find("auth.new_device.MAY-A") or {}).get("Title")
                                   == "Đăng nhập trên thiết bị mới"))
        self.assertIsNone(self.database.find("auth.new_device.MAY-A")["ReadAt"])
        self.assertEqual(len(self.database.rows), 1)

    def test_purge_failure_does_not_block_saving(self):
        self.database.failing.add("purge")
        self.start()
        self.center.add("Vẫn được lưu", notification_id="x")
        self.assertTrue(wait_until(lambda: self.database.find("x") is not None))
        self.assertTrue(wait_until(lambda: self.database.count("purge") >= 2), "xóa không được thì thử lại sau")


if __name__ == "__main__":
    unittest.main()
