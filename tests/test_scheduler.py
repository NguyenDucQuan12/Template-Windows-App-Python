"""
Kiểm thử bộ lập lịch (schedule_work.scheduler) với đồng hồ giả.

Chạy:  python -m unittest discover -s tests -t . -v
"""
import os
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
from schedule_work.schedule_work import Schedule_Auto
from schedule_work.scheduler import (
    DailyTrigger,
    IntervalTrigger,
    JobScheduler,
    MonthlyTrigger,
    WeeklyTrigger,
    parse_clock,
)


class FakeClock:
    """Đồng hồ điều khiển bằng tay để kiểm thử lịch mà không phải chờ thời gian thật."""

    def __init__(self, start: datetime) -> None:
        self._now = start
        self._lock = threading.Lock()

    def __call__(self) -> datetime:
        with self._lock:
            return self._now

    def set(self, moment: datetime) -> None:
        with self._lock:
            self._now = moment

    def advance(self, **kwargs) -> None:
        with self._lock:
            self._now += timedelta(**kwargs)


def wait_until(predicate, timeout: float = 3.0) -> bool:
    """Chờ tới khi predicate() đúng hoặc hết thời gian."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


class ParseClockTests(unittest.TestCase):
    def test_accepts_numbers_and_strings(self):
        self.assertEqual(parse_clock(7, 30).strftime("%H:%M:%S"), "07:30:00")
        self.assertEqual(parse_clock("7", "5").strftime("%H:%M:%S"), "07:05:00")
        self.assertEqual(parse_clock("07:30").strftime("%H:%M:%S"), "07:30:00")
        self.assertEqual(parse_clock("23:59:58").strftime("%H:%M:%S"), "23:59:58")
        self.assertEqual(parse_clock(0).strftime("%H:%M:%S"), "00:00:00")

    def test_rejects_invalid(self):
        for bad in ((24, 0), (7, 60), ("ab", "cd"), ("7:5:1:2", None), (None, None)):
            with self.assertRaises(ValueError):
                parse_clock(*bad)


class TriggerTests(unittest.TestCase):
    def test_daily(self):
        trigger = DailyTrigger(7, 30)
        self.assertEqual(trigger.next_after(datetime(2026, 1, 10, 6, 0)), datetime(2026, 1, 10, 7, 30))
        self.assertEqual(trigger.next_after(datetime(2026, 1, 10, 7, 30)), datetime(2026, 1, 11, 7, 30))
        self.assertEqual(trigger.previous_at_or_before(datetime(2026, 1, 10, 7, 30)),
                         datetime(2026, 1, 10, 7, 30))
        self.assertEqual(trigger.previous_at_or_before(datetime(2026, 1, 10, 7, 29)),
                         datetime(2026, 1, 9, 7, 30))

    def test_weekly(self):
        trigger = WeeklyTrigger(["MON", 3], "08:00")    # Thứ 2 và Thứ 5
        # 2026-01-07 là Thứ 4
        self.assertEqual(trigger.next_after(datetime(2026, 1, 7, 9, 0)), datetime(2026, 1, 8, 8, 0))
        self.assertEqual(trigger.next_after(datetime(2026, 1, 8, 8, 0)), datetime(2026, 1, 12, 8, 0))
        self.assertEqual(trigger.previous_at_or_before(datetime(2026, 1, 7, 9, 0)),
                         datetime(2026, 1, 5, 8, 0))
        with self.assertRaises(ValueError):
            WeeklyTrigger(["XYZ"], 8, 0)
        with self.assertRaises(ValueError):
            WeeklyTrigger([], 8, 0)

    def test_monthly_clamps_to_last_day(self):
        trigger = MonthlyTrigger(31, 17, 0)
        self.assertEqual(trigger.next_after(datetime(2026, 1, 31, 18, 0)), datetime(2026, 2, 28, 17, 0))
        self.assertEqual(trigger.next_after(datetime(2028, 1, 31, 18, 0)), datetime(2028, 2, 29, 17, 0))
        self.assertEqual(trigger.next_after(datetime(2026, 4, 1, 0, 0)), datetime(2026, 4, 30, 17, 0))

    def test_monthly_without_clamp_skips_short_months(self):
        trigger = MonthlyTrigger(31, 17, 0, clamp=False)
        self.assertEqual(trigger.next_after(datetime(2026, 1, 31, 18, 0)), datetime(2026, 3, 31, 17, 0))
        with self.assertRaises(ValueError):
            MonthlyTrigger(0, 1, 0)
        with self.assertRaises(ValueError):
            MonthlyTrigger(32, 1, 0)

    def test_interval(self):
        trigger = IntervalTrigger(minutes=15)
        self.assertEqual(trigger.next_after(datetime(2026, 1, 1, 0, 0)), datetime(2026, 1, 1, 0, 15))
        with self.assertRaises(ValueError):
            IntervalTrigger()


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock(datetime(2026, 3, 10, 6, 0, 0))
        self.tempdir = tempfile.TemporaryDirectory()
        self.state_path = os.path.join(self.tempdir.name, "state.json")
        self.schedulers = []

    def tearDown(self):
        for scheduler in self.schedulers:
            scheduler.shutdown(wait=True, timeout=2.0)
        self.tempdir.cleanup()

    def make(self, **kwargs) -> JobScheduler:
        options = dict(clock=self.clock, max_wait_seconds=0.01, catch_up_delay_seconds=0.0,
                       state_path=self.state_path)
        options.update(kwargs)
        scheduler = JobScheduler(**options)
        self.schedulers.append(scheduler)
        scheduler.start()
        return scheduler

    def test_daily_job_runs_at_time_and_repeats(self):
        runs = []
        scheduler = self.make()
        job = scheduler.add_daily_job(lambda: runs.append(self.clock()), "07:00", job_id="t.daily")
        self.assertEqual(job.next_run, datetime(2026, 3, 10, 7, 0))
        time.sleep(0.1)
        self.assertEqual(runs, [])                       # Chưa tới giờ

        self.clock.set(datetime(2026, 3, 10, 7, 0, 1))
        self.assertTrue(wait_until(lambda: len(runs) == 1))
        self.assertTrue(wait_until(lambda: job.last_status == "ok"))
        self.assertEqual(job.next_run, datetime(2026, 3, 11, 7, 0))

        self.clock.set(datetime(2026, 3, 11, 7, 0, 2))
        self.assertTrue(wait_until(lambda: len(runs) == 2))
        self.assertEqual(job.run_count, 2)

    def test_exception_does_not_stop_the_schedule(self):
        calls = []

        def flaky():
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("lỗi lần đầu")

        scheduler = self.make()
        job = scheduler.add_daily_job(flaky, 7, 0, job_id="t.flaky")
        self.clock.set(datetime(2026, 3, 10, 7, 0, 1))
        self.assertTrue(wait_until(lambda: job.last_status == "error"))
        self.assertIn("RuntimeError", job.last_error)
        self.assertTrue(scheduler.running)

        self.clock.set(datetime(2026, 3, 11, 7, 0, 1))
        self.assertTrue(wait_until(lambda: job.last_status == "ok"))
        self.assertEqual(len(calls), 2)
        self.assertEqual(job.error_count, 1)

    def test_retry_after_failure(self):
        calls = []

        def flaky():
            calls.append(self.clock())
            if len(calls) < 3:
                raise ConnectionError("mất mạng")

        scheduler = self.make()
        job = scheduler.add_daily_job(flaky, 7, 0, job_id="t.retry", max_retries=2,
                                      retry_delay_seconds=60)
        self.clock.set(datetime(2026, 3, 10, 7, 0, 1))
        self.assertTrue(wait_until(lambda: len(calls) == 1 and job.last_status == "error"))
        self.clock.advance(seconds=61)
        self.assertTrue(wait_until(lambda: len(calls) == 2 and not job.is_running))
        self.clock.advance(seconds=61)
        self.assertTrue(wait_until(lambda: job.last_status == "ok"))
        self.assertEqual(len(calls), 3)
        # Hết lượt thử lại thì không chạy thêm cho tới lịch kế tiếp
        self.clock.advance(seconds=600)
        time.sleep(0.1)
        self.assertEqual(len(calls), 3)

    def test_catch_up_after_restart(self):
        runs = []
        first = self.make()
        first.add_daily_job(lambda: runs.append("a"), 7, 0, job_id="t.catch")
        self.clock.set(datetime(2026, 3, 10, 7, 0, 1))
        self.assertTrue(wait_until(lambda: len(runs) == 1))
        self.assertTrue(wait_until(lambda: first.get_job("t.catch").last_status == "ok"))
        first.shutdown(wait=True)

        # Ứng dụng tắt qua giờ hẹn ngày 11, mở lại lúc 09:00 -> phải chạy bù đúng một lần
        self.clock.set(datetime(2026, 3, 11, 9, 0, 0))
        second = self.make()
        job = second.add_daily_job(lambda: runs.append("b"), 7, 0, job_id="t.catch")
        self.assertTrue(wait_until(lambda: runs == ["a", "b"]))
        self.assertTrue(wait_until(lambda: job.last_status == "ok"))
        self.assertEqual(job.next_run, datetime(2026, 3, 12, 7, 0))
        second.shutdown(wait=True)

        # Mở lại lần nữa cùng ngày -> KHÔNG chạy bù thêm
        self.clock.set(datetime(2026, 3, 11, 10, 0, 0))
        third = self.make()
        third.add_daily_job(lambda: runs.append("c"), 7, 0, job_id="t.catch")
        time.sleep(0.15)
        self.assertEqual(runs, ["a", "b"])

    def test_first_registration_does_not_run_immediately(self):
        runs = []
        self.clock.set(datetime(2026, 3, 10, 9, 0, 0))      # Đã qua 07:00 nhưng là lần đăng ký đầu
        scheduler = self.make()
        job = scheduler.add_daily_job(lambda: runs.append(1), 7, 0, job_id="t.first")
        time.sleep(0.15)
        self.assertEqual(runs, [])
        self.assertEqual(job.next_run, datetime(2026, 3, 11, 7, 0))

    def test_catch_up_respects_grace_and_flag(self):
        runs = []
        first = self.make()
        first.add_daily_job(lambda: runs.append("x"), 7, 0, job_id="t.grace")
        first.add_daily_job(lambda: runs.append("y"), 7, 0, job_id="t.nocatch")
        first.shutdown(wait=True)

        self.clock.set(datetime(2026, 3, 11, 12, 0, 0))     # Trễ 5 tiếng
        second = self.make()
        second.add_daily_job(lambda: runs.append("x"), 7, 0, job_id="t.grace",
                             misfire_grace_seconds=3600)
        second.add_daily_job(lambda: runs.append("y"), 7, 0, job_id="t.nocatch", catch_up=False)
        time.sleep(0.15)
        self.assertEqual(runs, [])

    def test_missed_in_process_when_catch_up_disabled(self):
        runs = []
        events = []
        scheduler = self.make()
        scheduler.add_listener(events.append)
        job = scheduler.add_daily_job(lambda: runs.append(1), 7, 0, job_id="t.sleep", catch_up=False)
        # Máy "ngủ" từ 06:00 tới 09:00
        self.clock.set(datetime(2026, 3, 10, 9, 0, 0))
        self.assertTrue(wait_until(lambda: job.last_status == "missed"))
        self.assertEqual(runs, [])
        self.assertEqual(job.next_run, datetime(2026, 3, 11, 7, 0))
        self.assertTrue(any(event.kind == "missed" for event in events))

    def test_late_run_in_process_when_catch_up_enabled(self):
        runs = []
        scheduler = self.make()
        scheduler.add_daily_job(lambda: runs.append(1), 7, 0, job_id="t.late")
        self.clock.set(datetime(2026, 3, 10, 9, 0, 0))
        self.assertTrue(wait_until(lambda: len(runs) == 1))

    def test_no_overlapping_runs(self):
        started = threading.Event()
        release = threading.Event()
        runs = []

        def slow():
            runs.append(1)
            started.set()
            release.wait(3)

        scheduler = self.make()
        job = scheduler.add_interval_job(slow, seconds=10, job_id="t.slow")
        self.clock.advance(seconds=11)
        self.assertTrue(started.wait(2))
        self.clock.advance(seconds=11)                    # Lượt kế tới hạn khi lượt trước còn chạy
        time.sleep(0.15)
        self.assertEqual(len(runs), 1)
        self.assertTrue(job.is_running)
        release.set()
        self.assertTrue(wait_until(lambda: not job.is_running))

    def test_interval_job_and_remove(self):
        runs = []
        scheduler = self.make()
        scheduler.add_interval_job(lambda: runs.append(1), seconds=30, job_id="t.interval")
        self.clock.advance(seconds=31)
        self.assertTrue(wait_until(lambda: len(runs) == 1))
        self.assertTrue(scheduler.remove_job("t.interval"))
        self.assertFalse(scheduler.remove_job("t.interval"))
        self.clock.advance(seconds=120)
        time.sleep(0.1)
        self.assertEqual(len(runs), 1)

    def test_reschedule_pause_resume_and_run_now(self):
        runs = []
        scheduler = self.make()
        job = scheduler.add_daily_job(lambda: runs.append(self.clock()), 7, 0, job_id="t.move")
        scheduler.reschedule_job("t.move", DailyTrigger(8, 15))
        self.assertEqual(job.next_run, datetime(2026, 3, 10, 8, 15))

        scheduler.pause_job("t.move")
        self.clock.set(datetime(2026, 3, 10, 8, 16))
        time.sleep(0.1)
        self.assertEqual(runs, [])

        scheduler.resume_job("t.move")
        self.assertEqual(job.next_run, datetime(2026, 3, 11, 8, 15))
        self.assertTrue(scheduler.run_job_now("t.move"))
        self.assertTrue(wait_until(lambda: len(runs) == 1))
        with self.assertRaises(KeyError):
            scheduler.run_job_now("khong-ton-tai")

    def test_run_on_ui_uses_ui_post(self):
        posted = []
        runs = []

        def ui_post(func, *args):
            posted.append(threading.current_thread().name)
            func(*args)                                  # Giả lập luồng giao diện chạy ngay
            return True

        scheduler = self.make(ui_post=ui_post)
        scheduler.add_daily_job(lambda: runs.append(1), 7, 0, job_id="t.ui", run_on_ui=True)
        self.clock.set(datetime(2026, 3, 10, 7, 0, 1))
        self.assertTrue(wait_until(lambda: len(runs) == 1))
        self.assertEqual(len(posted), 1)

    def test_state_file_is_valid_json(self):
        import json
        scheduler = self.make()
        job = scheduler.add_daily_job(lambda: None, 7, 0, job_id="t.state")
        self.clock.set(datetime(2026, 3, 10, 7, 0, 1))
        self.assertTrue(wait_until(lambda: job.last_status == "ok"))
        self.assertTrue(wait_until(lambda: os.path.exists(self.state_path)))
        scheduler.shutdown(wait=True)
        with open(self.state_path, encoding="utf-8") as stream:
            data = json.load(stream)
        self.assertEqual(data["jobs"]["t.state"]["last_status"], "ok")
        self.assertEqual(data["jobs"]["t.state"]["last_scheduled"], "2026-03-10T07:00:00")

    def test_shutdown_is_fast_and_idempotent(self):
        scheduler = self.make()
        scheduler.add_daily_job(lambda: None, 23, 0, job_id="t.stop")
        begin = time.monotonic()
        scheduler.shutdown()
        scheduler.shutdown()
        self.assertLess(time.monotonic() - begin, 1.0)
        self.assertFalse(scheduler.running)

    def test_shutdown_does_not_wait_for_job_queued_on_ui_thread(self):
        """
        Khi đóng ứng dụng, luồng giao diện gọi shutdown(wait=True). Công việc run_on_ui đã xếp hàng chờ
        chính luồng đó sẽ không bao giờ chạy được trong lúc chờ -> shutdown không được đứng đợi nó
        (bản trước làm việc thoát chương trình chậm thêm đúng bằng thời gian timeout).
        """
        queued = []
        scheduler = self.make(ui_post=lambda func, *args: queued.append((func, args)) or True)
        job = scheduler.add_daily_job(lambda: None, 7, 0, job_id="t.ui.pending", run_on_ui=True)
        self.clock.set(datetime(2026, 3, 10, 7, 0, 1))
        self.assertTrue(wait_until(lambda: len(queued) == 1))
        self.assertTrue(job.is_running)                  # đã giao cho luồng giao diện nhưng chưa chạy
        begin = time.monotonic()
        scheduler.shutdown(wait=True, timeout=3.0)
        self.assertLess(time.monotonic() - begin, 1.0)

        # Công việc ở luồng nền thì vẫn được chờ cho xong
        release = threading.Event()
        background = self.make()
        slow = background.add_daily_job(lambda: release.wait(5), 8, 0, job_id="t.bg.slow")
        self.clock.set(datetime(2026, 3, 10, 8, 0, 1))
        self.assertTrue(wait_until(lambda: slow.is_running))
        threading.Timer(0.3, release.set).start()
        begin = time.monotonic()
        background.shutdown(wait=True, timeout=3.0)
        self.assertGreaterEqual(time.monotonic() - begin, 0.2)
        self.assertFalse(slow.is_running)


class LegacyApiTests(unittest.TestCase):
    """Cách gọi cũ của Schedule_Auto vẫn phải hoạt động."""

    def test_schedule_start_restart_stop(self):
        clock = FakeClock(datetime(2026, 3, 10, 6, 0, 0))
        engine = JobScheduler(clock=clock, max_wait_seconds=0.01, catch_up_delay_seconds=0.0)
        runs = []
        try:
            auto = Schedule_Auto(engine)
            job, stop_event = auto.schedule_daily(lambda: runs.append("daily"), hour="11", minute="00")
            thread = auto.start_schedule(stop_event=stop_event, schedule_job=job)
            self.assertTrue(thread.is_alive())

            clock.set(datetime(2026, 3, 10, 11, 0, 1))
            self.assertTrue(wait_until(lambda: runs == ["daily"]))

            job, stop_event, thread = auto.restart_schedule(
                task=lambda: runs.append("moved"), hour=12, minute=0, stop_event=stop_event,
                schedule_job=job, start_schedule_in_thread=thread)
            clock.set(datetime(2026, 3, 10, 12, 0, 1))
            self.assertTrue(wait_until(lambda: runs == ["daily", "moved"]))

            auto.stop_schedule(stop_event=stop_event, schedule_job=job, start_schedule_in_thread=thread)
            self.assertFalse(thread.is_alive())
            clock.set(datetime(2026, 3, 11, 12, 0, 1))
            time.sleep(0.1)
            self.assertEqual(runs, ["daily", "moved"])

            # Lịch hằng tháng theo cách gọi cũ (có tham số day)
            monthly, monthly_stop = auto.schedule_daily(lambda: runs.append("monthly"), day=31,
                                                        hour=7, minute=5)
            auto.start_schedule(monthly_stop, monthly)
            clock.set(datetime(2026, 3, 31, 7, 5, 1))
            self.assertTrue(wait_until(lambda: runs[-1] == "monthly"))
            monthly_stop.set()                            # Dừng bằng stop_event như mã cũ
            self.assertFalse(monthly.is_alive())
        finally:
            engine.shutdown(wait=True, timeout=2.0)


if __name__ == "__main__":
    unittest.main()
