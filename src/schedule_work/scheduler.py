"""
Bộ lập lịch công việc tự động của ứng dụng (hằng ngày / hằng tuần / hằng tháng / theo chu kỳ).

Cách dùng nhanh
---------------
    from schedule_work.scheduler import JobScheduler

    scheduler = JobScheduler(state_path="scheduler_state.json")
    scheduler.start()

    # Hằng ngày lúc 07:30
    scheduler.add_daily_job(send_report, "07:30", job_id="report.daily")
    # Thứ 2 và thứ 5 hằng tuần lúc 08:00
    scheduler.add_weekly_job(sync_data, ["MON", "THU"], 8, 0, job_id="data.sync")
    # Ngày 31 hằng tháng lúc 17:00 (tháng thiếu ngày thì chạy vào ngày cuối tháng)
    scheduler.add_monthly_job(close_month, 31, 17, 0, job_id="month.close")
    # Mỗi 15 phút
    scheduler.add_interval_job(check_health, minutes=15, job_id="health.check")

    scheduler.shutdown()

Trong ứng dụng, dùng bộ lập lịch chung qua `app_context.scheduler` (xem core/context.py).

---------------------------------------------------------------------------------
- MỘT luồng duy nhất cho mọi công việc; luồng ngủ tới đúng thời điểm kế tiếp thay vì thức dậy mỗi giây.
- Công việc chạy trong luồng riêng: việc chạy lâu không làm trễ việc khác; việc lỗi được ghi log
  và lịch vẫn tiếp tục
- Chạy bù khi lỡ lịch: máy ngủ/ứng dụng đóng đúng giờ hẹn -> chạy một lần ngay khi có thể
  (có thể giới hạn bằng `misfire_grace_seconds` hoặc tắt bằng `catch_up=False`).
- Ghi nhớ lần chạy gần nhất xuống tệp nên việc chạy bù hoạt động cả sau khi mở lại ứng dụng.
- Tự thử lại khi lỗi (`max_retries`, `retry_delay_seconds`) - hữu ích khi mất mạng tạm thời.
- Không chạy chồng: một công việc chưa xong thì lượt kế tiếp bị bỏ qua (trừ khi `allow_overlap=True`).
- Lịch hằng tháng ngày 29/30/31 không còn bị bỏ qua ở tháng thiếu ngày.
- `run_on_ui=True`: hàm được chạy trên luồng giao diện (dùng khi cần cập nhật widget).
- Dừng an toàn: không còn nguy cơ treo giao diện vì `join()` vô hạn.

Lưu ý về luồng: mặc định hàm công việc chạy trong LUỒNG NỀN -> không được chạm vào widget Tk.
"""
from __future__ import annotations

import calendar
import json
import logging
import os
import random
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from datetime import time as dt_time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)

# Trễ trong khoảng này vẫn coi là chạy đúng giờ (không tính là lỡ lịch)
LATE_TOLERANCE = timedelta(seconds=90)

_WEEKDAY_NAMES = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
_WEEKDAY_LABELS = ("Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật")


def parse_clock(hour: Union[int, str], minute: Union[int, str, None] = None,
                second: Union[int, str] = 0) -> dt_time:
    """
    Chuẩn hóa thời điểm trong ngày. Chấp nhận:
        parse_clock(7, 30)   parse_clock("7", "5")   parse_clock("07:30")   parse_clock("07:30:15")
    """
    if minute is None and isinstance(hour, str) and ":" in hour:
        parts = hour.strip().split(":")
        if len(parts) not in (2, 3):
            raise ValueError(f"Thời gian không hợp lệ: {hour!r} (cần dạng HH:MM)")
        hour, minute = parts[0], parts[1]
        if len(parts) == 3:
            second = parts[2]
    try:
        hour_value = int(str(hour).strip())
        minute_value = int(str(0 if minute is None else minute).strip())
        second_value = int(str(second).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Thời gian không hợp lệ: giờ={hour!r}, phút={minute!r}") from exc
    if not (0 <= hour_value <= 23 and 0 <= minute_value <= 59 and 0 <= second_value <= 59):
        raise ValueError(f"Thời gian ngoài phạm vi: {hour_value}:{minute_value}:{second_value}")
    return dt_time(hour_value, minute_value, second_value)


# =============================================================================
# Trigger: quy tắc tính thời điểm chạy
# =============================================================================

class Trigger:
    """Quy tắc tính thời điểm chạy của một công việc."""

    def next_after(self, moment: datetime) -> Optional[datetime]:
        """Thời điểm chạy đầu tiên SAU `moment` (None nếu không còn lần nào)."""
        raise NotImplementedError

    def previous_at_or_before(self, moment: datetime) -> Optional[datetime]:
        """Thời điểm theo lịch gần nhất tại/trước `moment` (dùng để phát hiện lỡ lịch)."""
        return None

    def describe(self) -> str:
        """Mô tả ngắn gọn để ghi log/hiển thị."""
        return self.__class__.__name__

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}: {self.describe()}>"


class _CalendarTrigger(Trigger):
    """Trigger chạy vào một giờ cố định của những ngày thỏa điều kiện `_matches`."""

    _SCAN_DAYS = 366 * 5   # Đủ cho mọi quy tắc theo lịch (kể cả 29/02)

    def __init__(self, hour: Union[int, str], minute: Union[int, str, None] = None,
                 second: Union[int, str] = 0) -> None:
        self.at = parse_clock(hour, minute, second)

    def _matches(self, day: date) -> bool:
        raise NotImplementedError

    def next_after(self, moment: datetime) -> Optional[datetime]:
        day = moment.date()
        for _ in range(self._SCAN_DAYS):
            if self._matches(day):
                candidate = datetime.combine(day, self.at)
                if candidate > moment:
                    return candidate
            try:
                day += timedelta(days=1)
            except OverflowError:
                return None
        return None

    def previous_at_or_before(self, moment: datetime) -> Optional[datetime]:
        day = moment.date()
        for _ in range(self._SCAN_DAYS):
            if self._matches(day):
                candidate = datetime.combine(day, self.at)
                if candidate <= moment:
                    return candidate
            try:
                day -= timedelta(days=1)
            except OverflowError:
                return None
        return None


class DailyTrigger(_CalendarTrigger):
    """Hằng ngày vào một giờ cố định."""

    def _matches(self, day: date) -> bool:
        return True

    def describe(self) -> str:
        return f"hằng ngày lúc {self.at.strftime('%H:%M:%S')}"


class WeeklyTrigger(_CalendarTrigger):
    """
    Hằng tuần vào các thứ chỉ định.
    `weekdays`: số 0..6 (0 = Thứ 2 ... 6 = Chủ nhật, giống datetime.weekday())
    hoặc tên viết tắt "MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN".
    """

    def __init__(self, weekdays: Iterable[Union[int, str]], hour: Union[int, str],
                 minute: Union[int, str, None] = None, second: Union[int, str] = 0) -> None:
        super().__init__(hour, minute, second)
        if isinstance(weekdays, (int, str)):
            weekdays = [weekdays]
        normalized = set()
        for item in weekdays:
            if isinstance(item, str):
                key = item.strip().upper()[:3]
                if key not in _WEEKDAY_NAMES:
                    raise ValueError(f"Thứ không hợp lệ: {item!r}")
                normalized.add(_WEEKDAY_NAMES.index(key))
            elif isinstance(item, int) and not isinstance(item, bool) and 0 <= item <= 6:
                normalized.add(item)
            else:
                raise ValueError(f"Thứ không hợp lệ: {item!r} (cần 0..6 hoặc MON..SUN)")
        if not normalized:
            raise ValueError("Cần ít nhất một thứ trong tuần")
        self.weekdays = frozenset(normalized)

    def _matches(self, day: date) -> bool:
        return day.weekday() in self.weekdays

    def describe(self) -> str:
        days = ", ".join(_WEEKDAY_LABELS[index] for index in sorted(self.weekdays))
        return f"hằng tuần ({days}) lúc {self.at.strftime('%H:%M:%S')}"


class MonthlyTrigger(_CalendarTrigger):
    """
    Hằng tháng vào ngày `day` (1..31).
    `clamp=True` (mặc định): tháng không có ngày đó thì chạy vào NGÀY CUỐI THÁNG
    (ví dụ day=31 -> 30/04, 28 hoặc 29/02). `clamp=False`: bỏ qua tháng đó.
    """

    def __init__(self, day: Union[int, str], hour: Union[int, str],
                 minute: Union[int, str, None] = None, second: Union[int, str] = 0,
                 *, clamp: bool = True) -> None:
        super().__init__(hour, minute, second)
        try:
            self.day = int(str(day).strip())
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Ngày trong tháng không hợp lệ: {day!r}") from exc
        if not 1 <= self.day <= 31:
            raise ValueError(f"Ngày trong tháng phải từ 1 đến 31, nhận {self.day}")
        self.clamp = clamp

    def _matches(self, day: date) -> bool:
        if self.clamp:
            last_day = calendar.monthrange(day.year, day.month)[1]
            return day.day == min(self.day, last_day)
        return day.day == self.day

    def describe(self) -> str:
        return f"ngày {self.day} hằng tháng lúc {self.at.strftime('%H:%M:%S')}"


class IntervalTrigger(Trigger):
    """Lặp lại sau mỗi khoảng thời gian cố định, tính từ lần chạy trước."""

    def __init__(self, *, seconds: float = 0, minutes: float = 0, hours: float = 0,
                 days: float = 0) -> None:
        self.interval = timedelta(seconds=seconds, minutes=minutes, hours=hours, days=days)
        if self.interval.total_seconds() <= 0:
            raise ValueError("Chu kỳ lặp phải lớn hơn 0")

    def next_after(self, moment: datetime) -> Optional[datetime]:
        return moment + self.interval

    def describe(self) -> str:
        return f"mỗi {self.interval}"


# =============================================================================
# Job và sự kiện
# =============================================================================

@dataclass
class Job:
    """Một công việc đã đăng ký với bộ lập lịch. Các trường trạng thái chỉ nên ĐỌC."""

    id: str
    name: str
    func: Callable[..., Any] = field(repr=False)
    trigger: Trigger = field()
    args: Tuple[Any, ...] = ()
    kwargs: Dict[str, Any] = field(default_factory=dict)
    run_on_ui: bool = False
    catch_up: bool = True
    misfire_grace: Optional[timedelta] = None
    jitter_seconds: float = 0.0
    allow_overlap: bool = False
    max_retries: int = 0
    retry_delay_seconds: float = 300.0
    enabled: bool = True
    persist: bool = True

    # ---- trạng thái (do bộ lập lịch cập nhật) ----
    next_run: Optional[datetime] = None
    last_run: Optional[datetime] = None
    last_duration: Optional[float] = None
    last_status: str = "never"         # never | ok | error | missed | skipped
    last_error: Optional[str] = None
    run_count: int = 0
    error_count: int = 0
    consecutive_errors: int = 0

    _next_nominal: Optional[datetime] = field(default=None, repr=False)
    _retry_at: Optional[datetime] = field(default=None, repr=False)
    _retry_scheduled_for: Optional[datetime] = field(default=None, repr=False)
    _retries_used: int = field(default=0, repr=False)
    _running: int = field(default=0, repr=False)

    @property
    def is_running(self) -> bool:
        """Công việc có đang chạy hay không."""
        return self._running > 0


@dataclass(frozen=True)
class JobEvent:
    """Thông báo gửi tới các listener sau mỗi lần xử lý một công việc."""

    job_id: str
    name: str
    kind: str                           # executed | error | missed | skipped
    scheduled_for: Optional[datetime]
    started_at: Optional[datetime] = None
    duration: Optional[float] = None
    error: Optional[BaseException] = None


# =============================================================================
# Lưu trạng thái xuống tệp
# =============================================================================

def _parse_datetime(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    # Bộ lập lịch dùng giờ địa phương không kèm múi giờ
    return parsed.replace(tzinfo=None) if parsed.tzinfo is not None else parsed


def _format_datetime(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat(timespec="seconds") if value is not None else None


class _StateStore:
    """Ghi nhớ lần chạy gần nhất của từng công việc (JSON, ghi kiểu nguyên tử)."""

    def __init__(self, path: Optional[Union[str, os.PathLike]]) -> None:
        self._path = Path(path) if path else None
        self._lock = threading.Lock()
        self._jobs: Dict[str, Dict[str, Any]] = {}
        self._save_failed = False
        self._load()

    def _load(self) -> None:
        if self._path is None:
            return
        try:
            with open(self._path, "r", encoding="utf-8") as stream:
                data = json.load(stream)
            jobs = data.get("jobs") if isinstance(data, dict) else None
            if isinstance(jobs, dict):
                self._jobs = {str(key): value for key, value in jobs.items()
                              if isinstance(value, dict)}
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            logger.warning("Không đọc được trạng thái lập lịch %s: %s", self._path, exc)

    def get(self, job_id: str) -> Dict[str, Any]:
        """Trả về bản sao trạng thái đã lưu của công việc (rỗng nếu chưa có)."""
        with self._lock:
            return dict(self._jobs.get(job_id, {}))

    def update(self, job_id: str, **values: Any) -> None:
        """Cập nhật trạng thái của công việc rồi ghi xuống tệp."""
        with self._lock:
            self._jobs.setdefault(job_id, {}).update(values)
            self._save_locked()

    def _save_locked(self) -> None:
        if self._path is None:
            return
        temporary = None
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps({"version": 1, "jobs": self._jobs}, ensure_ascii=False, indent=2)
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self._path.parent,
                                             prefix=self._path.name + ".", suffix=".tmp",
                                             delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self._path)
            temporary = None
            self._save_failed = False
        except OSError as exc:
            if not self._save_failed:   # Chỉ cảnh báo một lần để không làm đầy log
                self._save_failed = True
                logger.warning("Không lưu được trạng thái lập lịch %s: %s", self._path, exc)
        finally:
            if temporary is not None:
                try:
                    temporary.unlink()
                except OSError:
                    pass


# =============================================================================
# Bộ lập lịch
# =============================================================================

class JobScheduler:
    """
    Bộ lập lịch dùng một luồng nền duy nhất. An toàn khi gọi từ nhiều luồng.

    - state_path : tệp JSON ghi nhớ lần chạy gần nhất (None = không ghi nhớ).
    - ui_post    : hàm đưa lời gọi về luồng giao diện, ví dụ `UiDispatcher.post`
                   (cần cho công việc có run_on_ui=True).
    - clock      : hàm trả về thời gian hiện tại (mặc định datetime.now) - dùng để kiểm thử.
    - max_wait_seconds: chu kỳ tối đa kiểm tra lại đồng hồ hệ thống. Nhờ đó công việc không bị trễ
                   khi máy vừa thức dậy sau chế độ ngủ hoặc khi người dùng chỉnh đồng hồ.
    - catch_up_delay_seconds: công việc chạy bù lúc khởi động sẽ chờ bấy nhiêu giây để không
                   tranh tài nguyên với việc mở ứng dụng.
    """

    def __init__(self, *, state_path: Optional[Union[str, os.PathLike]] = None,
                 ui_post: Optional[Callable[..., Any]] = None,
                 clock: Optional[Callable[[], datetime]] = None,
                 name: str = "JobScheduler", max_wait_seconds: float = 30.0,
                 catch_up_delay_seconds: float = 15.0) -> None:
        self._name = name
        self._ui_post = ui_post
        self._clock = clock or datetime.now
        self._max_wait = max(0.01, float(max_wait_seconds))
        self._catch_up_delay = timedelta(seconds=max(0.0, float(catch_up_delay_seconds)))
        self._store = _StateStore(state_path)
        self._jobs: Dict[str, Job] = {}
        self._cond = threading.Condition()
        self._thread: Optional[threading.Thread] = None
        self._stopping = False
        self._listeners: List[Callable[[JobEvent], None]] = []

    # ------------------------------------------------------------ vòng đời
    @property
    def running(self) -> bool:
        """Luồng lập lịch có đang hoạt động hay không."""
        thread = self._thread
        return thread is not None and thread.is_alive()

    def set_ui_post(self, ui_post: Optional[Callable[..., Any]]) -> None:
        """Gắn hàm đưa lời gọi về luồng giao diện (dùng cho run_on_ui=True)."""
        self._ui_post = ui_post

    def start(self) -> None:
        """Khởi động luồng lập lịch (gọi nhiều lần vẫn chỉ có một luồng)."""
        with self._cond:
            if self.running:
                return
            self._stopping = False
            self._thread = threading.Thread(target=self._run, name=self._name, daemon=True)
            self._thread.start()
        logger.debug("Bộ lập lịch '%s' đã khởi động", self._name)

    def shutdown(self, wait: bool = False, timeout: float = 5.0) -> None:
        """
        Dừng bộ lập lịch. Không nhận thêm lượt chạy mới.
        `wait=True`: chờ tối đa `timeout` giây cho các công việc đang chạy kết thúc.
        """
        deadline = time.monotonic() + max(0.0, timeout)
        with self._cond:
            self._stopping = True
            self._cond.notify_all()
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=max(0.1, deadline - time.monotonic()))
        if wait:
            with self._cond:
                # Không chờ công việc run_on_ui: chúng chỉ chạy được trên luồng giao diện, mà khi đóng
                # ứng dụng thì chính luồng giao diện đang đứng ở đây -> chờ chỉ làm việc thoát chậm
                # đúng bằng `timeout` rồi vẫn phải bỏ. Lời gọi đã xếp hàng sẽ bị hàng đợi giao diện hủy.
                def blocking_jobs() -> bool:
                    return any(job.is_running and not (job.run_on_ui and self._ui_post is not None)
                               for job in self._jobs.values())

                while blocking_jobs():
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        logger.warning("Còn công việc tự động chưa kết thúc khi dừng bộ lập lịch")
                        break
                    self._cond.wait(remaining)
        logger.debug("Bộ lập lịch '%s' đã dừng", self._name)

    # --------------------------------------------------------- đăng ký job
    def add_job(self, func: Callable[..., Any], trigger: Trigger, *,
                job_id: Optional[str] = None, name: Optional[str] = None,
                args: Iterable[Any] = (), kwargs: Optional[Dict[str, Any]] = None,
                run_on_ui: bool = False, catch_up: bool = True,
                misfire_grace_seconds: Optional[float] = None, jitter_seconds: float = 0.0,
                allow_overlap: bool = False, max_retries: int = 0,
                retry_delay_seconds: float = 300.0, enabled: bool = True,
                persist: bool = True, replace_existing: bool = True,
                skip_initial_catch_up: bool = False) -> Job:
        """
        Đăng ký một công việc.

        - job_id: định danh CỐ ĐỊNH giữa các lần mở ứng dụng (ví dụ "report.daily"). Cần có để
          ghi nhớ lần chạy gần nhất và chạy bù. Bỏ trống thì tự sinh và không ghi nhớ.
        - run_on_ui: chạy hàm trên luồng giao diện (hàm phải ngắn, được phép cập nhật widget).
        - catch_up: lỡ lịch (máy ngủ/ứng dụng đóng) thì chạy bù MỘT lần khi có thể.
        - misfire_grace_seconds: chỉ chạy bù nếu trễ không quá bấy nhiêu giây (None = không giới hạn).
        - jitter_seconds: cộng ngẫu nhiên 0..N giây vào giờ chạy (tránh nhiều máy cùng chạy một lúc).
        - allow_overlap: cho phép lượt mới chạy khi lượt trước chưa xong.
        - max_retries / retry_delay_seconds: số lần thử lại và khoảng chờ khi hàm ném ngoại lệ.
        - skip_initial_catch_up: True = tính lịch từ thời điểm đăng ký, KHÔNG chạy bù lượt đã lỡ
          trước đó (dùng khi người dùng vừa đổi giờ/bật lại công việc trên giao diện).
        """
        if not callable(func):
            raise TypeError("func phải là hàm gọi được")
        if not isinstance(trigger, Trigger):
            raise TypeError("trigger phải là một Trigger (DailyTrigger, WeeklyTrigger, ...)")
        if job_id is None:
            job_id = f"job-{uuid.uuid4().hex[:12]}"
            persist = False
        grace = None
        if misfire_grace_seconds is not None:
            grace = timedelta(seconds=max(0.0, float(misfire_grace_seconds)))

        job = Job(
            id=str(job_id),
            name=name or getattr(func, "__name__", str(job_id)),
            func=func, trigger=trigger, args=tuple(args), kwargs=dict(kwargs or {}),
            run_on_ui=run_on_ui, catch_up=catch_up, misfire_grace=grace,
            jitter_seconds=max(0.0, float(jitter_seconds)), allow_overlap=allow_overlap,
            max_retries=max(0, int(max_retries)),
            retry_delay_seconds=max(1.0, float(retry_delay_seconds)),
            enabled=enabled, persist=persist and self._store is not None,
        )
        with self._cond:
            if job.id in self._jobs and not replace_existing:
                raise ValueError(f"Công việc '{job.id}' đã tồn tại")
            self._plan_first_run(job, allow_catch_up=not skip_initial_catch_up)
            self._jobs[job.id] = job
            self._cond.notify_all()
        logger.info("Đã lên lịch công việc '%s' (%s): %s; lần chạy kế tiếp: %s",
                    job.name, job.id, trigger.describe(), _format_datetime(job.next_run))
        return job

    def add_daily_job(self, func: Callable[..., Any], hour: Union[int, str],
                      minute: Union[int, str, None] = None, second: Union[int, str] = 0,
                      **options: Any) -> Job:
        """Hằng ngày lúc `hour:minute`. Có thể viết add_daily_job(func, "07:30")."""
        return self.add_job(func, DailyTrigger(hour, minute, second), **options)

    def add_weekly_job(self, func: Callable[..., Any], weekdays: Iterable[Union[int, str]],
                       hour: Union[int, str], minute: Union[int, str, None] = None,
                       second: Union[int, str] = 0, **options: Any) -> Job:
        """Hằng tuần vào các thứ `weekdays` (0=Thứ 2..6=Chủ nhật hoặc "MON".."SUN")."""
        return self.add_job(func, WeeklyTrigger(weekdays, hour, minute, second), **options)

    def add_monthly_job(self, func: Callable[..., Any], day: Union[int, str],
                        hour: Union[int, str], minute: Union[int, str, None] = None,
                        second: Union[int, str] = 0, *, clamp: bool = True,
                        **options: Any) -> Job:
        """Hằng tháng vào ngày `day` lúc `hour:minute` (tháng thiếu ngày -> ngày cuối tháng)."""
        return self.add_job(func, MonthlyTrigger(day, hour, minute, second, clamp=clamp), **options)

    def add_interval_job(self, func: Callable[..., Any], *, seconds: float = 0,
                         minutes: float = 0, hours: float = 0, days: float = 0,
                         **options: Any) -> Job:
        """Lặp lại sau mỗi khoảng thời gian cố định."""
        trigger = IntervalTrigger(seconds=seconds, minutes=minutes, hours=hours, days=days)
        return self.add_job(func, trigger, **options)

    # ---------------------------------------------------------- quản lý job
    def remove_job(self, job_id: str) -> bool:
        """Gỡ công việc khỏi lịch. Lượt đang chạy (nếu có) vẫn chạy nốt."""
        with self._cond:
            job = self._jobs.pop(job_id, None)
            if job is not None:
                job.enabled = False
                self._cond.notify_all()
        if job is not None:
            logger.info("Đã gỡ công việc tự động '%s' (%s)", job.name, job.id)
        return job is not None

    def reschedule_job(self, job_id: str, trigger: Trigger) -> Job:
        """Đổi lịch chạy của công việc (tính lại từ thời điểm hiện tại, không chạy bù)."""
        if not isinstance(trigger, Trigger):
            raise TypeError("trigger phải là một Trigger")
        with self._cond:
            job = self._require(job_id)
            job.trigger = trigger
            job._retry_at = None  # pylint: disable=protected-access
            self._plan_from_now(job)
            self._cond.notify_all()
        logger.info("Đã đổi lịch công việc '%s': %s; lần chạy kế tiếp: %s",
                    job.name, trigger.describe(), _format_datetime(job.next_run))
        return job

    def pause_job(self, job_id: str) -> None:
        """Tạm dừng công việc (vẫn giữ trong danh sách)."""
        with self._cond:
            self._require(job_id).enabled = False
            self._cond.notify_all()

    def resume_job(self, job_id: str) -> None:
        """Chạy lại công việc đã tạm dừng; lịch được tính lại từ thời điểm hiện tại."""
        with self._cond:
            job = self._require(job_id)
            job.enabled = True
            self._plan_from_now(job)
            self._cond.notify_all()

    def run_job_now(self, job_id: str) -> bool:
        """Chạy công việc ngay lập tức, không ảnh hưởng lịch. Trả False nếu đang chạy dở."""
        with self._cond:
            job = self._require(job_id)
        return self._start(job, self._clock())

    def get_job(self, job_id: str) -> Optional[Job]:
        """Lấy công việc theo định danh (None nếu không có)."""
        with self._cond:
            return self._jobs.get(job_id)

    def get_jobs(self) -> List[Job]:
        """Danh sách công việc đang đăng ký."""
        with self._cond:
            return list(self._jobs.values())

    def describe_jobs(self) -> List[Dict[str, Any]]:
        """Thông tin tóm tắt của các công việc (để hiển thị lên giao diện)."""
        with self._cond:
            return [{
                "id": job.id,
                "name": job.name,
                "schedule": job.trigger.describe(),
                "enabled": job.enabled,
                "running": job.is_running,
                "next_run": job.next_run,
                "last_run": job.last_run,
                "last_status": job.last_status,
                "last_error": job.last_error,
                "last_duration": job.last_duration,
                "run_count": job.run_count,
                "error_count": job.error_count,
            } for job in self._jobs.values()]

    def add_listener(self, listener: Callable[[JobEvent], None]) -> None:
        """
        Đăng ký hàm nhận JobEvent sau mỗi lượt xử lý. Hàm được gọi từ LUỒNG NỀN:
        muốn cập nhật giao diện phải tự chuyển về luồng giao diện.
        """
        with self._cond:
            if listener not in self._listeners:
                self._listeners.append(listener)

    def remove_listener(self, listener: Callable[[JobEvent], None]) -> None:
        """Gỡ listener đã đăng ký."""
        with self._cond:
            if listener in self._listeners:
                self._listeners.remove(listener)

    # --------------------------------------------------------------- nội bộ
    def _require(self, job_id: str) -> Job:
        job = self._jobs.get(job_id)
        if job is None:
            raise KeyError(f"Không có công việc '{job_id}'")
        return job

    def _with_jitter(self, job: Job, moment: Optional[datetime]) -> Optional[datetime]:
        if moment is None or job.jitter_seconds <= 0:
            return moment
        return moment + timedelta(seconds=random.uniform(0.0, job.jitter_seconds))

    def _plan_from_now(self, job: Job) -> None:
        """Tính lần chạy kế tiếp kể từ bây giờ (không xét lỡ lịch)."""
        nominal = job.trigger.next_after(self._clock())
        job._next_nominal = nominal  # pylint: disable=protected-access
        job.next_run = self._with_jitter(job, nominal)

    def _plan_first_run(self, job: Job, allow_catch_up: bool = True) -> None:
        """Tính lần chạy đầu tiên khi đăng ký, có xét chạy bù dựa trên trạng thái đã lưu."""
        now = self._clock()
        state = self._store.get(job.id) if job.persist else {}
        last_run = _parse_datetime(state.get("last_run"))
        last_scheduled = _parse_datetime(state.get("last_scheduled"))
        registered_at = _parse_datetime(state.get("registered_at"))
        job.last_run = last_run
        if isinstance(state.get("last_status"), str):
            job.last_status = state["last_status"]
        if isinstance(state.get("last_error"), str):
            job.last_error = state["last_error"]

        known = [moment for moment in (last_run, last_scheduled, registered_at)
                 if moment is not None]
        baseline = max(known) if known else None
        if job.persist and baseline is None:
            # Lần đầu thấy công việc này: ghi mốc để những lần lỡ lịch SAU mốc mới được chạy bù
            self._store.update(job.id, registered_at=_format_datetime(now))

        if not allow_catch_up:
            # Lịch vừa được người dùng thiết lập lại: chỉ tính từ bây giờ trở đi
            nominal = job.trigger.next_after(now)
            job._next_nominal = nominal  # pylint: disable=protected-access
            job.next_run = self._with_jitter(job, nominal)
            return

        if isinstance(job.trigger, IntervalTrigger):
            if last_run is not None and last_run + job.trigger.interval <= now and job.catch_up:
                job._next_nominal = last_run + job.trigger.interval  # pylint: disable=protected-access
                job.next_run = now + self._catch_up_delay
                return
            if last_run is not None and last_run + job.trigger.interval > now:
                nominal = last_run + job.trigger.interval
            else:
                nominal = job.trigger.next_after(now)
            job._next_nominal = nominal  # pylint: disable=protected-access
            job.next_run = self._with_jitter(job, nominal)
            return

        if job.catch_up and baseline is not None:
            previous = job.trigger.previous_at_or_before(now)
            within_grace = (job.misfire_grace is None
                            or (previous is not None and now - previous <= job.misfire_grace))
            if previous is not None and previous > baseline and within_grace:
                logger.info("Công việc '%s' đã lỡ lịch %s khi ứng dụng không chạy -> sẽ chạy bù",
                            job.name, _format_datetime(previous))
                job._next_nominal = previous  # pylint: disable=protected-access
                job.next_run = now + self._catch_up_delay
                return

        nominal = job.trigger.next_after(now)
        job._next_nominal = nominal  # pylint: disable=protected-access
        job.next_run = self._with_jitter(job, nominal)

    def _run(self) -> None:
        """Vòng lặp của luồng lập lịch."""
        while True:
            due: List[Tuple[Job, datetime, timedelta, bool]] = []
            with self._cond:
                if self._stopping:
                    return
                now = self._clock()
                nearest: Optional[datetime] = None
                for job in self._jobs.values():
                    if not job.enabled:
                        continue
                    # pylint: disable=protected-access
                    if job.next_run is not None and job.next_run <= now:
                        scheduled_for = job._next_nominal or job.next_run
                        due.append((job, scheduled_for, now - job.next_run, False))
                        # Lượt chính tới hạn thì bỏ lượt thử lại còn treo của lượt trước
                        job._retry_at = None
                        job._retries_used = 0
                        nominal = job.trigger.next_after(now)
                        job._next_nominal = nominal
                        job.next_run = self._with_jitter(job, nominal)
                    elif job._retry_at is not None and job._retry_at <= now:
                        scheduled_for = job._retry_scheduled_for or job._retry_at
                        job._retry_at = None
                        due.append((job, scheduled_for, timedelta(0), True))
                    for candidate in (job.next_run, job._retry_at):
                        if candidate is not None and (nearest is None or candidate < nearest):
                            nearest = candidate
                if not due:
                    if nearest is None:
                        self._cond.wait()           # Không có việc: ngủ tới khi có thay đổi
                    else:
                        delay = (nearest - now).total_seconds()
                        self._cond.wait(min(self._max_wait, max(0.01, delay)))
                    continue

            for job, scheduled_for, lateness, is_retry in due:
                self._fire(job, scheduled_for, lateness, is_retry)

    def _fire(self, job: Job, scheduled_for: datetime, lateness: timedelta,
              is_retry: bool) -> None:
        """Quyết định chạy hay bỏ qua một lượt đã tới hạn."""
        if not is_retry and lateness > LATE_TOLERANCE:
            too_late = job.misfire_grace is not None and lateness > job.misfire_grace
            if not job.catch_up or too_late:
                logger.warning("Bỏ qua công việc '%s': lỡ lịch %s (trễ %s)",
                               job.name, _format_datetime(scheduled_for), lateness)
                with self._cond:
                    job.last_status = "missed"
                self._emit(JobEvent(job.id, job.name, "missed", scheduled_for))
                return
            logger.warning("Công việc '%s' trễ %s so với lịch %s -> chạy bù",
                           job.name, lateness, _format_datetime(scheduled_for))
        self._start(job, scheduled_for)

    def _start(self, job: Job, scheduled_for: datetime) -> bool:
        """Bắt đầu một lượt chạy trong luồng riêng (hoặc trên luồng giao diện)."""
        # pylint: disable=protected-access
        with self._cond:
            if self._stopping:
                return False
            if job._running > 0 and not job.allow_overlap:
                logger.warning("Bỏ qua lượt chạy của '%s': lượt trước chưa kết thúc", job.name)
                skipped = True
            else:
                job._running += 1
                skipped = False
        if skipped:
            self._emit(JobEvent(job.id, job.name, "skipped", scheduled_for))
            return False

        if job.run_on_ui and self._ui_post is not None:
            try:
                posted = self._ui_post(self._execute, job, scheduled_for)
            except Exception:  # pylint: disable=broad-except
                logger.exception("Không chuyển được công việc '%s' về luồng giao diện", job.name)
                posted = False
            if posted is False:
                with self._cond:
                    job._running -= 1
                    self._cond.notify_all()
                return False
            return True

        try:
            threading.Thread(target=self._execute, args=(job, scheduled_for),
                             name=f"job-{job.id}", daemon=True).start()
        except RuntimeError:
            logger.exception("Không tạo được luồng cho công việc '%s'", job.name)
            with self._cond:
                job._running -= 1
                self._cond.notify_all()
            return False
        return True

    def _execute(self, job: Job, scheduled_for: datetime) -> None:
        """Chạy hàm công việc, ghi nhận kết quả và lên lịch thử lại nếu cần."""
        # pylint: disable=protected-access
        started = self._clock()
        begin = time.perf_counter()
        error: Optional[BaseException] = None
        logger.info("Bắt đầu công việc tự động '%s' (lịch: %s)",
                    job.name, _format_datetime(scheduled_for))
        try:
            job.func(*job.args, **job.kwargs)
        except Exception as exc:  # pylint: disable=broad-except
            error = exc
            logger.exception("Công việc tự động '%s' gặp lỗi", job.name)
        duration = time.perf_counter() - begin

        with self._cond:
            job.run_count += 1
            job.last_run = started
            job.last_duration = duration
            if error is None:
                job.last_status = "ok"
                job.last_error = None
                job.consecutive_errors = 0
                job._retries_used = 0
            else:
                job.last_status = "error"
                job.last_error = f"{type(error).__name__}: {error}"[:500]
                job.error_count += 1
                job.consecutive_errors += 1
                still_registered = self._jobs.get(job.id) is job
                if (still_registered and job.enabled and not self._stopping
                        and job._retries_used < job.max_retries):
                    job._retries_used += 1
                    job._retry_scheduled_for = scheduled_for
                    job._retry_at = self._clock() + timedelta(seconds=job.retry_delay_seconds)
                    logger.info("Sẽ thử lại công việc '%s' lần %d/%d lúc %s", job.name,
                                job._retries_used, job.max_retries,
                                _format_datetime(job._retry_at))

        if error is None:
            logger.info("Hoàn tất công việc tự động '%s' sau %.2f giây", job.name, duration)
        try:
            if job.persist:
                self._store.update(
                    job.id,
                    last_run=_format_datetime(started),
                    last_scheduled=_format_datetime(scheduled_for),
                    last_status=job.last_status,
                    last_error=job.last_error,
                )
            self._emit(JobEvent(job.id, job.name, "executed" if error is None else "error",
                                scheduled_for, started, duration, error))
        finally:
            # Chỉ coi là "xong" sau khi đã ghi trạng thái: shutdown(wait=True) chờ tới đúng điểm này
            with self._cond:
                job._running -= 1
                self._cond.notify_all()

    def _emit(self, event: JobEvent) -> None:
        with self._cond:
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(event)
            except Exception:  # pylint: disable=broad-except
                logger.exception("Listener của bộ lập lịch gặp lỗi")
