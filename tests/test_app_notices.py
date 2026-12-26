"""
Kiểm thử services/app_notices.py - các thông báo do chính phần mềm tạo ra (không cần giao diện, không cần CSDL):

- UpdateJournal: nhận ra phần mềm vừa được cập nhật, mỗi tài khoản chỉ được báo một lần, chịu được tệp hỏng;
- nội dung và mã (chống báo lặp) của từng thông báo: đã cập nhật, bản cập nhật chờ cài, tài khoản mới chờ
  kích hoạt, đăng nhập trên thiết bị mới, tác vụ tự động lỗi / lỡ giờ chạy.

Chạy:  python -m unittest tests.test_app_notices -v
"""
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position,protected-access
from services import app_notices
from services.app_notices import AppliedUpdate, Notice, UpdateJournal
from services.notification_service import SOURCE_LOCAL, NotificationCenter
from utils.constants import HOME_NAV, PERMISSION, SCHEDULE_NAV, UPDATE_NOTICE_DAYS
from utils.device_info import LOCAL_MACHINE_ADDRESS, SEPARATOR

EMAIL = "an@example.com"


class UpdateJournalTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "update_journal.json"
        self.now = datetime(2026, 12, 26, 8, 0, 0)

    def journal(self, version):
        return UpdateJournal(self.path, version, now=lambda: self.now)

    def state(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def test_first_run_on_a_machine_announces_nothing(self):
        journal = self.journal("1.0.4")
        self.assertIsNone(journal.applied_update(EMAIL))
        self.assertEqual(self.state(), {"version": "1.0.4"})

    def test_same_version_again_announces_nothing(self):
        self.journal("1.0.4")
        self.assertIsNone(self.journal("1.0.4").applied_update(EMAIL))

    def test_newer_version_is_announced_with_the_remembered_notes(self):
        self.journal("1.0.4").remember_notes("1.0.5", "  Sửa lỗi in báo cáo  ")
        update = self.journal("1.0.5").applied_update(EMAIL)
        self.assertEqual(update, AppliedUpdate("1.0.5", "1.0.4", "Sửa lỗi in báo cáo", self.now))
        self.assertNotIn("pending_notes", self.state(), "ghi chú của bản đã cài không cần giữ ở mục 'chờ cài' nữa")

    def test_notes_of_another_version_are_not_used(self):
        self.journal("1.0.4").remember_notes("1.0.6", "Ghi chú của bản 1.0.6")
        self.assertEqual(self.journal("1.0.5").applied_update(EMAIL).notes, "")

    def test_each_account_is_told_once_and_the_state_survives_a_restart(self):
        self.journal("1.0.4")
        journal = self.journal("1.0.5")
        journal.mark_told(EMAIL)
        self.assertIsNone(journal.applied_update(EMAIL))
        self.assertIsNone(journal.applied_update("  AN@Example.com "), "cùng tài khoản, khác cách viết")
        self.assertIsNotNone(journal.applied_update("binh@example.com"), "người khác dùng chung máy vẫn được báo")
        reopened = self.journal("1.0.5")
        self.assertIsNone(reopened.applied_update(EMAIL))
        self.assertIsNotNone(reopened.applied_update("binh@example.com"))
        self.assertNotIn("example.com", self.path.read_text(encoding="utf-8"), "không ghi nguyên email ra đĩa")

    def test_old_updates_are_no_longer_announced(self):
        self.journal("1.0.4")
        journal = self.journal("1.0.5")
        self.now += timedelta(days=UPDATE_NOTICE_DAYS, minutes=1)
        self.assertIsNone(journal.applied_update(EMAIL))
        self.assertIsNotNone(journal.applied_update(EMAIL, within_days=UPDATE_NOTICE_DAYS + 1))

    def test_going_back_to_an_older_version_announces_nothing(self):
        self.journal("1.0.5")
        self.assertIsNone(self.journal("1.0.4").applied_update(EMAIL))
        self.assertEqual(self.state(), {"version": "1.0.4"})
        # Lên lại bản mới thì báo như bình thường
        self.assertEqual(self.journal("1.0.6").applied_update(EMAIL).previous, "1.0.4")

    def test_versions_are_compared_as_versions_not_as_text(self):
        self.journal("1.0.9")
        self.assertIsNotNone(self.journal("1.0.10").applied_update(EMAIL))

    def test_unreadable_versions_announce_nothing(self):
        self.journal("bản thử")
        self.assertIsNone(self.journal("1.0.5").applied_update(EMAIL))
        self.assertIsNone(self.journal("không rõ").applied_update(EMAIL))

    def test_unknown_current_version_changes_nothing(self):
        self.journal("1.0.4")
        journal = self.journal("")
        self.assertIsNone(journal.applied_update(EMAIL))
        journal.mark_told(EMAIL)
        self.assertEqual(self.state(), {"version": "1.0.4"})

    def test_broken_file_is_treated_as_missing(self):
        for content in ("{không phải json", "[1, 2]", ""):
            self.path.write_text(content, encoding="utf-8")
            if content != "[1, 2]":       # Tệp hỏng thì có một dòng cảnh báo trong log
                with self.assertLogs(app_notices.logger, "WARNING"):
                    journal = self.journal("1.0.5")
            else:
                journal = self.journal("1.0.5")
            self.assertIsNone(journal.applied_update(EMAIL), content)
            self.assertEqual(self.state(), {"version": "1.0.5"})

    def test_broken_fields_do_not_raise(self):
        self.path.write_text(json.dumps({"version": "1.0.5", "previous": "1.0.4", "updated_at": "hôm qua",
                                         "told": "không phải danh sách", "pending_notes": "sai kiểu"}),
                             encoding="utf-8")
        journal = self.journal("1.0.5")
        self.assertIsNone(journal.applied_update(EMAIL))
        journal.mark_told(EMAIL)
        journal.remember_notes("1.0.6", "Ghi chú")
        self.assertEqual(self.state()["pending_notes"], {"1.0.6": "Ghi chú"})

    def test_unwritable_folder_never_raises(self):
        with mock.patch.object(app_notices, "atomic_write", side_effect=OSError("đĩa chỉ đọc")), \
                self.assertLogs(app_notices.logger, "WARNING"):
            journal = self.journal("1.0.5")
            journal.remember_notes("1.0.6", "Ghi chú")
            journal.mark_told(EMAIL)
            self.assertIsNone(journal.applied_update(EMAIL))

    def test_notes_are_written_only_when_they_change(self):
        journal = self.journal("1.0.4")
        with mock.patch.object(app_notices, "atomic_write") as write:
            journal.remember_notes("1.0.5", "Ghi chú")
            journal.remember_notes("1.0.5", "Ghi chú")       # mỗi lượt kiểm tra cập nhật gọi lại một lần
            journal.remember_notes("", "bỏ qua")
            self.assertEqual(write.call_count, 1)
            journal.remember_notes("1.0.5", "x" * 5000)
            self.assertEqual(write.call_count, 2)
        self.assertEqual(len(journal._state["pending_notes"]["1.0.5"]), 1000)


class UpdateNoticeTests(unittest.TestCase):
    def test_updated_notice(self):
        notice = app_notices.updated_notice(AppliedUpdate("1.0.5", "1.0.4", "Sửa lỗi in báo cáo"), "MAY-KETOAN")
        self.assertEqual(notice.title, "Phần mềm đã cập nhật lên phiên bản 1.0.5")
        self.assertIn("Máy MAY-KETOAN đã được cập nhật từ phiên bản 1.0.4 lên 1.0.5.", notice.body)
        self.assertIn("Nội dung thay đổi:\nSửa lỗi in báo cáo", notice.body)
        self.assertEqual((notice.severity, notice.kind, notice.persist), ("success", "update", True))
        self.assertEqual(notice.notification_id, "app.updated.1.0.5.MAY-KETOAN")

    def test_updated_notice_without_notes_or_machine_name(self):
        notice = app_notices.updated_notice(AppliedUpdate("1.0.5", "1.0.4"))
        self.assertEqual(notice.body, "Phần mềm trên máy này đã được cập nhật từ phiên bản 1.0.4 lên 1.0.5.")
        self.assertEqual(notice.notification_id, "app.updated.1.0.5.local")

    def test_pending_update_notice_is_not_saved(self):
        notice = app_notices.pending_update_notice("1.0.6")
        self.assertFalse(notice.persist)
        self.assertEqual(notice.notification_id, "app.update.pending.1.0.6")
        self.assertIn("1.0.6", notice.body)
        self.assertIn("Đóng chương trình", notice.body)

    def test_add_to_center_keeps_one_entry_per_event(self):
        center = NotificationCenter()
        notice = app_notices.updated_notice(AppliedUpdate("1.0.5", "1.0.4"), "MAY-A")
        notice.add_to(center)
        notice.add_to(center)
        item, = center.items()
        self.assertEqual((item.title, item.kind, item.severity, item.source, item.persist),
                         (notice.title, "update", "success", SOURCE_LOCAL, True))
        app_notices.pending_update_notice("1.0.6").add_to(center)
        self.assertFalse(center.items()[0].persist)


class AccountNoticeTests(unittest.TestCase):
    def test_new_account_notice(self):
        notice = app_notices.new_account_notice("Nguyễn Văn An", EMAIL, "U00000000000012")
        self.assertEqual(notice.title, "Tài khoản mới chờ kích hoạt")
        self.assertIn(f"Nguyễn Văn An ({EMAIL})", notice.body)
        self.assertIn(HOME_NAV, notice.body)
        self.assertIn("Kích hoạt tài khoản", notice.body)
        self.assertEqual((notice.kind, notice.notification_id), ("account", "account.pending.U00000000000012"))

    def test_new_account_notice_without_a_user_id_falls_back_to_the_email(self):
        self.assertEqual(app_notices.new_account_notice("", "  An@Example.com ").notification_id,
                         "account.pending.an@example.com")
        self.assertIn("Một người dùng", app_notices.new_account_notice("", "").body)

    def test_admins_are_notified(self):
        database = mock.Mock()
        database.send_notification.return_value = {"success": True, "data": [(1,), (2,)]}
        self.assertTrue(app_notices.notify_new_account(database, "An", EMAIL, "U1"))
        (title, body), options = database.send_notification.call_args
        self.assertEqual(title, "Tài khoản mới chờ kích hoạt")
        self.assertIn(EMAIL, body)
        self.assertEqual(options, {"severity": "info", "kind": "account", "source_id": "account.pending.U1",
                                   "permission": PERMISSION["ADMIN"]})

    def test_notifying_never_raises_and_never_blocks_registration(self):
        self.assertFalse(app_notices.notify_new_account(object(), "An", EMAIL, "U1"), "dịch vụ CSDL không hỗ trợ")
        database = mock.Mock()
        database.send_notification.return_value = {"success": False, "code": "NOTIFICATIONS_UNAVAILABLE"}
        self.assertFalse(app_notices.notify_new_account(database, "An", EMAIL, "U1"))
        database.send_notification.side_effect = RuntimeError("mất kết nối")
        with self.assertLogs(app_notices.logger, "WARNING"):
            self.assertFalse(app_notices.notify_new_account(database, "An", EMAIL, "U1"))

    def test_activation_resolves_the_notice_for_every_admin(self):
        database = mock.Mock()
        database.resolve_notifications.return_value = {"success": True}
        self.assertTrue(app_notices.resolve_new_account(database, "U1"))
        database.resolve_notifications.assert_called_once_with("account.pending.U1")
        self.assertFalse(app_notices.resolve_new_account(database, ""))
        self.assertFalse(app_notices.resolve_new_account(object(), "U1"))
        database.resolve_notifications.side_effect = RuntimeError("mất kết nối")
        with self.assertLogs(app_notices.logger, "WARNING"):
            self.assertFalse(app_notices.resolve_new_account(database, "U1"))


def device(machine, user="an", address=""):
    """Chuỗi DeviceInfo như phần mềm ghi vào dbo.AuthSessions."""
    text = SEPARATOR.join((machine, user, "Windows 11", "App (local, Session)"))
    return f"{text}{SEPARATOR}{address}" if address else text


def session(machine, *, current=False, created=None, **options):
    return {"DeviceInfo": device(machine, **options) if machine is not None else "Windows-11 (kiểu cũ)",
            "CreatedAt": created, "IsCurrent": 1 if current else 0}


class NewDeviceNoticeTests(unittest.TestCase):
    def test_login_on_a_machine_not_seen_before(self):
        created = datetime(2026, 12, 26, 2, 30, 0, tzinfo=timezone.utc)
        notice = app_notices.new_device_notice([
            session("MAY-LA", current=True, created=created, user="khach", address="192.168.1.77"),
            session("MAY-KETOAN"), session("MAY-KETOAN")])
        self.assertEqual(notice.title, "Đăng nhập trên thiết bị mới")
        self.assertIn("máy MAY-LA", notice.body)
        self.assertIn("người dùng Windows khach", notice.body)
        self.assertIn("192.168.1.77", notice.body)
        self.assertIn(f"{created.astimezone():%H:%M ngày %d/%m/%Y}", notice.body)
        self.assertIn("Quên mật khẩu?", notice.body)
        self.assertEqual((notice.severity, notice.kind, notice.notification_id),
                         ("warning", "security", "auth.new_device.MAY-LA"))

    def test_known_machine_is_not_announced(self):
        self.assertIsNone(app_notices.new_device_notice([session("MAY-A", current=True), session("may-a")]))

    def test_first_login_ever_is_not_announced(self):
        self.assertIsNone(app_notices.new_device_notice([session("MAY-A", current=True)]))

    def test_history_without_machine_names_is_not_enough_to_call_it_new(self):
        self.assertIsNone(app_notices.new_device_notice([session("MAY-A", current=True), session(None)]))

    def test_missing_or_unusable_rows(self):
        self.assertIsNone(app_notices.new_device_notice([]))
        self.assertIsNone(app_notices.new_device_notice(None))
        self.assertIsNone(app_notices.new_device_notice([session("MAY-A"), session("MAY-B")]), "không rõ phiên nào")
        self.assertIsNone(app_notices.new_device_notice([session(None, current=True), session("MAY-B")]))

    def test_without_details(self):
        notice = app_notices.new_device_notice([session("MAY-LA", current=True, user=""), session("MAY-KETOAN")])
        self.assertIn("Tài khoản của bạn vừa đăng nhập trên máy MAY-LA.", notice.body)

    def test_app_running_on_the_database_server_itself(self):
        notice = app_notices.new_device_notice([
            session("MAY-CHU", current=True, address=LOCAL_MACHINE_ADDRESS), session("MAY-KETOAN")])
        self.assertIn("(người dùng Windows an, chạy ngay trên máy chủ CSDL)", notice.body)


class SchedulerNoticeTests(unittest.TestCase):
    TODAY = date(2026, 12, 26)

    @staticmethod
    def event(kind, job_id="backup", name="Sao lưu CSDL", error=None):
        return SimpleNamespace(kind=kind, job_id=job_id, name=name, error=error)

    def test_error(self):
        notice = app_notices.scheduler_notice(self.event("error", error=RuntimeError("x" * 500)), self.TODAY)
        self.assertEqual(notice.title, "Tác vụ tự động lỗi: Sao lưu CSDL")
        self.assertEqual(len(notice.body), 300)
        self.assertEqual((notice.severity, notice.kind), ("error", "scheduler"))
        self.assertEqual(notice.notification_id, "scheduler.error.20261226.backup")

    def test_missed(self):
        notice = app_notices.scheduler_notice(self.event("missed"), self.TODAY)
        self.assertEqual(notice.title, "Tác vụ tự động bị lỡ giờ chạy: Sao lưu CSDL")
        self.assertIn(SCHEDULE_NAV, notice.body)
        self.assertEqual((notice.severity, notice.notification_id), ("warning", "scheduler.missed.20261226.backup"))

    def test_success_and_skipped_runs_are_not_announced(self):
        for kind in ("executed", "skipped", ""):
            self.assertIsNone(app_notices.scheduler_notice(self.event(kind), self.TODAY))

    def test_a_task_failing_all_day_makes_one_notification_per_day(self):
        center = NotificationCenter()
        for attempt in range(5):
            app_notices.scheduler_notice(self.event("error", error=f"lần {attempt}"), self.TODAY).add_to(center)
        app_notices.scheduler_notice(self.event("error", job_id="cleanup", name="Dọn phiên"), self.TODAY).add_to(center)
        app_notices.scheduler_notice(self.event("missed"), self.TODAY).add_to(center)
        self.assertEqual(len(center.items()), 3)
        latest = next(item for item in center.items() if item.notification_id == "scheduler.error.20261226.backup")
        self.assertEqual(latest.body, "lần 4", "thông báo giữ nội dung của lần lỗi gần nhất")
        tomorrow = app_notices.scheduler_notice(self.event("error"), self.TODAY + timedelta(days=1))
        self.assertEqual(tomorrow.notification_id, "scheduler.error.20261227.backup")

    def test_very_long_task_keys_still_fit_the_identifier_column(self):
        notice = app_notices.scheduler_notice(self.event("error", job_id="k" * 300), self.TODAY)
        self.assertEqual(len(notice.notification_id), 128)
        self.assertTrue(notice.notification_id.startswith("scheduler.error.20261226."))


class NoticeSendTests(unittest.TestCase):
    def test_send_passes_the_fixed_identifier(self):
        database = mock.Mock()
        Notice("Bảo trì tối nay", "Từ 22 giờ", "warning", "system", "maintenance.20261226").send(database, everyone=True)
        database.send_notification.assert_called_once_with(
            "Bảo trì tối nay", "Từ 22 giờ", severity="warning", kind="system", source_id="maintenance.20261226",
            everyone=True)


if __name__ == "__main__":
    unittest.main()
