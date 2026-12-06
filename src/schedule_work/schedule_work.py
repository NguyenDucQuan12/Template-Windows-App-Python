"""
Lập lịch tự động thực hiện công việc theo thời gian cho trước.

Tệp này giữ lại lớp `Schedule_Auto` với đúng cách gọi cũ để mã đã viết không phải sửa,
nhưng bên trong đã chuyển sang bộ lập lịch mới `schedule_work.scheduler.JobScheduler`
(một luồng duy nhất, không chết luồng khi công việc lỗi, có chạy bù khi máy ngủ...).

Mã mới nên dùng trực tiếp JobScheduler:

    from schedule_work.schedule_work import get_default_scheduler

    scheduler = get_default_scheduler()          # Trong ứng dụng: app_context.scheduler
    scheduler.add_daily_job(send_mail, "07:30", job_id="mail.daily")
    scheduler.add_monthly_job(send_report, 31, 17, 0, job_id="report.monthly")
"""
import calendar
import logging
import threading
import time
import uuid
from typing import Callable, Optional

from schedule_work.scheduler import (  # noqa: F401  (xuất lại để nơi khác import cho tiện)
    DailyTrigger,
    IntervalTrigger,
    Job,
    JobEvent,
    JobScheduler,
    MonthlyTrigger,
    Trigger,
    WeeklyTrigger,
    parse_clock,
)

logger = logging.getLogger(__name__)

# Các tên được xuất ra từ mô-đun này (gồm cả những lớp xuất lại từ scheduler.py cho tiện import)
__all__ = [
    "DailyTrigger", "IntervalTrigger", "Job", "JobEvent", "JobScheduler", "MonthlyTrigger",
    "Trigger", "WeeklyTrigger", "parse_clock",
    "get_default_scheduler", "set_default_scheduler",
    "ScheduledTask", "Schedule_Auto", "ScheduleAuto",
]

_default_lock = threading.Lock()
_default_scheduler: Optional[JobScheduler] = None


def get_default_scheduler() -> JobScheduler:
    """
    Bộ lập lịch dùng chung của tiến trình (tạo ở lần gọi đầu tiên).
    Ứng dụng chính gắn bộ lập lịch của mình vào đây bằng set_default_scheduler().
    """
    global _default_scheduler  # pylint: disable=global-statement
    with _default_lock:
        if _default_scheduler is None:
            _default_scheduler = JobScheduler(name="DefaultScheduler")
        return _default_scheduler


def set_default_scheduler(scheduler: Optional[JobScheduler]) -> None:
    """Chỉ định bộ lập lịch dùng chung (để mọi nơi cùng dùng MỘT luồng lập lịch)."""
    global _default_scheduler  # pylint: disable=global-statement
    with _default_lock:
        _default_scheduler = scheduler


class ScheduledTask:
    """
    Một lịch đã khai báo bằng Schedule_Auto.schedule_daily().
    Đóng cả hai vai trò "schedule_job" và "luồng kiểm tra lịch" của cách gọi cũ
    (có is_alive() và join() như threading.Thread).
    """

    def __init__(self, scheduler: JobScheduler, task: Callable[[], None], trigger: Trigger) -> None:
        self.scheduler = scheduler
        self.task = task
        self.trigger = trigger
        self.job_id = f"legacy-{uuid.uuid4().hex[:10]}"
        self.stop_event: Optional[threading.Event] = None
        self._active = False

    def activate(self, stop_event: Optional[threading.Event] = None) -> None:
        """Đưa lịch vào hoạt động."""
        self.stop_event = stop_event
        self.scheduler.add_job(
            self._run, self.trigger, job_id=self.job_id,
            name=getattr(self.task, "__name__", "task"),
            persist=False,      # Giống bản cũ: không ghi nhớ giữa các lần mở ứng dụng
            catch_up=True,      # Giống bản cũ: máy ngủ qua giờ hẹn thì chạy ngay khi thức dậy
        )
        self.scheduler.start()
        self._active = True

    def _run(self) -> None:
        # Cách gọi cũ cho phép dừng bằng stop_event.set() mà không gọi stop_schedule()
        if self.stop_event is not None and self.stop_event.is_set():
            self.cancel()
            return
        self.task()

    def cancel(self) -> None:
        """Gỡ lịch. Lượt đang chạy (nếu có) vẫn chạy nốt."""
        self._active = False
        self.scheduler.remove_job(self.job_id)

    def is_alive(self) -> bool:
        """Lịch còn hoạt động hay không (tương thích threading.Thread.is_alive)."""
        if self.stop_event is not None and self.stop_event.is_set():
            return False
        return self._active

    def join(self, timeout: Optional[float] = None) -> None:
        """Chờ lượt đang chạy (nếu có) kết thúc; không bao giờ treo vô hạn như bản cũ."""
        deadline = time.monotonic() + (5.0 if timeout is None else max(0.0, timeout))
        job = self.scheduler.get_job(self.job_id)
        while job is not None and job.is_running and time.monotonic() < deadline:
            time.sleep(0.05)

    def __repr__(self) -> str:
        return f"<ScheduledTask {self.job_id}: {self.trigger.describe()}>"


class Schedule_Auto:  # pylint: disable=invalid-name
    """
    Tự động thực hiện một công việc được lập lịch theo thời gian cho trước
    """

    def __init__(self, scheduler: Optional[JobScheduler] = None):
        self._scheduler = scheduler

    @property
    def scheduler(self) -> JobScheduler:
        """Bộ lập lịch đang dùng (mặc định là bộ dùng chung của ứng dụng)."""
        return self._scheduler or get_default_scheduler()

    def schedule_daily(self, task, day=None, hour=None, minute=None):
        """
        Lên lịch làm 1 nhiệm vụ vào 1 thời điểm trong ngày, hoặc 1 thời điểm trong tháng.
        - Không truyền `day`: chạy hằng ngày lúc hour:minute.
        - Có `day`: chạy vào ngày đó hằng tháng (tháng thiếu ngày -> ngày cuối tháng).
        Trả về (schedule_job, stop_event) như bản cũ; lịch chỉ hoạt động sau start_schedule().
        """
        if day is not None:
            trigger = MonthlyTrigger(day, 0 if hour is None else hour, 0 if minute is None else minute)
            logger.info("Đã lên lịch 1 nhiệm vụ hằng tháng vào %s ngày %s mỗi tháng",
                        trigger.at.strftime("%H:%M"), day)
        else:
            trigger = DailyTrigger(0 if hour is None else hour, 0 if minute is None else minute)
            logger.info("Đã lên lịch 1 nhiệm vụ hằng ngày vào thời gian: %s",
                        trigger.at.strftime("%H:%M"))

        schedule_job = ScheduledTask(self.scheduler, task, trigger)
        # Tạo biến để lưu giá trị dừng lịch trình
        stop_event = threading.Event()
        return schedule_job, stop_event

    def check_monthly_task(self, day, task):
        """
        Kiểm tra xem hôm nay có phải là ngày đã lên lịch không, nếu có thì thực thi tác vụ
        """
        today = time.localtime()
        last_day = calendar.monthrange(today.tm_year, today.tm_mon)[1]
        if today.tm_mday == min(int(day), last_day):
            logger.info("Đã đến thời gian được lập lịch ngày %s hàng tháng.", day)
            task()  # Thực thi tác vụ

    def check_schedule(self, stop_event: threading.Event, schedule_job: ScheduledTask):
        """
        Giữ cho lịch hoạt động cho tới khi stop_event được set (hàm CHẶN luồng gọi, như bản cũ).
        """
        if not schedule_job.is_alive():
            schedule_job.activate(stop_event)
        while not stop_event.wait(1.0):
            pass
        schedule_job.cancel()

    def start_schedule(self, stop_event: threading.Event, schedule_job: ScheduledTask):
        """
        Đưa lịch vào hoạt động. Không tạo thêm luồng: mọi lịch dùng chung một luồng lập lịch.
        Trả về đối tượng có is_alive()/join() để tương thích với mã cũ.
        """
        stop_event.clear()  # Đảm bảo sự kiện dừng không được set
        schedule_job.activate(stop_event)
        logger.debug("Lịch trình đã được khởi động: %s", schedule_job)
        return schedule_job

    def stop_schedule(self, stop_event: threading.Event, schedule_job: ScheduledTask,
                      start_schedule_in_thread=None):
        """
        Dừng lịch trình một cách an toàn (không còn chặn vô hạn luồng gọi)
        """
        if stop_event is not None:
            stop_event.set()  # Gửi tín hiệu dừng
        if schedule_job is not None:
            schedule_job.cancel()
        logger.info("Đã kết thúc lịch trình: %s", schedule_job)

    def restart_schedule(self, task, day=None, hour=None, minute=None, stop_event=None,
                         schedule_job=None, start_schedule_in_thread=None):
        """
        Khởi động lại một quá trình lập lịch với thời gian mới.
        """
        # Dừng lịch hiện tại (nếu có)
        if schedule_job:
            self.stop_schedule(stop_event, schedule_job, start_schedule_in_thread)

        # Lên lịch lại tác vụ với thời gian mới
        new_schedule_job, new_stop_event = self.schedule_daily(task, day, hour, minute)

        # Khởi động lại lịch trình với thời gian mới
        new_thread = self.start_schedule(new_stop_event, new_schedule_job)

        logger.info("Quá trình lập lịch đã được khởi động lại với thời gian mới: %s:%s, %s",
                    hour, minute, f"ngày {day} mỗi tháng" if day else "hằng ngày")

        return new_schedule_job, new_stop_event, new_thread


# Tên theo chuẩn PEP 8 cho mã mới
ScheduleAuto = Schedule_Auto


if __name__ == "__main__":
    # Chạy thử: python src/schedule_work/schedule_work.py
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    def send_daily_emails():
        """Ví dụ một công việc."""
        logger.info("Gửi email (ví dụ) - số luồng đang chạy: %s", threading.active_count())

    demo = get_default_scheduler()
    demo.start()
    # Lịch mẫu chạy mỗi 3 giây để thấy kết quả ngay
    demo.add_interval_job(send_daily_emails, seconds=3, job_id="demo.interval")
    # Lịch hằng ngày theo cách gọi cũ
    legacy = Schedule_Auto()
    daily_job, daily_stop = legacy.schedule_daily(send_daily_emails, hour="11", minute="00")
    legacy.start_schedule(stop_event=daily_stop, schedule_job=daily_job)

    time.sleep(10)
    for info in demo.describe_jobs():
        logger.info("%s", info)
    legacy.stop_schedule(daily_stop, daily_job)
    demo.shutdown(wait=True)
