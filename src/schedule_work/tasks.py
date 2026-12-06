"""
Tác vụ tự động có thể lập lịch từ giao diện (trang "Lập lịch").

Ba khái niệm:
- TaskDefinition : MÔ TẢ một tác vụ (tên, hàm thực hiện, lịch mặc định, các tham số người dùng nhập).
                   Do lập trình viên khai báo trong mã nguồn - xem schedule_work/builtin_tasks.py.
- ScheduleSpec   : LỊCH chạy do người dùng chọn trên giao diện (hằng ngày/tuần/tháng/chu kỳ).
- ScheduledTaskManager: ghép hai thứ trên với bộ lập lịch JobScheduler, lưu thiết lập của người dùng
                   xuống data/scheduled_tasks.json và nạp lại ở lần mở ứng dụng sau.

Thêm một tác vụ mới (ở bất kỳ đâu có app_context, ví dụ trong __init__ của một trang):

    from schedule_work.tasks import ScheduleSpec, TaskDefinition, TaskParameter

    def export_report(ctx):                       # chạy trong LUỒNG NỀN
        folder = ctx.param("folder")
        ...
        return "Đã xuất 3 tệp"                    # (tùy chọn) dòng kết quả hiện trên giao diện

    app_context.task_manager.register(TaskDefinition(
        key="report.export_daily",                # định danh cố định, không đổi giữa các phiên bản
        title="Xuất báo cáo hằng ngày",
        description="Xuất báo cáo sản lượng ra thư mục chỉ định.",
        handler=export_report,
        default_schedule=ScheduleSpec(kind="daily", time="07:30"),
        parameters=(TaskParameter("folder", "Thư mục lưu", required=True),),
    ))

Tác vụ lập tức xuất hiện ở trang "Lập lịch" để Admin bật/tắt, đổi giờ, nhập tham số, chạy thử.
"""
from __future__ import annotations

import json
import logging
import os
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from schedule_work.scheduler import (
    DailyTrigger,
    IntervalTrigger,
    JobEvent,
    JobScheduler,
    MonthlyTrigger,
    Trigger,
    WeeklyTrigger,
    parse_clock,
)
from utils.secure_session_store import atomic_write

logger = logging.getLogger(__name__)

SCHEDULE_KINDS = ("daily", "weekly", "monthly", "interval")
KIND_LABELS = {
    "daily": "Hằng ngày",
    "weekly": "Hằng tuần",
    "monthly": "Hằng tháng",
    "interval": "Lặp theo chu kỳ",
}
WEEKDAY_LABELS = ("Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật")
MAX_INTERVAL_MINUTES = 30 * 24 * 60


class ScheduleError(ValueError):
    """Lịch hoặc tham số tác vụ không hợp lệ (thông báo hiển thị được cho người dùng)."""


@dataclass(frozen=True)
class ScheduleSpec:
    """Lịch chạy của một tác vụ, đúng với những gì người dùng chọn trên giao diện."""

    kind: str = "daily"                 # daily | weekly | monthly | interval
    time: str = "07:00"                 # HH:MM - dùng cho daily / weekly / monthly
    weekdays: Tuple[int, ...] = (0,)    # 0 = Thứ 2 ... 6 = Chủ nhật - dùng cho weekly
    day: int = 1                        # ngày trong tháng (1..31) - dùng cho monthly
    interval_minutes: int = 60          # dùng cho interval

    def normalized(self) -> "ScheduleSpec":
        """Kiểm tra và chuẩn hóa (giờ về dạng HH:MM, thứ sắp xếp tăng dần). Ném ScheduleError nếu sai."""
        if self.kind not in SCHEDULE_KINDS:
            raise ScheduleError("Kiểu lịch không hợp lệ")
        try:
            clock = parse_clock(str(self.time))
        except ValueError as exc:
            raise ScheduleError("Giờ chạy phải có dạng HH:MM (ví dụ 07:30)") from exc

        weekdays: Tuple[int, ...] = ()
        try:
            weekdays = tuple(sorted({int(item) for item in self.weekdays}))
        except (TypeError, ValueError) as exc:
            raise ScheduleError("Danh sách thứ trong tuần không hợp lệ") from exc
        if any(item < 0 or item > 6 for item in weekdays):
            raise ScheduleError("Thứ trong tuần phải từ Thứ 2 đến Chủ nhật")
        if self.kind == "weekly" and not weekdays:
            raise ScheduleError("Hãy chọn ít nhất một thứ trong tuần")

        try:
            day = int(self.day)
            interval = int(self.interval_minutes)
        except (TypeError, ValueError) as exc:
            raise ScheduleError("Ngày trong tháng và chu kỳ phải là số nguyên") from exc
        if self.kind == "monthly" and not 1 <= day <= 31:
            raise ScheduleError("Ngày trong tháng phải từ 1 đến 31")
        if self.kind == "interval" and not 1 <= interval <= MAX_INTERVAL_MINUTES:
            raise ScheduleError(f"Chu kỳ phải từ 1 đến {MAX_INTERVAL_MINUTES} phút")

        return ScheduleSpec(
            kind=self.kind,
            time=clock.strftime("%H:%M"),
            weekdays=weekdays or (0,),
            day=min(max(day, 1), 31),
            interval_minutes=min(max(interval, 1), MAX_INTERVAL_MINUTES),
        )

    def to_trigger(self) -> Trigger:
        """Đổi sang Trigger của bộ lập lịch."""
        spec = self.normalized()
        if spec.kind == "weekly":
            return WeeklyTrigger(spec.weekdays, spec.time)
        if spec.kind == "monthly":
            return MonthlyTrigger(spec.day, spec.time)
        if spec.kind == "interval":
            return IntervalTrigger(minutes=spec.interval_minutes)
        return DailyTrigger(spec.time)

    def describe(self) -> str:
        """Mô tả ngắn gọn bằng tiếng Việt để hiển thị trong bảng."""
        try:
            spec = self.normalized()
        except ScheduleError:
            return "Lịch không hợp lệ"
        if spec.kind == "weekly":
            days = ", ".join(WEEKDAY_LABELS[index] for index in spec.weekdays)
            return f"{days} lúc {spec.time}"
        if spec.kind == "monthly":
            return f"Ngày {spec.day} hằng tháng lúc {spec.time}"
        if spec.kind == "interval":
            minutes = spec.interval_minutes
            if minutes % 1440 == 0:
                return f"Mỗi {minutes // 1440} ngày"
            if minutes % 60 == 0:
                return f"Mỗi {minutes // 60} giờ"
            return f"Mỗi {minutes} phút"
        return f"Hằng ngày lúc {spec.time}"

    def to_dict(self) -> Dict[str, Any]:
        """Dạng lưu xuống tệp JSON."""
        return {"kind": self.kind, "time": self.time, "weekdays": list(self.weekdays),
                "day": self.day, "interval_minutes": self.interval_minutes}

    @classmethod
    def from_dict(cls, data: Any) -> "ScheduleSpec":
        """Đọc từ JSON; dữ liệu sai sẽ ném ScheduleError."""
        if not isinstance(data, dict):
            raise ScheduleError("Dữ liệu lịch không hợp lệ")
        default = cls()
        weekdays = data.get("weekdays", default.weekdays)
        if not isinstance(weekdays, (list, tuple)):
            raise ScheduleError("Danh sách thứ trong tuần không hợp lệ")
        return cls(
            kind=str(data.get("kind", default.kind)),
            time=str(data.get("time", default.time)),
            weekdays=tuple(weekdays),
            day=data.get("day", default.day),
            interval_minutes=data.get("interval_minutes", default.interval_minutes),
        ).normalized()


@dataclass(frozen=True)
class TaskParameter:
    """Một tham số của tác vụ do người dùng nhập trên giao diện (luôn là chuỗi)."""

    key: str
    label: str
    default: str = ""
    placeholder: str = ""
    required: bool = False
    # Hàm kiểm tra giá trị: trả về thông báo lỗi (str) hoặc None nếu hợp lệ
    validator: Optional[Callable[[str], Optional[str]]] = None


@dataclass
class TaskRunContext:
    """Thông tin truyền cho hàm thực hiện tác vụ."""

    definition: "TaskDefinition"
    params: Dict[str, str]
    app_context: Any = None             # core.context.AppContext (None khi chạy thử riêng)

    def param(self, key: str, default: str = "") -> str:
        """Giá trị tham số `key` do người dùng nhập (đã bỏ khoảng trắng hai đầu)."""
        value = self.params.get(key, default)
        return str(value).strip() if value is not None else default

    @property
    def database(self) -> Any:
        """Dịch vụ cơ sở dữ liệu dùng chung (MyDatabase) hoặc None."""
        return getattr(self.app_context, "database", None)

    @property
    def app(self) -> Any:
        """Cửa sổ chính của ứng dụng (main.App) hoặc None."""
        return getattr(self.app_context, "app", None)


@dataclass(frozen=True)
class TaskDefinition:
    """
    Mô tả một tác vụ có thể lập lịch.

    - key: định danh CỐ ĐỊNH (dùng làm khóa lưu thiết lập và trạng thái) - đừng đổi sau khi phát hành.
    - handler(ctx): hàm thực hiện; ném ngoại lệ = thất bại; trả về chuỗi = dòng kết quả hiển thị.
      Mặc định chạy trong LUỒNG NỀN (không được chạm vào widget). Đặt run_on_ui=True nếu hàm
      ngắn và cần thao tác giao diện.
    - default_schedule / default_enabled: giá trị ban đầu trước khi người dùng thay đổi.
    - parameters: các ô nhập hiện ra ở trang "Lập lịch".
    - catch_up: lỡ lịch do ứng dụng đóng/máy ngủ thì chạy bù một lần khi có thể.
    - max_retries / retry_delay_seconds: tự thử lại khi thất bại (ví dụ mất mạng tạm thời).
    """

    key: str
    title: str
    description: str
    handler: Callable[[TaskRunContext], Optional[str]] = field(repr=False)
    default_schedule: ScheduleSpec = ScheduleSpec()
    default_enabled: bool = False
    parameters: Tuple[TaskParameter, ...] = ()
    run_on_ui: bool = False
    catch_up: bool = True
    max_retries: int = 0
    retry_delay_seconds: float = 300.0
    jitter_seconds: float = 0.0


@dataclass(frozen=True)
class TaskStatus:
    """Ảnh chụp trạng thái một tác vụ để hiển thị lên giao diện."""

    key: str
    title: str
    description: str
    enabled: bool
    schedule: ScheduleSpec
    schedule_text: str
    params: Dict[str, str]
    parameters: Tuple[TaskParameter, ...]
    running: bool
    next_run: Optional[datetime]
    last_run: Optional[datetime]
    last_status: str                    # never | ok | error | missed | skipped
    last_message: Optional[str]
    last_duration: Optional[float]


class ScheduledTaskManager:
    """Quản lý các tác vụ tự động: đăng ký, áp lịch vào JobScheduler, lưu thiết lập người dùng."""

    JOB_PREFIX = "task."

    def __init__(self, scheduler: JobScheduler,
                 config_path: Union[str, os.PathLike, None] = None,
                 app_context: Any = None) -> None:
        self._scheduler = scheduler
        self._path = Path(config_path) if config_path else None
        self._app_context = app_context
        self._lock = threading.RLock()
        self._definitions: Dict[str, TaskDefinition] = {}
        self._messages: Dict[str, str] = {}
        self._listeners: List[Callable[[str], None]] = []
        self._saved: Dict[str, Dict[str, Any]] = self._load()
        scheduler.add_listener(self._on_job_event)

    # ------------------------------------------------------------------ cấu hình
    def set_app_context(self, app_context: Any) -> None:
        """Gắn AppContext để hàm tác vụ truy cập được cơ sở dữ liệu, cửa sổ chính..."""
        self._app_context = app_context

    def _load(self) -> Dict[str, Dict[str, Any]]:
        if self._path is None:
            return {}
        try:
            with open(self._path, "r", encoding="utf-8") as stream:
                data = json.load(stream)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            logger.error("Không đọc được thiết lập tác vụ tự động %s: %s", self._path, exc)
            return {}
        tasks = data.get("tasks") if isinstance(data, dict) else None
        if not isinstance(tasks, dict):
            return {}
        return {str(key): value for key, value in tasks.items() if isinstance(value, dict)}

    def _save(self) -> None:
        if self._path is None:
            return
        payload = json.dumps({"version": 1, "tasks": self._saved}, ensure_ascii=False, indent=2)
        atomic_write(self._path, payload.encode("utf-8"))

    # ------------------------------------------------------------------ đăng ký
    def register(self, definition: TaskDefinition) -> None:
        """
        Đăng ký (hoặc thay thế) một tác vụ rồi áp lịch đã lưu/mặc định của nó.
        Gọi được bất cứ lúc nào, kể cả sau khi bộ lập lịch đã chạy.
        """
        if not definition.key or not callable(definition.handler):
            raise ValueError("TaskDefinition cần có key và handler gọi được")
        definition.default_schedule.normalized()    # Lịch mặc định sai là lỗi lập trình: báo ngay
        with self._lock:
            self._definitions[definition.key] = definition
            self._apply(definition.key, user_change=False)
        self._notify(definition.key)

    def unregister(self, key: str) -> None:
        """Gỡ tác vụ khỏi danh sách (thiết lập đã lưu được giữ lại)."""
        with self._lock:
            removed = self._definitions.pop(key, None)
            if removed is not None:
                self._scheduler.remove_job(self.JOB_PREFIX + key)
        if removed is not None:
            self._notify(key)

    def keys(self) -> List[str]:
        """Danh sách định danh tác vụ theo thứ tự đăng ký."""
        with self._lock:
            return list(self._definitions)

    def _require(self, key: str) -> TaskDefinition:
        definition = self._definitions.get(key)
        if definition is None:
            raise KeyError(f"Không có tác vụ '{key}'")
        return definition

    # ------------------------------------------------------------------ thiết lập
    def _settings(self, key: str) -> Tuple[bool, ScheduleSpec, Dict[str, str]]:
        """(bật/tắt, lịch, tham số) hiện hành: lấy thiết lập đã lưu, thiếu thì dùng mặc định."""
        definition = self._require(key)
        saved = self._saved.get(key, {})

        enabled = saved.get("enabled")
        if not isinstance(enabled, bool):
            enabled = definition.default_enabled

        schedule = definition.default_schedule
        if "schedule" in saved:
            try:
                schedule = ScheduleSpec.from_dict(saved["schedule"])
            except ScheduleError as exc:
                logger.warning("Lịch đã lưu của tác vụ '%s' không hợp lệ (%s); dùng lịch mặc định",
                               key, exc)

        params = {parameter.key: parameter.default for parameter in definition.parameters}
        saved_params = saved.get("params")
        if isinstance(saved_params, dict):
            for parameter in definition.parameters:
                value = saved_params.get(parameter.key)
                if isinstance(value, str):
                    params[parameter.key] = value
        return enabled, schedule.normalized(), params

    def _apply(self, key: str, *, user_change: bool) -> None:
        """Đưa tác vụ vào bộ lập lịch theo thiết lập hiện hành. Phải giữ self._lock khi gọi."""
        definition = self._require(key)
        enabled, schedule, _params = self._settings(key)
        self._scheduler.add_job(
            self._make_runner(key),
            schedule.to_trigger(),
            job_id=self.JOB_PREFIX + key,
            name=definition.title,
            run_on_ui=definition.run_on_ui,
            catch_up=definition.catch_up,
            max_retries=definition.max_retries,
            retry_delay_seconds=definition.retry_delay_seconds,
            jitter_seconds=definition.jitter_seconds,
            enabled=enabled,
            replace_existing=True,
            # Người dùng vừa đổi lịch/bật lại: không chạy bù lượt "đã lỡ" theo lịch mới
            skip_initial_catch_up=user_change,
        )

    def update(self, key: str, *, enabled: Optional[bool] = None,
               schedule: Optional[ScheduleSpec] = None,
               params: Optional[Dict[str, str]] = None) -> None:
        """
        Thay đổi thiết lập của tác vụ (chỉ truyền phần cần đổi), lưu xuống tệp và áp dụng ngay.
        Ném ScheduleError nếu lịch/tham số không hợp lệ; OSError nếu không ghi được tệp.
        """
        with self._lock:
            definition = self._require(key)
            current_enabled, current_schedule, current_params = self._settings(key)
            new_enabled = current_enabled if enabled is None else bool(enabled)
            new_schedule = current_schedule if schedule is None else schedule.normalized()
            new_params = dict(current_params)
            if params is not None:
                for parameter in definition.parameters:
                    if parameter.key in params:
                        new_params[parameter.key] = str(params[parameter.key] or "").strip()
            self._validate_params(definition, new_params, must_be_complete=new_enabled)

            previous = self._saved.get(key)
            self._saved[key] = {
                "enabled": new_enabled,
                "schedule": new_schedule.to_dict(),
                "params": new_params,
            }
            try:
                self._save()
            except OSError:
                # Không lưu được thì giữ nguyên thiết lập cũ để giao diện và tệp không lệch nhau
                if previous is None:
                    self._saved.pop(key, None)
                else:
                    self._saved[key] = previous
                raise
            self._apply(key, user_change=True)
        logger.info("Đã cập nhật tác vụ tự động '%s': %s, %s", key,
                    "bật" if new_enabled else "tắt", new_schedule.describe())
        self._notify(key)

    @staticmethod
    def _validate_params(definition: TaskDefinition, params: Dict[str, str],
                         *, must_be_complete: bool) -> None:
        for parameter in definition.parameters:
            value = params.get(parameter.key, "")
            if not value:
                if parameter.required and must_be_complete:
                    raise ScheduleError(f"Cần nhập \"{parameter.label}\" trước khi bật tác vụ")
                continue
            if parameter.validator is not None:
                problem = parameter.validator(value)
                if problem:
                    raise ScheduleError(f"{parameter.label}: {problem}")

    # ------------------------------------------------------------------ chạy
    def _make_runner(self, key: str) -> Callable[[], None]:
        """Tạo hàm mà bộ lập lịch sẽ gọi khi tới giờ."""
        def run() -> None:
            with self._lock:
                definition = self._definitions.get(key)
                if definition is None:
                    return
                _enabled, _schedule, params = self._settings(key)
            context = TaskRunContext(definition=definition, params=dict(params),
                                     app_context=self._app_context)
            self._notify(key)       # Báo cho giao diện biết tác vụ vừa bắt đầu chạy
            try:
                message = definition.handler(context)
            except Exception as exc:
                with self._lock:
                    self._messages[key] = f"Lỗi: {exc}"
                raise
            with self._lock:
                self._messages[key] = str(message) if message else "Hoàn tất"

        run.__name__ = f"task_{key}"
        return run

    def run_now(self, key: str) -> bool:
        """Chạy tác vụ ngay (kể cả khi đang tắt). Trả False nếu tác vụ đang chạy dở."""
        with self._lock:
            self._require(key)
        return self._scheduler.run_job_now(self.JOB_PREFIX + key)

    # ------------------------------------------------------------------ trạng thái
    def status(self, key: str) -> TaskStatus:
        """Trạng thái hiện tại của một tác vụ."""
        with self._lock:
            definition = self._require(key)
            enabled, schedule, params = self._settings(key)
            message = self._messages.get(key)
        job = self._scheduler.get_job(self.JOB_PREFIX + key)
        last_status = job.last_status if job is not None else "never"
        if message is None and job is not None and job.last_error:
            message = f"Lỗi: {job.last_error}"
        return TaskStatus(
            key=key,
            title=definition.title,
            description=definition.description,
            enabled=enabled,
            schedule=schedule,
            schedule_text=schedule.describe(),
            params=params,
            parameters=definition.parameters,
            running=bool(job is not None and job.is_running),
            next_run=job.next_run if (job is not None and enabled) else None,
            last_run=job.last_run if job is not None else None,
            last_status=last_status,
            last_message=message,
            last_duration=job.last_duration if job is not None else None,
        )

    def statuses(self) -> List[TaskStatus]:
        """Trạng thái của mọi tác vụ theo thứ tự đăng ký."""
        return [self.status(key) for key in self.keys()]

    # ------------------------------------------------------------------ thông báo
    def add_listener(self, listener: Callable[[str], None]) -> None:
        """
        Đăng ký hàm được gọi với `key` mỗi khi trạng thái một tác vụ thay đổi.
        Hàm có thể được gọi từ LUỒNG NỀN -> muốn cập nhật giao diện phải chuyển về luồng giao diện.
        """
        with self._lock:
            if listener not in self._listeners:
                self._listeners.append(listener)

    def remove_listener(self, listener: Callable[[str], None]) -> None:
        """Gỡ hàm đã đăng ký bằng add_listener()."""
        with self._lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def _notify(self, key: str) -> None:
        with self._lock:
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(key)
            except Exception:  # pylint: disable=broad-except
                logger.exception("Lỗi trong hàm nhận thông báo của trình quản lý tác vụ")

    def _on_job_event(self, event: JobEvent) -> None:
        if event.job_id.startswith(self.JOB_PREFIX):
            self._notify(event.job_id[len(self.JOB_PREFIX):])
