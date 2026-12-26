# Bộ lập lịch và trình quản lý tác vụ

Hai tệp này là "động cơ" của mọi công việc tự động trong phần mềm. `scheduler.py` chứa `JobScheduler`: một luồng nền
tính xem việc nào tới giờ rồi cho việc đó chạy, có chạy bù khi máy ngủ hoặc khi phần mềm tắt đúng giờ hẹn. `tasks.py`
chứa `ScheduledTaskManager`: lớp ghép các tác vụ do lập trình viên khai báo với lịch mà Admin chọn ở trang "Lập lịch",
rồi lưu lựa chọn đó xuống tệp. Đây là phần chạy nhiều luồng và tính thời gian, nên tài liệu nói kỹ bốn chuyện: cách
tính lần chạy kế tiếp, cách xử lý khi máy ngủ hoặc đổi giờ, cách dùng khóa, và cách dừng an toàn khi thoát phần mềm.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/schedule_work/scheduler.py`](../../src/schedule_work/scheduler.py) | 873 | Bộ lập lịch `JobScheduler`: quy tắc tính giờ (Trigger), vòng lặp lập lịch, chạy bù, thử lại, lưu trạng thái |
| [`src/schedule_work/tasks.py`](../../src/schedule_work/tasks.py) | 526 | `ScheduledTaskManager`: tác vụ bật/tắt và đổi giờ được từ giao diện; lưu thiết lập của người dùng |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

---

## `src/schedule_work/scheduler.py`

**Vai trò.** Tệp định nghĩa bộ lập lịch dùng chung của phần mềm. `src/main.py` tạo đúng một `JobScheduler` trong
`App.__init__` (kèm tệp trạng thái `%APPDATA%\<APP_FOLDER_DATA>\scheduler_state.json` và hàm `self.ui.post` để đưa việc
về luồng giao diện), đặt nó vào `AppContext` (`src/core/context.py`), gọi `start()` lúc mở phần mềm và
`shutdown(wait=True, timeout=2.0)` trong `App.destroy()` lúc thoát. `src/schedule_work/tasks.py` đăng ký công việc qua
`add_job()`; `src/schedule_work/schedule_work.py` bọc lại cho cách gọi cũ. Tệp chỉ dùng thư viện chuẩn của Python.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, hằng số | 1–62 | Hướng dẫn dùng nhanh; `LATE_TOLERANCE` = 90 giây |
| `parse_clock()` | 65–86 | Đổi `7, 30` hoặc `"07:30"` thành `datetime.time` |
| `Trigger` | 93–109 | Lớp gốc của mọi quy tắc tính thời điểm chạy |
| `_CalendarTrigger` | 112–148 | Lịch kiểu "một giờ cố định vào những ngày thỏa điều kiện" |
| `DailyTrigger`, `WeeklyTrigger`, `MonthlyTrigger` | 151–222 | Hằng ngày, hằng tuần, hằng tháng |
| `IntervalTrigger` | 225–238 | Lặp theo chu kỳ |
| `Job` | 245–284 | Một công việc đã đăng ký cùng trạng thái của nó |
| `JobEvent` | 287–297 | Thông báo gửi cho listener sau mỗi lượt xử lý |
| `_parse_datetime()`, `_format_datetime()` | 304–316 | Đổi qua lại giữa `datetime` và chuỗi ISO |
| `_StateStore` | 319–381 | Tệp JSON ghi nhớ lần chạy gần nhất |
| `JobScheduler` (docstring, `__init__()`) | 388–417 | Tạo bộ lập lịch |
| `running`, `set_ui_post()`, `start()`, `shutdown()` | 420–467 | Vòng đời: khởi động và dừng |
| `add_job()` và bốn hàm rút gọn | 470–548 | Đăng ký công việc |
| `remove_job()` … `remove_listener()` | 551–637 | Quản lý công việc và listener |
| `_require()`, `_with_jitter()`, `_plan_from_now()` | 640–655 | Hàm phụ |
| `_plan_first_run()` | 657–710 | Tính lượt đầu khi đăng ký, có xét chạy bù |
| `_run()` | 712–750 | Vòng lặp của luồng lập lịch |
| `_fire()` | 752–766 | Quyết định chạy hay bỏ qua một lượt bị trễ |
| `_start()` | 768–806 | Mở luồng riêng cho lượt chạy (hoặc đưa về luồng giao diện) |
| `_execute()` | 808–864 | Chạy hàm, ghi kết quả, hẹn thử lại |
| `_emit()` | 866–873 | Gọi các listener |

**Những khái niệm dùng suốt tệp**

- **Giờ danh nghĩa** (`_next_nominal`, khi tới hạn gọi là `scheduled_for`): thời điểm đúng theo lịch, ví dụ 02:00:00.
- **Giờ chạy thật** (`next_run`): giờ danh nghĩa cộng độ lệch ngẫu nhiên `jitter`, hoặc "bây giờ + 15 giây" khi chạy bù
  lúc khởi động. Vòng lặp chỉ so `next_run` với đồng hồ.
- **Lỡ lịch**: lúc xét tới thì đã trễ hơn `LATE_TOLERANCE` (90 giây) so với `next_run`, thường do máy ngủ.
- **Chạy bù**: chạy đúng MỘT lần cho lượt đã lỡ, dù đã lỡ bao nhiêu lượt.
- **Thử lại**: chạy lại sau khi hàm công việc ném ngoại lệ (`max_retries`, `retry_delay_seconds`).
- **Ba loại luồng**: luồng giao diện (Tk; nơi tạo và dừng bộ lập lịch), luồng lập lịch (tên `AppScheduler`, chạy
  `_run()`), luồng công việc (tên `job-<id>`, mỗi lượt chạy một luồng). Dữ liệu chung của ba loại luồng được bảo vệ
  bằng một biến điều kiện duy nhất là `self._cond`.
- Mọi thời điểm đều là **giờ địa phương không kèm múi giờ** (lấy từ `datetime.now()`).

### Dòng 1–38 — Docstring đầu tệp: cách dùng nhanh và các tính chất chính

```python
# ◄ Chuỗi ba nháy đứng đầu tệp là docstring của mô-đun: không chạy gì, chỉ mô tả cách dùng và các tính chất chính.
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
```

Mỗi gạch đầu dòng trong docstring ứng với một chỗ trong mã, nên có thể dùng nó làm mục lục:

| Tính chất | Nơi thực hiện |
|---|---|
| Một luồng, ngủ tới đúng thời điểm kế tiếp | `_run()` (dòng 712–750) |
| Công việc chạy trong luồng riêng, lỗi không làm hỏng lịch | `_start()` và `_execute()` |
| Chạy bù khi lỡ lịch | `_plan_first_run()` (phần mềm đã đóng), `_fire()` (máy ngủ khi phần mềm đang mở) |
| Ghi nhớ lần chạy gần nhất | `_StateStore` |
| Tự thử lại khi lỗi | cuối `_execute()` hẹn giờ, nhánh `_retry_at` trong `_run()` thực hiện |
| Không chạy chồng | `_start()` kiểm tra `job._running` |
| Ngày 29/30/31 ở tháng thiếu ngày | `MonthlyTrigger._matches()` |
| `run_on_ui=True` | `_start()` gọi `self._ui_post` |
| Dừng an toàn | `shutdown()` |

### Dòng 39–62 — Import và hằng số

```python
from __future__ import annotations          # ◄ hoãn việc đánh giá chú thích kiểu: được ghi tên lớp khai báo ở phía dưới

import calendar                             # ◄ `calendar.monthrange()`: hỏi một tháng có bao nhiêu ngày
import json                                 # ◄ đọc/ghi tệp trạng thái
import logging
import os                                   # ◄ `os.fsync`, `os.replace`: ghi tệp an toàn
import random                               # ◄ sinh độ lệch ngẫu nhiên (jitter) cho giờ chạy
import tempfile                             # ◄ tạo tệp tạm khi ghi trạng thái
import threading                            # ◄ luồng, khóa, biến điều kiện
import time                                 # ◄ đồng hồ đơn điệu: đo khoảng chờ và thời lượng chạy
import uuid                                 # ◄ sinh định danh ngẫu nhiên cho công việc không đặt `job_id`
from dataclasses import dataclass, field    # ◄ `@dataclass` tự sinh `__init__`, `__repr__`... từ danh sách trường
from datetime import date, datetime, timedelta
from datetime import time as dt_time        # ◄ đổi tên thành `dt_time` để không trùng với mô-đun `time` ở trên
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)        # ◄ logger tên "schedule_work.scheduler"; nơi ghi do `src/main.py` cấu hình

# Trễ trong khoảng này vẫn coi là chạy đúng giờ (không tính là lỡ lịch)
LATE_TOLERANCE = timedelta(seconds=90)      # ◄ ngưỡng phân biệt "chạy hơi trễ" với "lỡ lịch", dùng trong `_fire()`

# ◄ Tên viết tắt tiếng Anh của thứ trong tuần; vị trí trong bộ chính là số thứ (0 = Thứ 2) theo `date.weekday()`.
_WEEKDAY_NAMES = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
# ◄ Nhãn tiếng Việt cùng thứ tự, dùng khi mô tả lịch trong log.
_WEEKDAY_LABELS = ("Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật")
```

**Vì sao là 90 giây.** Vòng lặp lập lịch thức dậy đúng giờ hẹn, và nhiều nhất 30 giây lại xem đồng hồ một lần
(`max_wait_seconds`). Lúc bình thường độ trễ chỉ vài mili giây, nên trễ quá 90 giây gần như chắc chắn là do máy vừa
ngủ dậy hoặc đồng hồ vừa bị chỉnh, và lượt đó được xử lý theo quy tắc lỡ lịch.

### Dòng 65–86 — `parse_clock()`: chuẩn hóa giờ trong ngày

```python
def parse_clock(hour: Union[int, str], minute: Union[int, str, None] = None,
                second: Union[int, str] = 0) -> dt_time:
    """
    Chuẩn hóa thời điểm trong ngày. Chấp nhận:
        parse_clock(7, 30)   parse_clock("7", "5")   parse_clock("07:30")   parse_clock("07:30:15")
    """
    # ◄ Trường hợp gọi bằng MỘT chuỗi có dấu hai chấm ("HH:MM" hoặc "HH:MM:SS"): tách ra giờ, phút, giây.
    if minute is None and isinstance(hour, str) and ":" in hour:
        parts = hour.strip().split(":")                 # ◄ "07:30:15" → ["07", "30", "15"]
        if len(parts) not in (2, 3):                    # ◄ chỉ nhận 2 hoặc 3 phần
            raise ValueError(f"Thời gian không hợp lệ: {hour!r} (cần dạng HH:MM)")
        hour, minute = parts[0], parts[1]
        if len(parts) == 3:
            second = parts[2]
    try:
        hour_value = int(str(hour).strip())             # ◄ đổi qua chuỗi rồi mới sang số: nhận cả 7, "7", " 07 "
        # ◄ Không truyền phút thì coi là 0, ví dụ parse_clock(7) = 07:00:00.
        minute_value = int(str(0 if minute is None else minute).strip())
        second_value = int(str(second).strip())
    except (TypeError, ValueError) as exc:
        # ◄ `raise ... from exc`: ném lỗi mới dễ hiểu hơn nhưng vẫn giữ lỗi gốc làm "nguyên nhân" trong traceback.
        raise ValueError(f"Thời gian không hợp lệ: giờ={hour!r}, phút={minute!r}") from exc
    # ◄ Kiểm tra phạm vi: giờ 0–23, phút và giây 0–59 ("24:00" bị từ chối).
    if not (0 <= hour_value <= 23 and 0 <= minute_value <= 59 and 0 <= second_value <= 59):
        raise ValueError(f"Thời gian ngoài phạm vi: {hour_value}:{minute_value}:{second_value}")
    return dt_time(hour_value, minute_value, second_value)   # ◄ `datetime.time`: giờ trong ngày, chưa gắn ngày nào
```

Hàm này được gọi ở hai nơi: `_CalendarTrigger.__init__()` ngay bên dưới, và `ScheduleSpec.normalized()` trong
`src/schedule_work/tasks.py` (kiểm tra ô "Giờ chạy" người dùng nhập). Mọi dữ liệu sai đều quy về một loại lỗi
`ValueError` nên nơi gọi chỉ cần bắt một loại.

### Dòng 89–109 — `Trigger`: lớp gốc của mọi quy tắc tính giờ

```python
# =============================================================================
# Trigger: quy tắc tính thời điểm chạy
# =============================================================================

class Trigger:
    """Quy tắc tính thời điểm chạy của một công việc."""

    def next_after(self, moment: datetime) -> Optional[datetime]:
        """Thời điểm chạy đầu tiên SAU `moment` (None nếu không còn lần nào)."""
        raise NotImplementedError               # ◄ lớp con BẮT BUỘC viết lại hàm này

    def previous_at_or_before(self, moment: datetime) -> Optional[datetime]:
        """Thời điểm theo lịch gần nhất tại/trước `moment` (dùng để phát hiện lỡ lịch)."""
        return None                             # ◄ mặc định "không biết": loại lịch đó không xét chạy bù theo cách này

    def describe(self) -> str:
        """Mô tả ngắn gọn để ghi log/hiển thị."""
        return self.__class__.__name__          # ◄ mặc định trả tên lớp; lớp con trả câu tiếng Việt

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}: {self.describe()}>"   # ◄ chuỗi hiện ra khi in đối tượng lúc gỡ lỗi
```

Bộ lập lịch chỉ biết tới hai câu hỏi này: "lượt kế tiếp sau thời điểm X là khi nào" và "lượt gần nhất trước thời điểm X
là khi nào". Muốn thêm kiểu lịch mới (ví dụ ngày làm việc cuối tháng) chỉ cần viết một lớp con trả lời hai câu đó.

### Dòng 112–148 — `_CalendarTrigger`: một giờ cố định vào những ngày thỏa điều kiện

```python
class _CalendarTrigger(Trigger):
    """Trigger chạy vào một giờ cố định của những ngày thỏa điều kiện `_matches`."""

    # ◄ Số ngày tối đa được dò khi tìm lượt kế tiếp (khoảng 5 năm); hết giới hạn mà không thấy thì trả None.
    _SCAN_DAYS = 366 * 5   # Đủ cho mọi quy tắc theo lịch (kể cả 29/02)

    def __init__(self, hour: Union[int, str], minute: Union[int, str, None] = None,
                 second: Union[int, str] = 0) -> None:
        self.at = parse_clock(hour, minute, second)        # ◄ giờ chạy trong ngày; sai định dạng thì ném `ValueError`

    def _matches(self, day: date) -> bool:
        raise NotImplementedError                          # ◄ lớp con trả lời: ngày `day` có phải ngày chạy không

    def next_after(self, moment: datetime) -> Optional[datetime]:
        day = moment.date()                                # ◄ bắt đầu dò từ chính ngày của `moment`
        for _ in range(self._SCAN_DAYS):
            if self._matches(day):
                candidate = datetime.combine(day, self.at) # ◄ ghép ngày đang xét với giờ chạy thành một thời điểm
                if candidate > moment:                     # ◄ phải SAU hẳn `moment`: đúng bằng thì chưa tính
                    return candidate
            try:
                day += timedelta(days=1)                   # ◄ chưa được thì sang ngày kế
            except OverflowError:
                return None                                # ◄ vượt quá ngày lớn nhất Python biểu diễn được (31/12/9999)
        return None

    def previous_at_or_before(self, moment: datetime) -> Optional[datetime]:
        day = moment.date()
        for _ in range(self._SCAN_DAYS):
            if self._matches(day):
                candidate = datetime.combine(day, self.at)
                if candidate <= moment:                    # ◄ lượt theo lịch gần nhất tính tới `moment` (kể cả đúng bằng)
                    return candidate
            try:
                day -= timedelta(days=1)                   # ◄ dò LÙI từng ngày
            except OverflowError:
                return None
        return None
```

**Cách tính lần chạy kế tiếp.** `next_after()` không dùng công thức mà dò từng ngày: ngày nào thỏa `_matches()` thì
ghép với giờ `self.at`, mốc đầu tiên lớn hơn hẳn `moment` là đáp án. Ví dụ lịch hằng ngày 07:30 và `moment` là
25/12 lúc 08:00: mốc 25/12 07:30 không lớn hơn `moment` nên bị bỏ, mốc 26/12 07:30 được trả về. Dấu `>` (không phải
`>=`) bảo đảm một lượt không bị tính hai lần khi `moment` rơi đúng vào giờ hẹn. Cách dò chậm hơn công thức một chút
nhưng dùng chung được cho mọi quy tắc (thứ trong tuần, ngày cuối tháng), và mỗi lần chỉ lặp nhiều nhất vài chục vòng.

`previous_at_or_before()` dò lùi và dùng `<=`. Nó trả lời câu "lượt gần nhất lẽ ra phải chạy là lúc nào", là dữ liệu để
`_plan_first_run()` phát hiện lượt bị lỡ trong lúc phần mềm đóng.

Lớp này chỉ so giờ địa phương "trần" nên không biết tới giờ mùa hè (DST). Việt Nam không đổi giờ theo mùa nên không
bị ảnh hưởng; nếu triển khai ở nơi có DST thì lượt hẹn rơi vào giờ bị nhảy qua sẽ được coi là lượt trễ.

### Dòng 151–158 — `DailyTrigger`: hằng ngày

```python
class DailyTrigger(_CalendarTrigger):
    """Hằng ngày vào một giờ cố định."""

    def _matches(self, day: date) -> bool:
        return True                                        # ◄ ngày nào cũng là ngày chạy

    def describe(self) -> str:
        return f"hằng ngày lúc {self.at.strftime('%H:%M:%S')}"   # ◄ ví dụ "hằng ngày lúc 07:30:00"
```

### Dòng 161–193 — `WeeklyTrigger`: hằng tuần vào các thứ chỉ định

```python
class WeeklyTrigger(_CalendarTrigger):
    """
    Hằng tuần vào các thứ chỉ định.
    `weekdays`: số 0..6 (0 = Thứ 2 ... 6 = Chủ nhật, giống datetime.weekday())
    hoặc tên viết tắt "MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN".
    """

    def __init__(self, weekdays: Iterable[Union[int, str]], hour: Union[int, str],
                 minute: Union[int, str, None] = None, second: Union[int, str] = 0) -> None:
        super().__init__(hour, minute, second)             # ◄ lớp cha lo phần giờ chạy (`self.at`)
        if isinstance(weekdays, (int, str)):               # ◄ truyền một giá trị lẻ (3 hoặc "THU") vẫn nhận
            weekdays = [weekdays]
        normalized = set()                                 # ◄ tập hợp: tự loại các thứ bị ghi trùng
        for item in weekdays:
            if isinstance(item, str):
                key = item.strip().upper()[:3]             # ◄ "monday", " Mon " đều thành "MON"
                if key not in _WEEKDAY_NAMES:
                    raise ValueError(f"Thứ không hợp lệ: {item!r}")
                normalized.add(_WEEKDAY_NAMES.index(key))  # ◄ vị trí trong bộ tên chính là số thứ (MON → 0)
            # ◄ Loại riêng `bool`: trong Python `True` cũng là một `int` (bằng 1), dễ bị hiểu nhầm thành Thứ 3.
            elif isinstance(item, int) and not isinstance(item, bool) and 0 <= item <= 6:
                normalized.add(item)
            else:
                raise ValueError(f"Thứ không hợp lệ: {item!r} (cần 0..6 hoặc MON..SUN)")
        if not normalized:
            raise ValueError("Cần ít nhất một thứ trong tuần")
        self.weekdays = frozenset(normalized)              # ◄ `frozenset`: tập hợp không sửa được sau khi tạo

    def _matches(self, day: date) -> bool:
        return day.weekday() in self.weekdays              # ◄ `weekday()`: Thứ 2 = 0 ... Chủ nhật = 6

    def describe(self) -> str:
        days = ", ".join(_WEEKDAY_LABELS[index] for index in sorted(self.weekdays))
        return f"hằng tuần ({days}) lúc {self.at.strftime('%H:%M:%S')}"   # ◄ "hằng tuần (Thứ 2, Thứ 5) lúc 08:00:00"
```

Ví dụ: `WeeklyTrigger(["MON", "thu"], "08:00")` cho `weekdays = {0, 3}`. Hôm nay là Thứ 3 thì `next_after()` dò qua
Thứ 3, Thứ 4 (không khớp) rồi dừng ở Thứ 5 lúc 08:00.

### Dòng 196–222 — `MonthlyTrigger`: hằng tháng, có xử lý tháng thiếu ngày

```python
class MonthlyTrigger(_CalendarTrigger):
    """
    Hằng tháng vào ngày `day` (1..31).
    `clamp=True` (mặc định): tháng không có ngày đó thì chạy vào NGÀY CUỐI THÁNG
    (ví dụ day=31 -> 30/04, 28 hoặc 29/02). `clamp=False`: bỏ qua tháng đó.
    """

    # ◄ Dấu `*` trong danh sách tham số: những tham số đứng sau nó (ở đây là `clamp`) bắt buộc phải gọi bằng tên.
    def __init__(self, day: Union[int, str], hour: Union[int, str],
                 minute: Union[int, str, None] = None, second: Union[int, str] = 0,
                 *, clamp: bool = True) -> None:
        super().__init__(hour, minute, second)
        try:
            self.day = int(str(day).strip())               # ◄ nhận cả số lẫn chuỗi ("31")
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Ngày trong tháng không hợp lệ: {day!r}") from exc
        if not 1 <= self.day <= 31:
            raise ValueError(f"Ngày trong tháng phải từ 1 đến 31, nhận {self.day}")
        self.clamp = clamp

    def _matches(self, day: date) -> bool:
        if self.clamp:
            last_day = calendar.monthrange(day.year, day.month)[1]   # ◄ phần tử thứ hai = số ngày của tháng đó
            return day.day == min(self.day, last_day)      # ◄ hẹn ngày 31 mà tháng chỉ có 30 ngày → khớp ngày 30
        return day.day == self.day                         # ◄ không "kẹp": tháng không có ngày đó thì không ngày nào khớp

    def describe(self) -> str:
        return f"ngày {self.day} hằng tháng lúc {self.at.strftime('%H:%M:%S')}"
```

Ví dụ `MonthlyTrigger(31, 17, 0)`: tháng 1 chạy ngày 31, tháng 2 năm 2027 chạy ngày 28, tháng 4 chạy ngày 30. Với
`clamp=False`, tháng 2 và tháng 4 bị bỏ qua; `next_after()` vẫn tìm ra tháng kế có ngày 31 vì giới hạn dò tới khoảng 5 năm.

### Dòng 225–238 — `IntervalTrigger`: lặp theo chu kỳ

```python
class IntervalTrigger(Trigger):
    """Lặp lại sau mỗi khoảng thời gian cố định, tính từ lần chạy trước."""

    def __init__(self, *, seconds: float = 0, minutes: float = 0, hours: float = 0,
                 days: float = 0) -> None:
        # ◄ Cộng mọi đơn vị thành một khoảng thời gian; ví dụ minutes=90 và hours=1 cho 2 giờ 30 phút.
        self.interval = timedelta(seconds=seconds, minutes=minutes, hours=hours, days=days)
        if self.interval.total_seconds() <= 0:
            raise ValueError("Chu kỳ lặp phải lớn hơn 0")  # ◄ chu kỳ 0 sẽ làm vòng lặp lập lịch chạy liên tục

    def next_after(self, moment: datetime) -> Optional[datetime]:
        return moment + self.interval                      # ◄ lượt kế = thời điểm đưa vào + một chu kỳ

    def describe(self) -> str:
        return f"mỗi {self.interval}"                      # ◄ ví dụ "mỗi 0:15:00"
```

Lớp này không viết lại `previous_at_or_before()` nên hàm đó trả `None`: lịch chu kỳ không có "mốc theo lịch" cố định.
Việc chạy bù cho lịch chu kỳ được xử lý riêng trong `_plan_first_run()` bằng cách lấy lần chạy gần nhất cộng một chu kỳ.
Trong vòng lặp, `next_after(now)` được gọi ngay lúc phát hiện lượt hiện tại tới hạn (dòng 731), nên chu kỳ tính từ lúc
lượt trước BẮT ĐẦU chứ không phải lúc nó chạy xong.

### Dòng 241–263 — `Job`: phần cấu hình của một công việc

```python
# =============================================================================
# Job và sự kiện
# =============================================================================

# ◄ `@dataclass`: Python tự sinh `__init__`, `__repr__`, `__eq__` từ danh sách trường khai báo bên dưới.
@dataclass
class Job:
    """Một công việc đã đăng ký với bộ lập lịch. Các trường trạng thái chỉ nên ĐỌC."""

    id: str                                         # ◄ định danh; cũng là khóa trong tệp trạng thái
    name: str                                       # ◄ tên hiện trong log và trên giao diện
    func: Callable[..., Any] = field(repr=False)    # ◄ hàm được gọi khi tới giờ; `repr=False`: không in ra khi in Job
    trigger: Trigger = field()                      # ◄ quy tắc tính giờ chạy
    args: Tuple[Any, ...] = ()                      # ◄ tham số vị trí truyền cho `func`
    # ◄ Tham số theo tên. `default_factory=dict`: mỗi Job có một dict MỚI (viết `= {}` thì mọi Job dùng chung một dict).
    kwargs: Dict[str, Any] = field(default_factory=dict)
    run_on_ui: bool = False                         # ◄ True: chạy `func` trên luồng giao diện
    catch_up: bool = True                           # ◄ True: lỡ lịch thì chạy bù một lần
    misfire_grace: Optional[timedelta] = None       # ◄ chỉ chạy bù nếu trễ không quá khoảng này (None = không giới hạn)
    jitter_seconds: float = 0.0                     # ◄ cộng ngẫu nhiên 0..N giây vào giờ chạy
    allow_overlap: bool = False                     # ◄ True: cho lượt mới chạy khi lượt trước chưa xong
    max_retries: int = 0                            # ◄ số lần thử lại tối đa sau khi hàm ném ngoại lệ
    retry_delay_seconds: float = 300.0              # ◄ chờ bao lâu rồi mới thử lại
    enabled: bool = True                            # ◄ False: vẫn nằm trong danh sách nhưng vòng lặp bỏ qua
    persist: bool = True                            # ◄ True: ghi lần chạy gần nhất xuống tệp trạng thái
```

### Dòng 265–284 — `Job`: phần trạng thái do bộ lập lịch cập nhật

```python
    # ---- trạng thái (do bộ lập lịch cập nhật) ----
    next_run: Optional[datetime] = None             # ◄ giờ chạy thật của lượt kế tiếp (đã cộng jitter)
    last_run: Optional[datetime] = None             # ◄ lúc lượt gần nhất BẮT ĐẦU chạy
    last_duration: Optional[float] = None           # ◄ lượt gần nhất chạy mất bao nhiêu giây
    last_status: str = "never"         # never | ok | error | missed | skipped    # ◄ kết quả lượt gần nhất
    last_error: Optional[str] = None                # ◄ "TênLỗi: thông điệp" của lượt lỗi gần nhất (cắt còn 500 ký tự)
    run_count: int = 0                              # ◄ số lượt đã chạy kể từ khi Job được tạo
    error_count: int = 0                            # ◄ số lượt lỗi
    consecutive_errors: int = 0                     # ◄ số lượt lỗi liên tiếp; về 0 khi có một lượt thành công

    # ◄ Năm trường nội bộ (tên bắt đầu bằng gạch dưới) chỉ dành cho vòng lặp lập lịch:
    # ◄   _next_nominal        giờ danh nghĩa (chưa cộng jitter) của lượt kế tiếp;
    # ◄   _retry_at            thời điểm sẽ thử lại (None = không có lượt thử lại nào đang chờ);
    # ◄   _retry_scheduled_for giờ danh nghĩa của lượt đang được thử lại;
    # ◄   _retries_used        đã thử lại mấy lần;   _running: số lượt đang chạy cùng lúc (thường là 0 hoặc 1).
    _next_nominal: Optional[datetime] = field(default=None, repr=False)
    _retry_at: Optional[datetime] = field(default=None, repr=False)
    _retry_scheduled_for: Optional[datetime] = field(default=None, repr=False)
    _retries_used: int = field(default=0, repr=False)
    _running: int = field(default=0, repr=False)

    # ◄ `@property`: biến hàm thành thuộc tính chỉ đọc, gọi là `job.is_running` (không có dấu ngoặc).
    @property
    def is_running(self) -> bool:
        """Công việc có đang chạy hay không."""
        return self._running > 0
```

`_running` là số đếm chứ không phải cờ True/False vì khi `allow_overlap=True` có thể có nhiều lượt chạy cùng lúc. Các
trường trạng thái bị nhiều luồng ghi, nên mã bên ngoài chỉ nên đọc (như chính docstring của lớp dặn).

Chú thích của `last_status` liệt kê cả `skipped`, nhưng mã hiện tại không gán giá trị này ở đâu: lượt bị bỏ qua vì chạy
chồng chỉ phát sự kiện `skipped` (xem `_start()`), còn `last_status` giữ nguyên giá trị cũ. Giá trị `missed` chỉ nằm
trong bộ nhớ (không ghi xuống tệp), nên mở lại phần mềm thì trạng thái trở về kết quả của lượt chạy thật gần nhất.

### Dòng 287–297 — `JobEvent`: thông báo cho listener

```python
# ◄ `frozen=True`: đối tượng không sửa được sau khi tạo, nên chuyền qua lại giữa các luồng mà không lo bị đổi giữa chừng.
@dataclass(frozen=True)
class JobEvent:
    """Thông báo gửi tới các listener sau mỗi lần xử lý một công việc."""

    job_id: str
    name: str
    kind: str                           # executed | error | missed | skipped
    scheduled_for: Optional[datetime]               # ◄ giờ danh nghĩa của lượt này
    started_at: Optional[datetime] = None           # ◄ lúc bắt đầu chạy (None với `missed`/`skipped` vì chưa hề chạy)
    duration: Optional[float] = None                # ◄ số giây đã chạy
    error: Optional[BaseException] = None           # ◄ ngoại lệ mà hàm công việc ném ra (nếu có)
```

Bốn loại sự kiện: `executed` (đã chạy xong, không lỗi), `error` (đã chạy và ném ngoại lệ), `missed` (trễ quá mức cho
phép nên không chạy), `skipped` (lượt trước chưa xong nên không chạy). Nơi nhận hiện nay là
`ScheduledTaskManager._on_job_event()` trong `src/schedule_work/tasks.py`.

### Dòng 300–316 — Đổi qua lại giữa `datetime` và chuỗi trong tệp JSON

```python
# =============================================================================
# Lưu trạng thái xuống tệp
# =============================================================================

def _parse_datetime(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value:     # ◄ tệp JSON có thể bị sửa tay: không phải chuỗi thì coi như không có
        return None
    try:
        parsed = datetime.fromisoformat(value)      # ◄ đọc chuỗi dạng "2026-12-25T07:30:00"
    except ValueError:
        return None                                 # ◄ chuỗi sai định dạng: cũng coi như không có
    # Bộ lập lịch dùng giờ địa phương không kèm múi giờ
    # ◄ Chuỗi có kèm múi giờ thì bỏ phần múi giờ, giữ nguyên con số ngày giờ.
    return parsed.replace(tzinfo=None) if parsed.tzinfo is not None else parsed


def _format_datetime(value: Optional[datetime]) -> Optional[str]:
    # ◄ Ghi chính xác tới giây (bỏ phần micro giây); None thì giữ là None (thành `null` trong JSON).
    return value.isoformat(timespec="seconds") if value is not None else None
```

Python không cho so sánh một `datetime` có múi giờ với một `datetime` không có múi giờ (ném `TypeError`). Vì cả tệp dùng
giờ địa phương "trần", `_parse_datetime()` bỏ múi giờ ngay ở cửa vào để mọi phép so phía sau luôn chạy được.

### Dòng 319–342 — `_StateStore`: khởi tạo và đọc tệp trạng thái

```python
class _StateStore:
    """Ghi nhớ lần chạy gần nhất của từng công việc (JSON, ghi kiểu nguyên tử)."""

    def __init__(self, path: Optional[Union[str, os.PathLike]]) -> None:
        self._path = Path(path) if path else None       # ◄ None: không có tệp, chỉ nhớ trong RAM
        self._lock = threading.Lock()                   # ◄ khóa: mỗi lúc chỉ một luồng được đụng tới `_jobs` và tệp
        self._jobs: Dict[str, Dict[str, Any]] = {}      # ◄ {job_id: {"last_run": ..., "last_scheduled": ..., ...}}
        self._save_failed = False                       # ◄ đã cảnh báo lỗi ghi tệp hay chưa (để chỉ cảnh báo một lần)
        self._load()

    def _load(self) -> None:
        if self._path is None:
            return
        try:
            with open(self._path, "r", encoding="utf-8") as stream:
                data = json.load(stream)
            jobs = data.get("jobs") if isinstance(data, dict) else None
            if isinstance(jobs, dict):
                # ◄ Chỉ nhận những mục có giá trị là dict; mục hỏng bị bỏ qua thay vì làm hỏng cả tệp.
                self._jobs = {str(key): value for key, value in jobs.items()
                              if isinstance(value, dict)}
        except FileNotFoundError:
            pass                                        # ◄ lần chạy đầu tiên chưa có tệp: chuyện bình thường
        except (OSError, ValueError) as exc:
            # ◄ Không mở được, hoặc JSON hỏng (`JSONDecodeError` là lớp con của `ValueError`): cảnh báo, coi như chưa có gì.
            logger.warning("Không đọc được trạng thái lập lịch %s: %s", self._path, exc)
```

`threading.Lock` là khóa loại trừ lẫn nhau: luồng nào vào khối `with self._lock:` trước thì chạy, các luồng khác đứng
chờ tới khi nó ra khỏi khối. Khóa này tách riêng với `self._cond` của `JobScheduler` và chỉ bảo vệ dữ liệu của tệp
trạng thái.

Tệp trạng thái trong phần mềm thật nằm ở `%APPDATA%\<APP_FOLDER_DATA>\scheduler_state.json` (đường dẫn do
`src/main.py` ghép từ `user_data_dir()` trong `src/core/paths.py` và `FILE_PATH["SCHEDULER_STATE"]` trong
`src/utils/constants.py`). Nội dung có dạng:

```json
{
  "version": 1,
  "jobs": {
    "task.system.log_cleanup": {
      "registered_at": "2026-12-01T08:15:02",
      "last_run": "2026-12-25T00:30:00",
      "last_scheduled": "2026-12-25T00:30:00",
      "last_status": "ok",
      "last_error": null
    }
  }
}
```

Ba mốc thời gian `registered_at` (lần đầu thấy công việc), `last_run` (lần chạy gần nhất) và `last_scheduled` (giờ danh
nghĩa của lần chạy đó) là đầu vào của phép tính chạy bù trong `_plan_first_run()`.

### Dòng 344–353 — `_StateStore.get()` và `update()`

```python
    def get(self, job_id: str) -> Dict[str, Any]:
        """Trả về bản sao trạng thái đã lưu của công việc (rỗng nếu chưa có)."""
        with self._lock:                                # ◄ `with` + khóa: tự nhả khóa khi ra khỏi khối, kể cả khi có lỗi
            return dict(self._jobs.get(job_id, {}))     # ◄ trả BẢN SAO: nơi gọi có sửa cũng không đụng dữ liệu gốc

    # ◄ `**values`: nhận các cặp tên=giá trị tùy ý, ví dụ update("x", last_run="...", last_status="ok").
    def update(self, job_id: str, **values: Any) -> None:
        """Cập nhật trạng thái của công việc rồi ghi xuống tệp."""
        with self._lock:
            self._jobs.setdefault(job_id, {}).update(values)   # ◄ chưa có mục thì tạo mục rỗng rồi chép giá trị mới vào
            self._save_locked()                         # ◄ ghi ngay xuống đĩa trong lúc vẫn giữ khóa
```

### Dòng 355–381 — `_StateStore._save_locked()`: ghi tệp kiểu nguyên tử

```python
    def _save_locked(self) -> None:
        if self._path is None:
            return
        temporary = None                                # ◄ đường dẫn tệp tạm; khác None nghĩa là còn tệp tạm phải dọn
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)   # ◄ tạo thư mục chứa tệp nếu chưa có
            # ◄ `ensure_ascii=False`: giữ nguyên chữ tiếng Việt trong thông báo lỗi; `indent=2`: dễ đọc khi mở bằng Notepad.
            payload = json.dumps({"version": 1, "jobs": self._jobs}, ensure_ascii=False, indent=2)
            # ◄ Tệp tạm nằm CÙNG thư mục với tệp đích (cùng ổ đĩa) để bước đổi tên phía dưới là một thao tác nguyên tử.
            # ◄ `delete=False`: không tự xóa khi đóng, vì ta còn phải đổi tên nó thành tệp chính.
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self._path.parent,
                                             prefix=self._path.name + ".", suffix=".tmp",
                                             delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(payload)
                stream.flush()                          # ◄ đẩy dữ liệu từ bộ đệm của Python xuống hệ điều hành
                os.fsync(stream.fileno())               # ◄ yêu cầu Windows ghi hẳn xuống đĩa (phòng mất điện)
            os.replace(temporary, self._path)           # ◄ đổi tên tệp tạm đè lên tệp chính trong MỘT thao tác
            temporary = None                            # ◄ đổi tên xong: không còn tệp tạm nào phải dọn
            self._save_failed = False
        except OSError as exc:
            if not self._save_failed:   # Chỉ cảnh báo một lần để không làm đầy log
                self._save_failed = True
                logger.warning("Không lưu được trạng thái lập lịch %s: %s", self._path, exc)
        finally:
            if temporary is not None:                   # ◄ có lỗi giữa chừng: xóa tệp tạm còn sót lại
                try:
                    temporary.unlink()
                except OSError:
                    pass
```

Hậu tố `_locked` trong tên hàm là lời nhắc: nơi gọi phải đang giữ `self._lock`.

**Vì sao ghi kiểu nguyên tử.** Nếu ghi thẳng vào tệp chính mà mất điện giữa chừng, tệp sẽ cụt và lần mở sau không
đọc được. Ghi đủ vào tệp tạm rồi mới `os.replace()` thì tệp chính lúc nào cũng hoặc là bản cũ hoặc là bản mới trọn vẹn.

**Khi ghi thất bại.** Trên Windows, `os.replace()` ném `PermissionError` (một loại `OSError`) nếu tệp đích đang bị
chương trình khác mở, ví dụ phần mềm diệt virus đang quét. Lỗi được nuốt và chỉ cảnh báo một lần; dữ liệu trong RAM vẫn
đúng và lần cập nhật sau sẽ ghi lại. Hệ quả duy nhất: nếu phần mềm tắt trước lần ghi thành công kế tiếp thì lần chạy vừa
rồi không được ghi nhớ, và lần mở sau có thể chạy bù lại lượt đó.

### Dòng 384–417 — `JobScheduler`: docstring và hàm khởi tạo

```python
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

    # ◄ Dấu `*` đứng đầu: mọi tham số đều phải gọi bằng tên, ví dụ JobScheduler(state_path=..., name=...).
    def __init__(self, *, state_path: Optional[Union[str, os.PathLike]] = None,
                 ui_post: Optional[Callable[..., Any]] = None,
                 clock: Optional[Callable[[], datetime]] = None,
                 name: str = "JobScheduler", max_wait_seconds: float = 30.0,
                 catch_up_delay_seconds: float = 15.0) -> None:
        self._name = name                               # ◄ tên luồng lập lịch (trong phần mềm là "AppScheduler")
        self._ui_post = ui_post                         # ◄ hàm xếp một lời gọi vào hàng đợi của luồng giao diện
        self._clock = clock or datetime.now             # ◄ giữ HÀM lấy giờ (chưa gọi); bộ test thay bằng đồng hồ giả
        self._max_wait = max(0.01, float(max_wait_seconds))        # ◄ tối thiểu 10 mili giây để vòng lặp không quay tít
        # ◄ Khoảng chờ trước khi chạy bù lúc khởi động (mặc định 15 giây), không cho số âm.
        self._catch_up_delay = timedelta(seconds=max(0.0, float(catch_up_delay_seconds)))
        self._store = _StateStore(state_path)           # ◄ đọc tệp trạng thái ngay lúc tạo
        self._jobs: Dict[str, Job] = {}                 # ◄ {job_id: Job}; dict giữ thứ tự đăng ký
        self._cond = threading.Condition()              # ◄ biến điều kiện: vừa là khóa, vừa là chỗ cho luồng "ngủ chờ"
        self._thread: Optional[threading.Thread] = None # ◄ luồng lập lịch; chưa có cho tới khi gọi `start()`
        self._stopping = False                          # ◄ cờ "đang dừng": bật lên thì không lượt chạy mới nào được bắt đầu
        self._listeners: List[Callable[[JobEvent], None]] = []     # ◄ các hàm nhận `JobEvent`
```

**`threading.Condition` là gì.** Nó gồm một khóa và một hàng chờ. Luồng đang giữ khóa có thể gọi `wait(timeout)`: nó
nhả khóa, ngủ, và khi được đánh thức (luồng khác gọi `notify_all()`, hoặc hết `timeout`) thì lấy lại khóa rồi chạy
tiếp. Nhờ vậy luồng lập lịch ngủ được tới đúng giờ hẹn mà vẫn tỉnh ngay khi có thay đổi (thêm việc, đổi lịch, dừng
phần mềm). Khóa bên trong mặc định là loại lồng được (RLock): cùng một luồng được vào `with self._cond:` nhiều lớp.

**Quy ước khóa của cả lớp.** Mọi thao tác đọc/ghi `self._jobs`, các trường của `Job`, `self._stopping`,
`self._listeners` đều nằm trong `with self._cond:`. Ngược lại, hàm công việc và listener luôn được gọi khi KHÔNG giữ
khóa, để một hàm chạy lâu không làm đứng cả bộ lập lịch.

`src/main.py` tạo bộ lập lịch bằng `JobScheduler(state_path=user_data_dir() / FILE_PATH["SCHEDULER_STATE"],
ui_post=self.ui.post, name="AppScheduler")`; hai thông số thời gian giữ mặc định: xem lại đồng hồ ít nhất 30 giây một
lần, và chạy bù sau khi mở phần mềm 15 giây.

### Dòng 419–438 — Vòng đời: `running`, `set_ui_post()`, `start()`

```python
    # ------------------------------------------------------------ vòng đời
    @property
    def running(self) -> bool:
        """Luồng lập lịch có đang hoạt động hay không."""
        thread = self._thread                           # ◄ chép ra biến cục bộ để giá trị không đổi giữa hai lần dùng
        return thread is not None and thread.is_alive()

    def set_ui_post(self, ui_post: Optional[Callable[..., Any]]) -> None:
        """Gắn hàm đưa lời gọi về luồng giao diện (dùng cho run_on_ui=True)."""
        self._ui_post = ui_post

    def start(self) -> None:
        """Khởi động luồng lập lịch (gọi nhiều lần vẫn chỉ có một luồng)."""
        with self._cond:
            if self.running:                            # ◄ đã có luồng đang chạy: không tạo thêm
                return
            self._stopping = False                      # ◄ cho phép khởi động lại sau một lần `shutdown()`
            # ◄ `daemon=True`: luồng nền không giữ chân tiến trình; cửa sổ chính đóng thì Python thoát được ngay.
            self._thread = threading.Thread(target=self._run, name=self._name, daemon=True)
            self._thread.start()
        logger.debug("Bộ lập lịch '%s' đã khởi động", self._name)
```

Trong `src/main.py`, `start()` được gọi SAU khi đã đăng ký xong các tác vụ dựng sẵn (`_register_scheduled_jobs()`).
Thứ tự ngược lại cũng chạy đúng, vì `add_job()` luôn đánh thức luồng lập lịch. `set_ui_post()` hiện chưa có nơi nào
gọi: `main.py` truyền `ui_post` ngay lúc tạo.

### Dòng 440–467 — `shutdown()`: dừng an toàn khi thoát phần mềm

```python
    def shutdown(self, wait: bool = False, timeout: float = 5.0) -> None:
        """
        Dừng bộ lập lịch. Không nhận thêm lượt chạy mới.
        `wait=True`: chờ tối đa `timeout` giây cho các công việc đang chạy kết thúc.
        """
        # ◄ Hạn chót chung của cả hàm, tính bằng đồng hồ đơn điệu: `time.monotonic()` chỉ tăng, không đổi khi chỉnh giờ máy.
        deadline = time.monotonic() + max(0.0, timeout)
        with self._cond:
            self._stopping = True                       # ◄ từ đây `_start()` từ chối mọi lượt chạy mới
            self._cond.notify_all()                     # ◄ đánh thức luồng lập lịch đang ngủ để nó thấy cờ rồi thoát
            thread = self._thread
        # ◄ Chờ luồng lập lịch thoát, có giới hạn. Không tự chờ chính mình nếu hàm này được gọi từ luồng lập lịch.
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=max(0.1, deadline - time.monotonic()))   # ◄ `join` có `timeout`: không bao giờ treo vô hạn
        if wait:
            with self._cond:
                # Không chờ công việc run_on_ui: chúng chỉ chạy được trên luồng giao diện, mà khi đóng
                # ứng dụng thì chính luồng giao diện đang đứng ở đây -> chờ chỉ làm việc thoát chậm
                # đúng bằng `timeout` rồi vẫn phải bỏ. Lời gọi đã xếp hàng sẽ bị hàng đợi giao diện hủy.
                # ◄ Hàm con: còn công việc LUỒNG NỀN nào đang chạy trong danh sách không?
                def blocking_jobs() -> bool:
                    return any(job.is_running and not (job.run_on_ui and self._ui_post is not None)
                               for job in self._jobs.values())

                while blocking_jobs():
                    remaining = deadline - time.monotonic()        # ◄ còn bao nhiêu giây trước hạn chót
                    if remaining <= 0:
                        logger.warning("Còn công việc tự động chưa kết thúc khi dừng bộ lập lịch")
                        break                                      # ◄ hết giờ: không chờ nữa
                    # ◄ Nhả khóa và ngủ. Mỗi lượt chạy khi kết thúc đều gọi `notify_all()` (cuối `_execute()`) nên vòng này tỉnh ngay.
                    self._cond.wait(remaining)
        logger.debug("Bộ lập lịch '%s' đã dừng", self._name)
```

**Trình tự dừng khi thoát phần mềm.** `App.destroy()` trong `src/main.py` gọi `self.scheduler.shutdown(wait=True,
timeout=2.0)` trên luồng giao diện, bọc trong `try/except` để lỗi ở đây không chặn việc thoát:

1. Bật cờ `_stopping` và `notify_all()`. Luồng lập lịch đang ngủ trong `wait()` tỉnh dậy, lấy lại khóa, thấy cờ ở đầu
   vòng lặp (dòng 717) và kết thúc hàm `_run()`.
2. `join()` chờ luồng lập lịch tối đa phần còn lại của 2 giây (ít nhất 0,1 giây).
3. Vì `wait=True`, hàm chờ tiếp các công việc luồng nền đang chạy dở, vẫn trong cùng hạn chót 2 giây.
4. Hết hạn mà còn việc chưa xong thì chỉ ghi cảnh báo. Luồng công việc là luồng daemon nên bị cắt khi tiến trình
   kết thúc; Python không có cách dừng cưỡng bức một luồng. Lượt bị cắt chưa kịp ghi trạng thái, nên lần mở phần mềm sau
   nó được coi là lỡ lịch và chạy bù (nếu `catch_up=True`).

**Vì sao bỏ qua công việc `run_on_ui`.** Công việc loại này đã được xếp vào hàng đợi của luồng giao diện, mà chính
luồng giao diện đang đứng trong `shutdown()` nên không thể chạy nó; chờ chỉ tốn đúng `timeout` giây. Ngay sau đó
`App.destroy()` gọi `self.ui.stop()` và hàng đợi bị xóa. Lưu ý `blocking_jobs()` chỉ duyệt các `Job` còn trong
`self._jobs`: lượt đang chạy của một `Job` đã bị gỡ hoặc đã bị thay bằng `Job` mới cùng `id` thì không được chờ.

### Dòng 469–492 — `add_job()`: chữ ký hàm và ý nghĩa tham số

```python
    # --------------------------------------------------------- đăng ký job
    # ◄ Sau dấu `*` mọi tham số phải gọi bằng tên. Hàm trả về chính đối tượng `Job` vừa tạo.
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
```

Hai tham số không có trong docstring: `persist=False` tắt việc ghi nhớ dù có `job_id`; `replace_existing=False` khiến
hàm ném `ValueError` khi `job_id` đã tồn tại, thay vì thay thế công việc cũ.

### Dòng 493–522 — `add_job()`: kiểm tra, tạo `Job`, tính lượt đầu

```python
        if not callable(func):
            raise TypeError("func phải là hàm gọi được")
        if not isinstance(trigger, Trigger):
            raise TypeError("trigger phải là một Trigger (DailyTrigger, WeeklyTrigger, ...)")
        if job_id is None:
            job_id = f"job-{uuid.uuid4().hex[:12]}"     # ◄ tự sinh định danh ngẫu nhiên, ví dụ "job-3f9a1c0b7d2e"
            persist = False                             # ◄ định danh đổi sau mỗi lần mở phần mềm thì ghi nhớ cũng vô ích
        grace = None
        if misfire_grace_seconds is not None:
            grace = timedelta(seconds=max(0.0, float(misfire_grace_seconds)))   # ◄ đổi số giây thành khoảng thời gian

        job = Job(
            id=str(job_id),
            name=name or getattr(func, "__name__", str(job_id)),   # ◄ không đặt tên thì lấy tên hàm
            func=func, trigger=trigger, args=tuple(args), kwargs=dict(kwargs or {}),   # ◄ chép lại để nơi gọi sửa không ảnh hưởng
            run_on_ui=run_on_ui, catch_up=catch_up, misfire_grace=grace,
            jitter_seconds=max(0.0, float(jitter_seconds)), allow_overlap=allow_overlap,
            max_retries=max(0, int(max_retries)),
            retry_delay_seconds=max(1.0, float(retry_delay_seconds)),          # ◄ thử lại nhanh nhất là sau 1 giây
            enabled=enabled, persist=persist and self._store is not None,
        )
        with self._cond:
            if job.id in self._jobs and not replace_existing:
                raise ValueError(f"Công việc '{job.id}' đã tồn tại")
            # ◄ Tính `next_run` cho lượt đầu; `allow_catch_up=False` nghĩa là chỉ tính từ bây giờ, không xét lượt đã lỡ.
            self._plan_first_run(job, allow_catch_up=not skip_initial_catch_up)
            self._jobs[job.id] = job                    # ◄ thêm mới, hoặc THAY đối tượng Job cũ cùng `id`
            self._cond.notify_all()                     # ◄ đánh thức luồng lập lịch: việc mới có thể tới hạn sớm hơn mốc nó đang chờ
        logger.info("Đã lên lịch công việc '%s' (%s): %s; lần chạy kế tiếp: %s",
                    job.name, job.id, trigger.describe(), _format_datetime(job.next_run))
        return job
```

**Thay thế công việc cùng `id`.** Khi `job_id` đã tồn tại, `add_job()` tạo một đối tượng `Job` MỚI và đặt đè lên chỗ
cũ. Đây là cách `ScheduledTaskManager` áp dụng thiết lập mới mỗi khi Admin bấm "Lưu thiết lập". Điều cần biết: các số
đếm (`run_count`, `_running`...) bắt đầu lại từ 0, còn `last_run`, `last_status`, `last_error` được nạp lại từ tệp
trạng thái. Nếu đúng lúc đó `Job` cũ đang chạy dở thì lượt ấy vẫn chạy nốt trên đối tượng cũ: kết quả của nó được
ghi xuống tệp nhưng không hiện trên đối tượng mới, và `Job` mới coi như "không có lượt nào đang chạy".

`self._store` luôn khác `None` (kể cả khi không có tệp, kho vẫn hoạt động trong RAM), nên điều kiện
`persist and self._store is not None` thực tế chỉ phụ thuộc vào `persist`.

### Dòng 524–548 — Bốn hàm rút gọn: `add_daily_job()`, `add_weekly_job()`, `add_monthly_job()`, `add_interval_job()`

```python
    # ◄ Cả bốn hàm chỉ dựng Trigger tương ứng rồi chuyển tiếp cho `add_job()`.
    # ◄ `**options` gom mọi tham số theo tên còn lại (job_id, catch_up, max_retries...) để chuyển nguyên vẹn.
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
```

Các hàm này dành cho công việc cố định viết thẳng trong mã, ví dụ trong một trang giao diện:
`self.context.scheduler.add_daily_job(self.export_report, "07:30", job_id="report.daily_export")` (xem ví dụ trong
docstring của `src/core/context.py`). Tác vụ cần cho Admin bật/tắt thì đi qua `ScheduledTaskManager` ở tệp kế tiếp.

### Dòng 550–574 — `remove_job()` và `reschedule_job()`

```python
    # ---------------------------------------------------------- quản lý job
    def remove_job(self, job_id: str) -> bool:
        """Gỡ công việc khỏi lịch. Lượt đang chạy (nếu có) vẫn chạy nốt."""
        with self._cond:
            job = self._jobs.pop(job_id, None)          # ◄ lấy ra và xóa khỏi danh sách; không có thì được None
            if job is not None:
                job.enabled = False                     # ◄ để lượt đang chạy dở (nếu có) không tự hẹn thử lại khi lỗi
                self._cond.notify_all()                 # ◄ luồng lập lịch tính lại mốc chờ
        if job is not None:
            logger.info("Đã gỡ công việc tự động '%s' (%s)", job.name, job.id)
        return job is not None                          # ◄ True nếu thật sự có công việc để gỡ

    def reschedule_job(self, job_id: str, trigger: Trigger) -> Job:
        """Đổi lịch chạy của công việc (tính lại từ thời điểm hiện tại, không chạy bù)."""
        if not isinstance(trigger, Trigger):
            raise TypeError("trigger phải là một Trigger")
        with self._cond:
            job = self._require(job_id)                 # ◄ không có công việc đó thì ném `KeyError`
            job.trigger = trigger
            job._retry_at = None  # pylint: disable=protected-access    # ◄ hủy lượt thử lại đang chờ của lịch cũ
            self._plan_from_now(job)                    # ◄ tính lại `next_run` theo lịch mới, kể từ bây giờ
            self._cond.notify_all()
        logger.info("Đã đổi lịch công việc '%s': %s; lần chạy kế tiếp: %s",
                    job.name, trigger.describe(), _format_datetime(job.next_run))
        return job
```

Các dòng `logger.info(...)` nằm NGOÀI khối `with`: ghi log có thể chậm (ghi đĩa), không nên giữ khóa trong lúc đó.
Ghi chú `# pylint: disable=protected-access` chỉ để công cụ kiểm tra mã không cảnh báo việc đụng vào trường có gạch dưới.

### Dòng 576–604 — `pause_job()`, `resume_job()`, `run_job_now()`, `get_job()`, `get_jobs()`

```python
    def pause_job(self, job_id: str) -> None:
        """Tạm dừng công việc (vẫn giữ trong danh sách)."""
        with self._cond:
            self._require(job_id).enabled = False       # ◄ vòng lặp bỏ qua công việc có `enabled=False`
            self._cond.notify_all()

    def resume_job(self, job_id: str) -> None:
        """Chạy lại công việc đã tạm dừng; lịch được tính lại từ thời điểm hiện tại."""
        with self._cond:
            job = self._require(job_id)
            job.enabled = True
            self._plan_from_now(job)                    # ◄ các lượt trôi qua trong lúc tạm dừng KHÔNG được chạy bù
            self._cond.notify_all()

    def run_job_now(self, job_id: str) -> bool:
        """Chạy công việc ngay lập tức, không ảnh hưởng lịch. Trả False nếu đang chạy dở."""
        with self._cond:
            job = self._require(job_id)
        return self._start(job, self._clock())          # ◄ "giờ danh nghĩa" của lượt chạy tay chính là lúc bấm

    def get_job(self, job_id: str) -> Optional[Job]:
        """Lấy công việc theo định danh (None nếu không có)."""
        with self._cond:
            return self._jobs.get(job_id)               # ◄ trả chính đối tượng đang dùng (không phải bản sao): chỉ nên đọc

    def get_jobs(self) -> List[Job]:
        """Danh sách công việc đang đăng ký."""
        with self._cond:
            return list(self._jobs.values())            # ◄ chép ra danh sách mới để nơi gọi duyệt mà không cần giữ khóa
```

`run_job_now()` không xét `enabled`, nên nút "Chạy ngay" ở trang "Lập lịch" chạy được cả tác vụ đang tắt. `next_run`
không đổi, nhưng lượt chạy tay vẫn được ghi vào tệp trạng thái như một lần chạy (`last_run`), nên nó được tính khi
xét chạy bù ở lần mở phần mềm sau. Trong phần mềm hiện nay `pause_job()`, `resume_job()`, `reschedule_job()` chưa có
nơi gọi (chỉ bộ test dùng): `ScheduledTaskManager` đổi thiết lập bằng cách gọi lại `add_job()`.

### Dòng 606–637 — `describe_jobs()` và quản lý listener

```python
    def describe_jobs(self) -> List[Dict[str, Any]]:
        """Thông tin tóm tắt của các công việc (để hiển thị lên giao diện)."""
        with self._cond:
            # ◄ Chụp trạng thái mọi công việc trong MỘT lần giữ khóa nên các con số khớp nhau.
            return [{
                "id": job.id,
                "name": job.name,
                "schedule": job.trigger.describe(),     # ◄ câu mô tả lịch, ví dụ "hằng ngày lúc 07:30:00"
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
            if listener not in self._listeners:         # ◄ đăng ký trùng thì bỏ qua
                self._listeners.append(listener)

    def remove_listener(self, listener: Callable[[JobEvent], None]) -> None:
        """Gỡ listener đã đăng ký."""
        with self._cond:
            if listener in self._listeners:
                self._listeners.remove(listener)
```

Phần mềm đăng ký hai listener. `App._on_scheduler_event` trong `src/main.py` thêm một thông báo vào chuông ở thanh
trên cùng khi công việc lỗi (`error`) hoặc lỡ giờ (`missed`); kho thông báo `NotificationCenter`
(`src/services/notification_service.py`) có khóa riêng nên gọi được từ luồng nền. `ScheduledTaskManager._on_job_event`
(đăng ký ở `tasks.py` dòng 274) báo cho trang "Lập lịch" làm mới. Listener có thể được gọi từ luồng lập lịch (sự kiện
`missed`, `skipped`), từ luồng công việc (`executed`, `error`), hoặc từ luồng giao diện (công việc `run_on_ui`, hay khi
bấm "Chạy ngay" lúc tác vụ đang chạy dở).

### Dòng 639–655 — Hàm phụ: `_require()`, `_with_jitter()`, `_plan_from_now()`

```python
    # --------------------------------------------------------------- nội bộ
    def _require(self, job_id: str) -> Job:
        job = self._jobs.get(job_id)
        if job is None:
            raise KeyError(f"Không có công việc '{job_id}'")
        return job

    def _with_jitter(self, job: Job, moment: Optional[datetime]) -> Optional[datetime]:
        if moment is None or job.jitter_seconds <= 0:
            return moment                               # ◄ không có giờ chạy, hoặc công việc không dùng jitter: giữ nguyên
        # ◄ Cộng thêm một số giây ngẫu nhiên trong khoảng 0..jitter_seconds (số thực, phân bố đều).
        return moment + timedelta(seconds=random.uniform(0.0, job.jitter_seconds))

    def _plan_from_now(self, job: Job) -> None:
        """Tính lần chạy kế tiếp kể từ bây giờ (không xét lỡ lịch)."""
        nominal = job.trigger.next_after(self._clock())
        job._next_nominal = nominal  # pylint: disable=protected-access    # ◄ giờ danh nghĩa, dùng để ghi log và lưu trạng thái
        job.next_run = self._with_jitter(job, nominal)                     # ◄ giờ chạy thật mà vòng lặp sẽ so với đồng hồ
```

**Jitter để làm gì.** Phần mềm này cài trên nhiều máy cùng trỏ vào một máy chủ SQL Server. Nếu mọi máy cùng dọn phiên
đúng 02:00:00 thì máy chủ nhận hàng loạt lệnh trong cùng một giây. Với `jitter_seconds=300`, mỗi máy chạy lệch ngẫu
nhiên trong 5 phút sau 02:00. Jitter luôn là số dương nên công việc không bao giờ chạy SỚM hơn giờ danh nghĩa. Cả ba
hàm này đều giả định nơi gọi đang giữ `self._cond`.

### Dòng 657–682 — `_plan_first_run()` phần 1: nạp trạng thái cũ, xác định mốc so sánh

```python
    def _plan_first_run(self, job: Job, allow_catch_up: bool = True) -> None:
        """Tính lần chạy đầu tiên khi đăng ký, có xét chạy bù dựa trên trạng thái đã lưu."""
        now = self._clock()
        state = self._store.get(job.id) if job.persist else {}     # ◄ trạng thái đã lưu của `id` này (rỗng nếu không ghi nhớ)
        last_run = _parse_datetime(state.get("last_run"))          # ◄ lần chạy gần nhất (kể cả chạy tay, kể cả lượt lỗi)
        last_scheduled = _parse_datetime(state.get("last_scheduled"))   # ◄ giờ danh nghĩa của lần chạy đó
        registered_at = _parse_datetime(state.get("registered_at"))     # ◄ lúc công việc được thấy lần đầu
        job.last_run = last_run                                    # ◄ khôi phục để giao diện hiện "lần chạy gần nhất" ngay khi mở
        if isinstance(state.get("last_status"), str):
            job.last_status = state["last_status"]
        if isinstance(state.get("last_error"), str):
            job.last_error = state["last_error"]

        # ◄ `baseline` = mốc muộn nhất trong ba mốc đã biết: "tính tới lúc này, công việc đã được lo xong".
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
```

Hàm được gọi từ `add_job()` trong lúc đang giữ `self._cond`. Ý tưởng: muốn biết có lượt nào bị lỡ khi phần mềm đóng
thì phải có một mốc "đã xong tới đây". Mốc đó là `baseline`. Công việc mới toanh chưa có mốc nào, nên phần mềm ghi
`registered_at` rồi KHÔNG chạy bù. Nhờ vậy cài phần mềm lúc 9 giờ sáng không làm tác vụ hẹn 2 giờ sáng chạy ngay.

**Mốc `baseline` chỉ dịch chuyển ở hai chỗ**: lần đầu thấy công việc (dòng 675), và sau mỗi lượt chạy (cuối
`_execute()` ghi `last_run`, `last_scheduled`). Nhánh `allow_catch_up=False` không ghi mốc mới. Hệ quả: sau khi Admin
bật một tác vụ hoặc đổi giờ của nó, nếu phần mềm được mở lại TRƯỚC lượt chạy đầu tiên theo lịch mới, lần đăng ký lúc
khởi động (có xét chạy bù) sẽ so lịch mới với mốc cũ. Ví dụ tác vụ hằng ngày 07:30 đang tắt và chưa chạy lần nào, Admin
bật lúc 10:00, phần mềm khởi động lại lúc 14:00 cùng ngày: mốc 07:30 hôm nay muộn hơn `registered_at` cũ, nên tác vụ
chạy bù lúc 14:00:15 dù lúc 07:30 nó còn đang tắt.

### Dòng 684–710 — `_plan_first_run()` phần 2: quyết định chạy bù hay hẹn lượt kế

```python
        if isinstance(job.trigger, IntervalTrigger):
            # ◄ Lịch chu kỳ: lần chạy trước + một chu kỳ đã trôi qua trong lúc phần mềm đóng → chạy bù sau ít giây.
            if last_run is not None and last_run + job.trigger.interval <= now and job.catch_up:
                # ◄ Giờ danh nghĩa của lượt bù là mốc lẽ ra phải chạy.
                job._next_nominal = last_run + job.trigger.interval  # pylint: disable=protected-access
                job.next_run = now + self._catch_up_delay          # ◄ chạy sau 15 giây, nhường máy cho việc mở phần mềm
                return
            # ◄ Chưa tới hạn: giữ đúng nhịp cũ (lần chạy trước + chu kỳ) thay vì đếm lại từ đầu sau mỗi lần mở phần mềm.
            if last_run is not None and last_run + job.trigger.interval > now:
                nominal = last_run + job.trigger.interval
            else:
                nominal = job.trigger.next_after(now)              # ◄ chưa chạy lần nào, hoặc không chạy bù: bây giờ + chu kỳ
            job._next_nominal = nominal  # pylint: disable=protected-access
            job.next_run = self._with_jitter(job, nominal)
            return

        if job.catch_up and baseline is not None:
            previous = job.trigger.previous_at_or_before(now)      # ◄ lượt theo lịch gần nhất tính tới bây giờ
            # ◄ Còn trong hạn chạy bù không? Không đặt `misfire_grace` thì trễ bao lâu cũng bù.
            within_grace = (job.misfire_grace is None
                            or (previous is not None and now - previous <= job.misfire_grace))
            # ◄ Lượt đó nằm SAU mốc đã xong → nó đã bị lỡ trong lúc phần mềm không chạy.
            if previous is not None and previous > baseline and within_grace:
                logger.info("Công việc '%s' đã lỡ lịch %s khi ứng dụng không chạy -> sẽ chạy bù",
                            job.name, _format_datetime(previous))
                job._next_nominal = previous  # pylint: disable=protected-access
                job.next_run = now + self._catch_up_delay
                return

        # ◄ Không có gì phải bù: hẹn lượt kế tiếp theo lịch như bình thường.
        nominal = job.trigger.next_after(now)
        job._next_nominal = nominal  # pylint: disable=protected-access
        job.next_run = self._with_jitter(job, nominal)
```

Tóm tắt các nhánh của `_plan_first_run()`:

| Tình huống lúc đăng ký | Kết quả |
|---|---|
| Chưa có gì trong tệp trạng thái (lần đầu thấy `job_id`) | Ghi `registered_at`, hẹn lượt kế theo lịch, không chạy bù |
| `skip_initial_catch_up=True` (người dùng vừa đổi lịch) | Hẹn lượt kế tính từ bây giờ |
| Lịch chu kỳ, `last_run` + chu kỳ đã qua, `catch_up=True` | Chạy bù sau `catch_up_delay` (15 giây) |
| Lịch chu kỳ, `last_run` + chu kỳ còn ở tương lai | Hẹn đúng `last_run` + chu kỳ |
| Lịch theo ngày giờ, có lượt nằm sau `baseline`, còn trong `misfire_grace` | Chạy bù sau 15 giây, giờ danh nghĩa = lượt đã lỡ |
| Các trường hợp còn lại | Hẹn lượt kế theo lịch |

Ví dụ: tác vụ dọn log hằng ngày 00:30. Lần chạy gần nhất là 24/12 lúc 00:30. Máy tắt từ chiều 24/12, mở lại 25/12 lúc
08:00. Khi đó `previous` = 25/12 00:30, `baseline` = 24/12 00:30, nên tác vụ chạy bù lúc 08:00:15 với
`scheduled_for` = 25/12 00:30. Chạy xong, `last_run` = 25/12 08:00:15; nếu mở lại phần mềm lúc 10:00 cùng ngày thì
`previous` (00:30) không còn lớn hơn `baseline` nên không bù lần nữa. Dù máy tắt cả tuần, tác vụ cũng chỉ bù một lượt.

Hai điều nên nhớ. Một: dòng log "đã lỡ lịch ... sẽ chạy bù" được ghi cả khi công việc đang tắt (`enabled=False`); lúc
đó `next_run` có được đặt nhưng vòng lặp bỏ qua công việc tắt, nên thực tế không có gì chạy. Hai: phép tính tin vào
đồng hồ máy. Nếu `last_run` trong tệp nằm ở tương lai (đồng hồ từng bị đặt sai), lịch chu kỳ sẽ hẹn tới tận
`last_run` + chu kỳ, còn lịch theo ngày giờ không chạy bù cho tới khi đồng hồ vượt qua mốc đó.

### Dòng 712–750 — `_run()`: vòng lặp của luồng lập lịch

```python
    def _run(self) -> None:
        """Vòng lặp của luồng lập lịch."""
        while True:
            # ◄ Các lượt tới hạn trong vòng này: (công việc, giờ danh nghĩa, độ trễ, có phải lượt thử lại không).
            due: List[Tuple[Job, datetime, timedelta, bool]] = []
            with self._cond:
                if self._stopping:
                    return                                  # ◄ `shutdown()` đã bật cờ: kết thúc luồng
                now = self._clock()                         # ◄ đọc đồng hồ MỘT lần cho cả vòng
                nearest: Optional[datetime] = None          # ◄ mốc gần nhất mà luồng phải thức dậy
                for job in self._jobs.values():
                    if not job.enabled:
                        continue                            # ◄ công việc đang tắt: không xét, không tính vào `nearest`
                    # pylint: disable=protected-access
                    if job.next_run is not None and job.next_run <= now:        # ◄ lượt chính đã tới hạn
                        scheduled_for = job._next_nominal or job.next_run       # ◄ giờ danh nghĩa của lượt này
                        due.append((job, scheduled_for, now - job.next_run, False))   # ◄ độ trễ = bây giờ − giờ chạy thật
                        # Lượt chính tới hạn thì bỏ lượt thử lại còn treo của lượt trước
                        job._retry_at = None
                        job._retries_used = 0
                        # ◄ Tính NGAY lượt kế tiếp, kể từ `now`: dù đã lỡ bao nhiêu lượt cũng chỉ một lượt được đưa vào `due`.
                        nominal = job.trigger.next_after(now)
                        job._next_nominal = nominal
                        job.next_run = self._with_jitter(job, nominal)
                    elif job._retry_at is not None and job._retry_at <= now:    # ◄ chưa tới lượt chính nhưng tới giờ thử lại
                        scheduled_for = job._retry_scheduled_for or job._retry_at
                        job._retry_at = None                # ◄ lượt thử lại chỉ bắn một lần
                        due.append((job, scheduled_for, timedelta(0), True))    # ◄ lượt thử lại không bị xét "trễ"
                    # ◄ Tìm mốc sớm nhất trong các giờ chạy và giờ thử lại còn ở tương lai.
                    for candidate in (job.next_run, job._retry_at):
                        if candidate is not None and (nearest is None or candidate < nearest):
                            nearest = candidate
                if not due:
                    if nearest is None:
                        self._cond.wait()           # Không có việc: ngủ tới khi có thay đổi
                    else:
                        delay = (nearest - now).total_seconds()     # ◄ còn bao nhiêu giây nữa tới mốc gần nhất
                        # ◄ Ngủ tới mốc đó nhưng không quá `_max_wait` (30 giây) và không ít hơn 10 mili giây.
                        self._cond.wait(min(self._max_wait, max(0.01, delay)))
                    continue                                # ◄ tỉnh dậy vì lý do gì cũng xét lại từ đầu với đồng hồ mới

            # ◄ Tới đây đã RA KHỎI khối `with`, tức đã nhả khóa: việc khởi động các lượt chạy không giữ khóa.
            for job, scheduled_for, lateness, is_retry in due:
                self._fire(job, scheduled_for, lateness, is_retry)
```

**Một vòng lặp gồm bốn bước.** (1) Lấy khóa, thấy cờ dừng thì thoát. (2) Đọc đồng hồ, duyệt các công việc đang bật;
việc nào tới hạn thì ghi vào `due` và tính luôn lượt kế tiếp. (3) Không có gì tới hạn thì ngủ tới mốc gần nhất rồi
quay lại bước 1. (4) Có việc tới hạn thì nhả khóa rồi mới gọi `_fire()` cho từng lượt.

**Ngủ bằng `wait()` chứ không `sleep()`.** `self._cond.wait(t)` nhả khóa trong lúc ngủ, nên các luồng khác vẫn gọi
được `add_job()`, `get_job()`... Luồng tỉnh dậy khi hết `t` giây hoặc khi luồng khác gọi `notify_all()` (thêm việc,
đổi lịch, một lượt chạy vừa xong, dừng phần mềm). Tỉnh dậy xong, mã không giả định điều gì mà `continue` để tính lại
tất cả: đây là cách viết an toàn với biến điều kiện.

**Máy ngủ và đổi giờ.** Thời gian chờ của `wait()` đếm bằng đồng hồ đơn điệu, còn giờ hẹn được so với đồng hồ treo
tường (`datetime.now()`). Hai đồng hồ lệch nhau khi máy vào chế độ ngủ hoặc khi giờ hệ thống bị chỉnh. Nếu luồng ngủ
một mạch tới giờ hẹn thì có thể dậy trễ nhiều giờ. Vì vậy mỗi giấc ngủ dài tối đa `max_wait_seconds` (30 giây): dậy,
đọc lại đồng hồ treo tường, so lại.

| Tình huống | Điều xảy ra |
|---|---|
| Máy ngủ qua giờ hẹn rồi thức dậy | Trong khoảng 30 giây sau khi thức, vòng lặp thấy `next_run <= now` với độ trễ lớn; `_fire()` chạy bù một lần, hoặc bỏ qua nếu `catch_up=False` hay trễ quá `misfire_grace` |
| Đồng hồ bị chỉnh TỚI, nhảy qua giờ hẹn | Giống máy ngủ |
| Đồng hồ bị chỉnh LÙI | Không lượt nào chạy lại, vì `next_run` đã được dời sang lượt kế ngay khi lượt trước tới hạn. Công việc chờ tới khi đồng hồ chạm `next_run`; lịch chu kỳ vì thế bị dãn thêm đúng khoảng đã lùi |
| Lỡ nhiều lượt liên tiếp (máy ngủ cả cuối tuần) | `next_after(now)` tính từ hiện tại nên chỉ MỘT lượt được xét |
| Phần mềm đóng qua giờ hẹn | Không thuộc vòng lặp này; `_plan_first_run()` xử lý ở lần mở sau |

**Lượt kế tiếp được tính trước khi lượt hiện tại chạy** (dòng 731–733). Nhờ đó lịch không phụ thuộc việc công việc
chạy nhanh hay chậm. Nếu công việc chạy lâu hơn cả chu kỳ, lượt sau tới hạn trong lúc lượt trước chưa xong và bị
`_start()` bỏ qua.

### Dòng 752–766 — `_fire()`: lượt bị trễ thì chạy bù hay bỏ qua

```python
    def _fire(self, job: Job, scheduled_for: datetime, lateness: timedelta,
              is_retry: bool) -> None:
        """Quyết định chạy hay bỏ qua một lượt đã tới hạn."""
        if not is_retry and lateness > LATE_TOLERANCE:      # ◄ trễ quá 90 giây: coi là lỡ lịch (lượt thử lại được miễn xét)
            # ◄ Có đặt hạn chạy bù và đã trễ quá hạn đó.
            too_late = job.misfire_grace is not None and lateness > job.misfire_grace
            if not job.catch_up or too_late:
                logger.warning("Bỏ qua công việc '%s': lỡ lịch %s (trễ %s)",
                               job.name, _format_datetime(scheduled_for), lateness)
                with self._cond:
                    job.last_status = "missed"              # ◄ chỉ lưu trong RAM, không ghi xuống tệp trạng thái
                self._emit(JobEvent(job.id, job.name, "missed", scheduled_for))   # ◄ báo listener để giao diện làm mới
                return
            logger.warning("Công việc '%s' trễ %s so với lịch %s -> chạy bù",
                           job.name, lateness, _format_datetime(scheduled_for))
        self._start(job, scheduled_for)                     # ◄ đúng giờ, hoặc trễ nhưng được phép chạy bù
```

Hàm này chạy trên luồng lập lịch và không giữ khóa (chỉ lấy khóa trong tích tắc để ghi `last_status`). Ví dụ với các
tác vụ dựng sẵn: "Kiểm tra kết nối cơ sở dữ liệu" khai báo `catch_up=False`, nên sau khi máy ngủ dậy lượt đã lỡ bị bỏ
qua và lượt kế cách thời điểm thức dậy đúng một chu kỳ. "Dọn nhật ký cũ" để mặc định `catch_up=True`, nên chạy bù ngay.

### Dòng 768–806 — `_start()`: bắt đầu một lượt chạy, chống chạy chồng

```python
    def _start(self, job: Job, scheduled_for: datetime) -> bool:
        """Bắt đầu một lượt chạy trong luồng riêng (hoặc trên luồng giao diện)."""
        # pylint: disable=protected-access
        with self._cond:
            if self._stopping:
                return False                                # ◄ đang dừng phần mềm: không bắt đầu lượt mới nào
            if job._running > 0 and not job.allow_overlap:  # ◄ lượt trước chưa xong và không cho phép chạy chồng
                logger.warning("Bỏ qua lượt chạy của '%s': lượt trước chưa kết thúc", job.name)
                skipped = True
            else:
                job._running += 1                           # ◄ đếm lượt NGAY trong khóa, trước cả khi luồng công việc kịp chạy
                skipped = False
        if skipped:
            self._emit(JobEvent(job.id, job.name, "skipped", scheduled_for))   # ◄ gọi listener sau khi đã nhả khóa
            return False

        if job.run_on_ui and self._ui_post is not None:
            try:
                # ◄ Xếp lời gọi `_execute(job, scheduled_for)` vào hàng đợi của luồng giao diện rồi trở về ngay.
                posted = self._ui_post(self._execute, job, scheduled_for)
            except Exception:  # pylint: disable=broad-except
                logger.exception("Không chuyển được công việc '%s' về luồng giao diện", job.name)
                posted = False
            if posted is False:                             # ◄ hàng đợi giao diện đã dừng (phần mềm đang đóng)
                with self._cond:
                    job._running -= 1                       # ◄ trả lại số đếm vì lượt này sẽ không bao giờ chạy
                    self._cond.notify_all()
                return False
            return True

        try:
            # ◄ Mỗi lượt chạy một luồng daemon riêng, tên "job-<id>" để dễ nhận ra trong log và trình gỡ lỗi.
            threading.Thread(target=self._execute, args=(job, scheduled_for),
                             name=f"job-{job.id}", daemon=True).start()
        except RuntimeError:                                # ◄ hệ điều hành không cấp thêm được luồng
            logger.exception("Không tạo được luồng cho công việc '%s'", job.name)
            with self._cond:
                job._running -= 1
                self._cond.notify_all()
            return False
        return True
```

**Chống chạy chồng.** Việc kiểm tra "đang chạy chưa" và việc tăng `_running` nằm trong cùng một lần giữ khóa, nên hai
luồng (luồng lập lịch và luồng giao diện bấm "Chạy ngay") không thể cùng lọt qua. Quy tắc bất biến: mỗi lần
`_running += 1` phải có đúng một lần `_running -= 1`, hoặc ở các nhánh lỗi trong hàm này, hoặc ở cuối `_execute()`.
Lượt bị bỏ qua chỉ phát sự kiện `skipped` và ghi một dòng cảnh báo; `last_status` không đổi.

**Hàng đợi của luồng giao diện.** `self._ui_post` trong phần mềm là `UiDispatcher.post` (`src/core/ui_dispatcher.py`):
nó đặt lời gọi vào một `queue.SimpleQueue` (hàng đợi an toàn với nhiều luồng) và trả `True`; luồng giao diện lấy ra
chạy ở nhịp `after` kế tiếp. Dispatcher đã dừng thì trả `False`. Với công việc `run_on_ui`, `_execute()` và cả hàm
công việc chạy trên luồng giao diện, nên được chạm vào widget nhưng phải ngắn để không làm đơ cửa sổ. Nếu không có
`ui_post` (bộ lập lịch chạy độc lập), công việc `run_on_ui` rơi xuống nhánh dưới và chạy trong luồng nền như thường.

### Dòng 808–845 — `_execute()` phần 1: chạy hàm, ghi kết quả, hẹn thử lại

```python
    def _execute(self, job: Job, scheduled_for: datetime) -> None:
        """Chạy hàm công việc, ghi nhận kết quả và lên lịch thử lại nếu cần."""
        # pylint: disable=protected-access
        started = self._clock()                             # ◄ giờ bắt đầu theo đồng hồ treo tường (để hiển thị và lưu)
        begin = time.perf_counter()                         # ◄ đồng hồ đo thời lượng, độ chính xác cao, không đổi khi chỉnh giờ
        error: Optional[BaseException] = None
        logger.info("Bắt đầu công việc tự động '%s' (lịch: %s)",
                    job.name, _format_datetime(scheduled_for))
        try:
            job.func(*job.args, **job.kwargs)               # ◄ GỌI HÀM CÔNG VIỆC; lúc này không giữ khóa nào
        except Exception as exc:  # pylint: disable=broad-except
            error = exc                                     # ◄ giữ lại lỗi; lịch vẫn tiếp tục
            logger.exception("Công việc tự động '%s' gặp lỗi", job.name)   # ◄ ghi cả traceback vào log
        duration = time.perf_counter() - begin

        with self._cond:
            job.run_count += 1
            job.last_run = started
            job.last_duration = duration
            if error is None:
                job.last_status = "ok"
                job.last_error = None
                job.consecutive_errors = 0
                job._retries_used = 0                       # ◄ thành công: xóa số lần đã thử lại
            else:
                job.last_status = "error"
                job.last_error = f"{type(error).__name__}: {error}"[:500]   # ◄ ví dụ "ConnectionError: Không kết nối được..."
                job.error_count += 1
                job.consecutive_errors += 1
                still_registered = self._jobs.get(job.id) is job            # ◄ Job này còn là bản đang đăng ký (chưa bị gỡ/thay)?
                # ◄ Chỉ hẹn thử lại khi: còn đăng ký, đang bật, phần mềm không dừng, và chưa dùng hết số lần thử.
                if (still_registered and job.enabled and not self._stopping
                        and job._retries_used < job.max_retries):
                    job._retries_used += 1
                    job._retry_scheduled_for = scheduled_for                # ◄ lượt thử lại mang giờ danh nghĩa của lượt gốc
                    # ◄ Giờ thử lại = lúc lượt lỗi kết thúc + khoảng chờ.
                    job._retry_at = self._clock() + timedelta(seconds=job.retry_delay_seconds)
                    logger.info("Sẽ thử lại công việc '%s' lần %d/%d lúc %s", job.name,
                                job._retries_used, job.max_retries,
                                _format_datetime(job._retry_at))
```

Hàm này chạy trên luồng công việc `job-<id>`, hoặc trên luồng giao diện với công việc `run_on_ui`. Phần gọi hàm công
việc nằm ngoài mọi khóa, nên một tác vụ chạy vài phút không cản trở các tác vụ khác hay giao diện.

**Thử lại.** `_execute()` chỉ ghi giờ thử lại vào `job._retry_at`; lệnh `notify_all()` ở cuối hàm đánh thức luồng lập
lịch để nó tính lại mốc ngủ, rồi nhánh `elif` trong `_run()` (dòng 734) bắn lượt thử lại khi tới giờ. Ví dụ tác vụ
"Dọn phiên đăng nhập hết hạn" khai báo `max_retries=1`, `retry_delay_seconds=600`: lượt 02:03 lỗi vì mất mạng thì 02:13
thử lại một lần; vẫn lỗi thì chờ tới lượt hôm sau. Giờ thử lại chỉ nằm trong RAM: tắt phần mềm trước 02:13 là mất lượt
thử lại. Và vì lượt lỗi vẫn được ghi là "đã chạy" (`last_run`), lần mở sau cũng không chạy bù cho nó.

### Dòng 847–864 — `_execute()` phần 2: lưu trạng thái, báo listener, đánh dấu xong

```python
        if error is None:
            logger.info("Hoàn tất công việc tự động '%s' sau %.2f giây", job.name, duration)
        try:
            if job.persist:
                # ◄ Ghi xuống tệp trạng thái: đây là dữ liệu để lần mở phần mềm sau biết lượt nào đã chạy.
                self._store.update(
                    job.id,
                    last_run=_format_datetime(started),
                    last_scheduled=_format_datetime(scheduled_for),
                    last_status=job.last_status,
                    last_error=job.last_error,
                )
            # ◄ Báo cho listener: "executed" nếu không lỗi, "error" nếu hàm ném ngoại lệ.
            self._emit(JobEvent(job.id, job.name, "executed" if error is None else "error",
                                scheduled_for, started, duration, error))
        finally:
            # Chỉ coi là "xong" sau khi đã ghi trạng thái: shutdown(wait=True) chờ tới đúng điểm này
            with self._cond:
                job._running -= 1                           # ◄ `finally`: luôn trả số đếm, kể cả khi bước ghi tệp hay listener có lỗi
                self._cond.notify_all()                     # ◄ đánh thức luồng lập lịch và cả `shutdown()` đang chờ
```

**Vì sao thứ tự này quan trọng.** `_running` chỉ giảm SAU khi trạng thái đã nằm trên đĩa. Nếu giảm trước,
`shutdown(wait=True)` có thể thấy "không còn việc nào chạy" rồi cho phần mềm thoát khi tệp chưa kịp ghi, và lần mở sau
lượt vừa chạy sẽ bị chạy bù lần nữa.

### Dòng 866–873 — `_emit()`: gọi các listener

```python
    def _emit(self, event: JobEvent) -> None:
        with self._cond:
            listeners = list(self._listeners)               # ◄ chép danh sách trong khóa...
        for listener in listeners:                          # ◄ ...rồi gọi từng hàm khi đã NHẢ khóa
            try:
                listener(event)
            except Exception:  # pylint: disable=broad-except
                logger.exception("Listener của bộ lập lịch gặp lỗi")   # ◄ một listener lỗi không ảnh hưởng listener khác
```

Chép danh sách rồi mới gọi là mẫu quen thuộc: listener có thể tự gỡ mình hoặc gọi ngược vào bộ lập lịch mà không gây
khóa chết, và danh sách không bị đổi giữa lúc đang duyệt.

**Tóm tắt luồng chạy**

- `App.__init__()` trong `src/main.py` tạo `JobScheduler(...)`; `_StateStore._load()` đọc `scheduler_state.json`.
- `register_builtin_tasks()` → `ScheduledTaskManager.register()` → `add_job()` → `_plan_first_run()` tính `next_run`
  (hoặc hẹn chạy bù sau 15 giây).
- `scheduler.start()` tạo luồng `AppScheduler` chạy `_run()`.
- Mỗi vòng `_run()`: lấy khóa → tìm lượt tới hạn và tính luôn lượt kế → nhả khóa → `_fire()` → `_start()` → luồng
  `job-<id>` (hoặc hàng đợi giao diện) → `_execute()`.
- `_execute()`: gọi hàm → cập nhật số liệu, hẹn thử lại nếu lỗi → `_StateStore.update()` → `_emit()` → giảm `_running`
  và `notify_all()`.
- Khi thoát: `App.destroy()` → `shutdown(wait=True, timeout=2.0)` → luồng lập lịch thoát, chờ việc đang chạy tối đa 2 giây.

**Lưu ý khi sửa tệp này**

- Không gọi hàm công việc, listener hay ghi log dài trong lúc giữ `self._cond`. Ngược lại, mọi chỗ đọc/ghi `self._jobs`
  và các trường của `Job` phải nằm trong khóa.
- Thân `_run()` không có `try/except`. Các Trigger có sẵn không ném lỗi trong `next_after()`, nhưng nếu viết Trigger
  mới mà hàm đó ném ngoại lệ thì luồng lập lịch chết lặng lẽ và không có gì khởi động lại nó.
- `_execute()` bắt `Exception`, không bắt `BaseException`. Hàm công việc gọi `sys.exit()` sẽ làm `_running` không bao
  giờ giảm, và công việc đó bị coi là "đang chạy" cho tới khi tắt phần mềm.
- Đừng đổi tên các khóa `last_run`, `last_scheduled`, `registered_at` trong tệp trạng thái: máy đã cài sẽ mất mốc so
  sánh và phép tính chạy bù sai ở lần mở đầu tiên sau khi cập nhật.
- Mọi `datetime` trong tệp là giờ địa phương không múi giờ. Trộn với `datetime` có múi giờ sẽ ném `TypeError` ngay
  trong vòng lặp.

---

## `src/schedule_work/tasks.py`

**Vai trò.** Tệp này đặt thêm một tầng lên trên `JobScheduler` để tác vụ tự động trở thành thứ Admin điều khiển được
từ giao diện: bật/tắt, đổi giờ, nhập tham số, bấm chạy thử. `src/main.py` tạo một `ScheduledTaskManager` (gắn với bộ
lập lịch chung và tệp `%APPDATA%\<APP_FOLDER_DATA>\data\scheduled_tasks.json`) rồi đặt vào `AppContext.task_manager`.
`src/schedule_work/builtin_tasks.py` khai báo các `TaskDefinition` và đăng ký chúng; trang "Lập lịch"
(`SchedulePage` trong `src/gui/schedule_window.py`) gọi `statuses()`, `update()`, `run_now()`, `add_listener()`.
Tệp dựa vào `scheduler.py` và hàm ghi tệp an toàn `atomic_write()` của `src/utils/secure_session_store.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, hằng số | 1–64 | Hướng dẫn thêm tác vụ; danh sách kiểu lịch và nhãn tiếng Việt |
| `ScheduleError` | 67–68 | Lỗi "lịch hoặc tham số không hợp lệ", thông báo hiện được cho người dùng |
| `ScheduleSpec` | 71–169 | Lịch người dùng chọn: kiểm tra, đổi thành Trigger, mô tả, đọc/ghi JSON |
| `TaskParameter` | 172–182 | Một ô nhập tham số của tác vụ |
| `TaskRunContext` | 185–206 | Gói thông tin trao cho hàm tác vụ khi chạy |
| `TaskDefinition` | 209–235 | Mô tả một tác vụ do lập trình viên khai báo |
| `TaskStatus` | 238–255 | Ảnh chụp trạng thái để giao diện hiển thị |
| `ScheduledTaskManager.__init__()`, `set_app_context()` | 258–279 | Tạo trình quản lý |
| `_load()`, `_save()` | 281–301 | Đọc/ghi tệp thiết lập |
| `register()`, `unregister()`, `keys()`, `_require()` | 304–335 | Đăng ký và gỡ tác vụ |
| `_settings()` | 338–362 | Thiết lập hiện hành = đã lưu, thiếu thì lấy mặc định |
| `_apply()` | 364–382 | Đưa tác vụ vào `JobScheduler` |
| `update()`, `_validate_params()` | 384–435 | Đổi thiết lập từ giao diện |
| `_make_runner()`, `run_now()` | 438–465 | Hàm mà bộ lập lịch gọi khi tới giờ; chạy ngay |
| `status()`, `statuses()` | 468–497 | Trạng thái cho giao diện |
| `add_listener()`, `remove_listener()`, `_notify()`, `_on_job_event()` | 500–526 | Báo cho giao diện khi có thay đổi |

### Dòng 1–30 — Docstring đầu tệp: ba khái niệm và cách thêm tác vụ mới

```python
# ◄ Docstring của mô-đun: giới thiệu ba khái niệm chính và một ví dụ đăng ký tác vụ.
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
```

Docstring ghi tệp thiết lập là `data/scheduled_tasks.json`. Trong phần mềm thật, `src/main.py` lấy đường dẫn bằng
`data_path(FILE_PATH["SCHEDULED_TASKS"], for_write=True)` (`src/core/paths.py`), tức là thư mục `data` nằm trong
`%APPDATA%\<APP_FOLDER_DATA>`, không phải thư mục `data` của dự án.

Quan hệ giữa tệp này và `scheduler.py`: mỗi tác vụ có khóa `key` trở thành một `Job` có `id` là `"task." + key`.
`JobScheduler` lo chuyện "khi nào chạy"; tệp này lo chuyện "chạy cái gì, với tham số nào, người dùng đã bật chưa".

### Dòng 31–64 — Import và hằng số

```python
from __future__ import annotations

import json
import logging
import os
import threading                                # ◄ dùng `threading.RLock` để bảo vệ dữ liệu của trình quản lý
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

# ◄ Lấy các lớp Trigger và `parse_clock` từ bộ lập lịch. Viết `schedule_work...` (không có `src.`) vì thư mục `src`
# ◄ nằm sẵn trong đường dẫn tìm mô-đun khi phần mềm chạy.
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
from utils.secure_session_store import atomic_write     # ◄ ghi tệp kiểu "tệp tạm rồi đổi tên", không để lại tệp cụt

logger = logging.getLogger(__name__)

SCHEDULE_KINDS = ("daily", "weekly", "monthly", "interval")    # ◄ bốn kiểu lịch, cũng là thứ tự trong ô chọn trên giao diện
# ◄ Nhãn tiếng Việt của từng kiểu lịch, hiện trong ô chọn "Kiểu lịch".
KIND_LABELS = {
    "daily": "Hằng ngày",
    "weekly": "Hằng tuần",
    "monthly": "Hằng tháng",
    "interval": "Lặp theo chu kỳ",
}
WEEKDAY_LABELS = ("Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật")   # ◄ vị trí 0 = Thứ 2
MAX_INTERVAL_MINUTES = 30 * 24 * 60             # ◄ chu kỳ dài nhất cho phép: 43.200 phút = 30 ngày
```

`SCHEDULE_KINDS`, `KIND_LABELS`, `WEEKDAY_LABELS` được `src/gui/schedule_window.py` import để dựng ô chọn kiểu lịch và
bảy ô đánh dấu thứ trong tuần, nên giao diện và phần xử lý luôn dùng chung một danh sách.

### Dòng 67–79 — `ScheduleError` và các trường của `ScheduleSpec`

```python
# ◄ Lớp lỗi riêng, kế thừa `ValueError`. Giao diện bắt đúng loại này và hiện nguyên thông điệp cho người dùng.
class ScheduleError(ValueError):
    """Lịch hoặc tham số tác vụ không hợp lệ (thông báo hiển thị được cho người dùng)."""


# ◄ `frozen=True`: tạo xong không sửa được; muốn đổi phải tạo đối tượng mới. So sánh bằng `==` theo giá trị các trường.
@dataclass(frozen=True)
class ScheduleSpec:
    """Lịch chạy của một tác vụ, đúng với những gì người dùng chọn trên giao diện."""

    kind: str = "daily"                 # daily | weekly | monthly | interval
    time: str = "07:00"                 # HH:MM - dùng cho daily / weekly / monthly
    weekdays: Tuple[int, ...] = (0,)    # 0 = Thứ 2 ... 6 = Chủ nhật - dùng cho weekly
    day: int = 1                        # ngày trong tháng (1..31) - dùng cho monthly
    interval_minutes: int = 60          # dùng cho interval
```

Một `ScheduleSpec` luôn mang đủ năm trường dù kiểu lịch chỉ dùng một vài trường. Lý do: biểu mẫu trên trang "Lập
lịch" có đủ các ô và chỉ ẩn/hiện theo kiểu lịch; giữ lại giá trị của ô đang ẩn thì khi người dùng đổi kiểu lịch qua lại
không bị mất những gì đã nhập.

### Dòng 81–116 — `ScheduleSpec.normalized()`: kiểm tra và chuẩn hóa

```python
    def normalized(self) -> "ScheduleSpec":
        """Kiểm tra và chuẩn hóa (giờ về dạng HH:MM, thứ sắp xếp tăng dần). Ném ScheduleError nếu sai."""
        if self.kind not in SCHEDULE_KINDS:
            raise ScheduleError("Kiểu lịch không hợp lệ")
        try:
            clock = parse_clock(str(self.time))             # ◄ nhờ `parse_clock()` của scheduler.py kiểm tra giờ
        except ValueError as exc:
            raise ScheduleError("Giờ chạy phải có dạng HH:MM (ví dụ 07:30)") from exc

        weekdays: Tuple[int, ...] = ()
        try:
            weekdays = tuple(sorted({int(item) for item in self.weekdays}))   # ◄ đổi sang số, bỏ trùng (tập hợp), xếp tăng dần
        except (TypeError, ValueError) as exc:
            raise ScheduleError("Danh sách thứ trong tuần không hợp lệ") from exc
        if any(item < 0 or item > 6 for item in weekdays):
            raise ScheduleError("Thứ trong tuần phải từ Thứ 2 đến Chủ nhật")
        if self.kind == "weekly" and not weekdays:          # ◄ chỉ lịch hằng tuần mới bắt buộc chọn ít nhất một thứ
            raise ScheduleError("Hãy chọn ít nhất một thứ trong tuần")

        try:
            day = int(self.day)
            interval = int(self.interval_minutes)
        except (TypeError, ValueError) as exc:
            raise ScheduleError("Ngày trong tháng và chu kỳ phải là số nguyên") from exc
        if self.kind == "monthly" and not 1 <= day <= 31:   # ◄ chỉ báo lỗi ngày khi đang là lịch hằng tháng
            raise ScheduleError("Ngày trong tháng phải từ 1 đến 31")
        if self.kind == "interval" and not 1 <= interval <= MAX_INTERVAL_MINUTES:
            raise ScheduleError(f"Chu kỳ phải từ 1 đến {MAX_INTERVAL_MINUTES} phút")

        # ◄ Đối tượng "đóng băng" nên không sửa tại chỗ được: trả về một ScheduleSpec MỚI đã chuẩn hóa.
        return ScheduleSpec(
            kind=self.kind,
            time=clock.strftime("%H:%M"),                   # ◄ "7:5" thành "07:05"; phần giây (nếu có) bị bỏ
            weekdays=weekdays or (0,),                      # ◄ rỗng (với kiểu lịch khác weekly) thì đặt lại là Thứ 2
            day=min(max(day, 1), 31),                       # ◄ trường không dùng tới thì chỉ "kẹp" vào khoảng hợp lệ
            interval_minutes=min(max(interval, 1), MAX_INTERVAL_MINUTES),
        )
```

**Kiểm tra theo kiểu lịch.** Trường nào kiểu lịch đang chọn thật sự dùng thì sai là báo lỗi; trường không dùng thì chỉ
bị kẹp vào khoảng hợp lệ. Nhờ vậy một ô đang ẩn chứa giá trị cũ không chặn người dùng lưu. Riêng giờ chạy và phạm vi
0–6 của thứ trong tuần luôn được kiểm tra, kể cả với lịch chu kỳ.

Ví dụ: `ScheduleSpec(kind="weekly", time="7:5", weekdays=(4, 0, 4)).normalized()` cho
`ScheduleSpec(kind="weekly", time="07:05", weekdays=(0, 4), day=1, interval_minutes=60)`.

### Dòng 118–147 — `to_trigger()` và `describe()`

```python
    def to_trigger(self) -> Trigger:
        """Đổi sang Trigger của bộ lập lịch."""
        spec = self.normalized()                            # ◄ luôn chuẩn hóa trước; lịch sai thì ném `ScheduleError` tại đây
        if spec.kind == "weekly":
            return WeeklyTrigger(spec.weekdays, spec.time)  # ◄ truyền giờ dạng chuỗi "HH:MM"; `parse_clock()` tách lại
        if spec.kind == "monthly":
            return MonthlyTrigger(spec.day, spec.time)      # ◄ `clamp` mặc định True: tháng thiếu ngày thì chạy ngày cuối tháng
        if spec.kind == "interval":
            return IntervalTrigger(minutes=spec.interval_minutes)
        return DailyTrigger(spec.time)

    def describe(self) -> str:
        """Mô tả ngắn gọn bằng tiếng Việt để hiển thị trong bảng."""
        try:
            spec = self.normalized()
        except ScheduleError:
            return "Lịch không hợp lệ"                      # ◄ hàm hiển thị không được ném lỗi làm hỏng cả bảng
        if spec.kind == "weekly":
            days = ", ".join(WEEKDAY_LABELS[index] for index in spec.weekdays)
            return f"{days} lúc {spec.time}"                # ◄ ví dụ "Thứ 2, Thứ 6 lúc 07:05"
        if spec.kind == "monthly":
            return f"Ngày {spec.day} hằng tháng lúc {spec.time}"
        if spec.kind == "interval":
            minutes = spec.interval_minutes
            if minutes % 1440 == 0:                         # ◄ chia hết cho 1440 phút: nói theo ngày
                return f"Mỗi {minutes // 1440} ngày"
            if minutes % 60 == 0:                           # ◄ chia hết cho 60: nói theo giờ
                return f"Mỗi {minutes // 60} giờ"
            return f"Mỗi {minutes} phút"
        return f"Hằng ngày lúc {spec.time}"
```

`to_trigger()` là cây cầu duy nhất giữa "lịch người dùng chọn" và "quy tắc tính giờ" của `scheduler.py`; nó được gọi
trong `_apply()`. Chuỗi do `describe()` trả về hiện ở cột "Lịch chạy" của bảng trên trang "Lập lịch".

### Dòng 149–169 — `to_dict()` và `from_dict()`: ghi và đọc JSON

```python
    def to_dict(self) -> Dict[str, Any]:
        """Dạng lưu xuống tệp JSON."""
        # ◄ JSON không có kiểu tuple nên `weekdays` được đổi sang list.
        return {"kind": self.kind, "time": self.time, "weekdays": list(self.weekdays),
                "day": self.day, "interval_minutes": self.interval_minutes}

    # ◄ `@classmethod`: hàm nhận chính LỚP (`cls`) thay vì một đối tượng; hay dùng làm "hàm tạo thứ hai".
    @classmethod
    def from_dict(cls, data: Any) -> "ScheduleSpec":
        """Đọc từ JSON; dữ liệu sai sẽ ném ScheduleError."""
        if not isinstance(data, dict):
            raise ScheduleError("Dữ liệu lịch không hợp lệ")
        default = cls()                                     # ◄ một lịch mặc định, để lấy giá trị cho khóa bị thiếu
        weekdays = data.get("weekdays", default.weekdays)
        if not isinstance(weekdays, (list, tuple)):
            raise ScheduleError("Danh sách thứ trong tuần không hợp lệ")
        return cls(
            kind=str(data.get("kind", default.kind)),
            time=str(data.get("time", default.time)),
            weekdays=tuple(weekdays),
            day=data.get("day", default.day),
            interval_minutes=data.get("interval_minutes", default.interval_minutes),
        ).normalized()                                      # ◄ dữ liệu từ tệp cũng phải qua đúng một cửa kiểm tra
```

Tệp JSON có thể bị người dùng sửa tay hoặc do phiên bản cũ ghi, nên `from_dict()` không tin dữ liệu: thiếu khóa thì
lấy mặc định, sai kiểu thì ném `ScheduleError`. Nơi gọi là `_settings()`: gặp lỗi này nó ghi cảnh báo rồi dùng lịch mặc
định của tác vụ.

### Dòng 172–206 — `TaskParameter` và `TaskRunContext`

```python
@dataclass(frozen=True)
class TaskParameter:
    """Một tham số của tác vụ do người dùng nhập trên giao diện (luôn là chuỗi)."""

    key: str                                        # ◄ tên tham số; hàm tác vụ đọc bằng `ctx.param("key")`
    label: str                                      # ◄ nhãn của ô nhập trên trang "Lập lịch"
    default: str = ""                               # ◄ giá trị ban đầu khi người dùng chưa nhập gì
    placeholder: str = ""                           # ◄ chữ mờ gợi ý trong ô nhập
    required: bool = False                          # ◄ True: phải có giá trị thì mới BẬT được tác vụ
    # Hàm kiểm tra giá trị: trả về thông báo lỗi (str) hoặc None nếu hợp lệ
    validator: Optional[Callable[[str], Optional[str]]] = None


@dataclass
class TaskRunContext:
    """Thông tin truyền cho hàm thực hiện tác vụ."""

    definition: "TaskDefinition"                    # ◄ mô tả của chính tác vụ đang chạy (lớp này khai báo ở phía dưới)
    params: Dict[str, str]                          # ◄ giá trị các tham số tại thời điểm chạy
    app_context: Any = None             # core.context.AppContext (None khi chạy thử riêng)

    def param(self, key: str, default: str = "") -> str:
        """Giá trị tham số `key` do người dùng nhập (đã bỏ khoảng trắng hai đầu)."""
        value = self.params.get(key, default)
        return str(value).strip() if value is not None else default

    @property
    def database(self) -> Any:
        """Dịch vụ cơ sở dữ liệu dùng chung (MyDatabase) hoặc None."""
        # ◄ `getattr(..., None)`: `app_context` là None (chạy thử riêng) thì trả None chứ không ném lỗi.
        return getattr(self.app_context, "database", None)

    @property
    def app(self) -> Any:
        """Cửa sổ chính của ứng dụng (main.App) hoặc None."""
        return getattr(self.app_context, "app", None)
```

`TaskRunContext` là thứ duy nhất hàm tác vụ nhận được (tham số `ctx`). Qua nó, hàm lấy tham số người dùng nhập
(`ctx.param("days")`), cơ sở dữ liệu (`ctx.database`) và cửa sổ chính (`ctx.app`). Nhờ gói lại như vậy, hàm tác vụ
không phải import `main.py` và có thể chạy thử độc lập với một ngữ cảnh giả.

### Dòng 209–235 — `TaskDefinition`: mô tả một tác vụ

```python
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
    title: str                                      # ◄ tên hiện ở cột "Tác vụ"
    description: str                                # ◄ câu giải thích hiện trong khung thiết lập
    handler: Callable[[TaskRunContext], Optional[str]] = field(repr=False)   # ◄ hàm thực hiện, nhận `ctx`
    default_schedule: ScheduleSpec = ScheduleSpec() # ◄ lịch ban đầu: hằng ngày 07:00
    default_enabled: bool = False                   # ◄ mặc định TẮT; Admin phải chủ động bật
    parameters: Tuple[TaskParameter, ...] = ()
    run_on_ui: bool = False
    catch_up: bool = True
    max_retries: int = 0
    retry_delay_seconds: float = 300.0
    jitter_seconds: float = 0.0
```

Năm trường cuối được chuyển nguyên vẹn cho `JobScheduler.add_job()` trong `_apply()`. Dòng
`default_schedule: ScheduleSpec = ScheduleSpec()` dùng một đối tượng làm giá trị mặc định chung cho mọi
`TaskDefinition`; điều này an toàn vì `ScheduleSpec` là lớp đóng băng, không ai sửa được nó.

`key` có mặt ở ba nơi lưu trữ: khóa trong `scheduled_tasks.json`, khóa `"task." + key` trong `scheduler_state.json`,
và mã dòng của bảng trên giao diện. Đổi `key` sau khi phát hành đồng nghĩa với mất thiết lập và mốc chạy bù của người dùng.

### Dòng 238–255 — `TaskStatus`: ảnh chụp trạng thái cho giao diện

```python
@dataclass(frozen=True)
class TaskStatus:
    """Ảnh chụp trạng thái một tác vụ để hiển thị lên giao diện."""

    key: str
    title: str
    description: str
    enabled: bool                                   # ◄ đang bật hay tắt (thiết lập của người dùng, hoặc mặc định)
    schedule: ScheduleSpec                          # ◄ lịch hiện hành, để điền lại vào biểu mẫu
    schedule_text: str                              # ◄ câu mô tả lịch cho cột "Lịch chạy"
    params: Dict[str, str]                          # ◄ giá trị hiện hành của các tham số
    parameters: Tuple[TaskParameter, ...]           # ◄ khai báo các ô nhập, để giao diện dựng biểu mẫu
    running: bool                                   # ◄ có lượt nào đang chạy không
    next_run: Optional[datetime]                    # ◄ None khi tác vụ đang tắt
    last_run: Optional[datetime]
    last_status: str                    # never | ok | error | missed | skipped
    last_message: Optional[str]                     # ◄ chuỗi hàm tác vụ trả về, hoặc "Lỗi: ..."
    last_duration: Optional[float]
```

Giao diện không đụng trực tiếp vào `Job` hay `TaskDefinition`; nó chỉ nhận `TaskStatus`. Vì là ảnh chụp tại một thời
điểm, muốn số liệu mới thì phải gọi lại `status()`.

### Dòng 258–279 — `ScheduledTaskManager`: khởi tạo

```python
class ScheduledTaskManager:
    """Quản lý các tác vụ tự động: đăng ký, áp lịch vào JobScheduler, lưu thiết lập người dùng."""

    JOB_PREFIX = "task."                            # ◄ tiền tố của `job_id` trong bộ lập lịch: "task.<key>"

    def __init__(self, scheduler: JobScheduler,
                 config_path: Union[str, os.PathLike, None] = None,
                 app_context: Any = None) -> None:
        self._scheduler = scheduler
        self._path = Path(config_path) if config_path else None    # ◄ tệp thiết lập; None = không lưu (dùng khi chạy thử)
        self._app_context = app_context
        # ◄ `RLock`: khóa "lồng được" - cùng một luồng được lấy khóa nhiều lần, miễn là nhả đủ số lần.
        self._lock = threading.RLock()
        self._definitions: Dict[str, TaskDefinition] = {}          # ◄ các tác vụ đã đăng ký, theo thứ tự đăng ký
        self._messages: Dict[str, str] = {}                        # ◄ dòng kết quả gần nhất của từng tác vụ (chỉ trong RAM)
        self._listeners: List[Callable[[str], None]] = []          # ◄ các hàm muốn được báo khi một tác vụ đổi trạng thái
        self._saved: Dict[str, Dict[str, Any]] = self._load()      # ◄ thiết lập người dùng đã lưu, đọc từ tệp
        scheduler.add_listener(self._on_job_event)                 # ◄ nhận `JobEvent` của bộ lập lịch để báo tiếp cho giao diện

    # ------------------------------------------------------------------ cấu hình
    def set_app_context(self, app_context: Any) -> None:
        """Gắn AppContext để hàm tác vụ truy cập được cơ sở dữ liệu, cửa sổ chính..."""
        self._app_context = app_context
```

`src/main.py` gọi `ScheduledTaskManager(self.scheduler, config_path=data_path(FILE_PATH["SCHEDULED_TASKS"],
for_write=True), app_context=self.context)` rồi gán vào `self.context.task_manager`. `set_app_context()` hiện chưa có
nơi nào gọi vì ngữ cảnh đã được truyền ngay lúc tạo.

**Hai kho dữ liệu, hai khóa.** `self._lock` bảo vệ `_definitions`, `_saved`, `_messages`, `_listeners` của trình quản
lý. Trạng thái chạy (lần chạy kế tiếp, lần chạy gần nhất) nằm trong `Job` và do `JobScheduler._cond` bảo vệ. Mã luôn
lấy khóa theo một chiều: khóa của trình quản lý trước, khóa của bộ lập lịch sau, khóa của tệp trạng thái sau cùng.
Chiều ngược lại không bao giờ xảy ra vì bộ lập lịch gọi hàm công việc và listener khi không giữ khóa, nên hai lớp
không thể khóa chết lẫn nhau.

### Dòng 281–301 — `_load()` và `_save()`: tệp thiết lập của người dùng

```python
    def _load(self) -> Dict[str, Dict[str, Any]]:
        if self._path is None:
            return {}
        try:
            with open(self._path, "r", encoding="utf-8") as stream:
                data = json.load(stream)
        except FileNotFoundError:
            return {}                                       # ◄ chưa ai đổi thiết lập lần nào: dùng toàn giá trị mặc định
        except (OSError, ValueError) as exc:
            logger.error("Không đọc được thiết lập tác vụ tự động %s: %s", self._path, exc)
            return {}                                       # ◄ tệp hỏng: ghi lỗi rồi chạy với giá trị mặc định
        tasks = data.get("tasks") if isinstance(data, dict) else None
        if not isinstance(tasks, dict):
            return {}
        # ◄ Chỉ giữ những mục có giá trị là dict; phần còn lại bị bỏ qua.
        return {str(key): value for key, value in tasks.items() if isinstance(value, dict)}

    def _save(self) -> None:
        if self._path is None:
            return
        payload = json.dumps({"version": 1, "tasks": self._saved}, ensure_ascii=False, indent=2)
        atomic_write(self._path, payload.encode("utf-8"))   # ◄ ghi tệp tạm rồi đổi tên; lỗi thì ném `OSError` ra ngoài
```

Tệp thiết lập có dạng như sau (ở đây viết gọn lại, tệp thật xuống dòng nhiều hơn):

```json
{
  "version": 1,
  "tasks": {
    "system.log_cleanup": {
      "enabled": true,
      "schedule": {"kind": "daily", "time": "00:30", "weekdays": [0], "day": 1, "interval_minutes": 60},
      "params": {"days": "15"}
    }
  }
}
```

Khác với `_StateStore._save_locked()` (nuốt lỗi), `_save()` để `OSError` lan ra: đây là thao tác do người dùng bấm
"Lưu", nên họ cần biết khi lưu không thành. Một điểm cần biết: nếu tệp hỏng, `_load()` trả về rỗng; lần bấm "Lưu" kế
tiếp sẽ ghi tệp mới chỉ chứa tác vụ vừa lưu, thiết lập cũ của các tác vụ khác trong tệp hỏng không còn.

### Dòng 303–335 — `register()`, `unregister()`, `keys()`, `_require()`

```python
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
            # ◄ `user_change=False`: đây là lần đăng ký lúc khởi động, ĐƯỢC PHÉP chạy bù lượt đã lỡ khi phần mềm đóng.
            self._apply(definition.key, user_change=False)
        self._notify(definition.key)                        # ◄ báo cho giao diện sau khi đã nhả khóa

    def unregister(self, key: str) -> None:
        """Gỡ tác vụ khỏi danh sách (thiết lập đã lưu được giữ lại)."""
        with self._lock:
            removed = self._definitions.pop(key, None)
            if removed is not None:
                self._scheduler.remove_job(self.JOB_PREFIX + key)   # ◄ gỡ luôn Job tương ứng khỏi bộ lập lịch
        if removed is not None:
            self._notify(key)

    def keys(self) -> List[str]:
        """Danh sách định danh tác vụ theo thứ tự đăng ký."""
        with self._lock:
            return list(self._definitions)                  # ◄ duyệt một dict cho ra các khóa, theo thứ tự thêm vào

    def _require(self, key: str) -> TaskDefinition:
        definition = self._definitions.get(key)
        if definition is None:
            raise KeyError(f"Không có tác vụ '{key}'")
        return definition
```

`register()` được `register_builtin_tasks()` (`src/schedule_work/builtin_tasks.py`) gọi lúc khởi động, một lần cho mỗi
tác vụ dựng sẵn. Một trang giao diện cũng có thể tự đăng ký tác vụ của mình qua `self.context.task_manager.register(...)`.
Thứ tự đăng ký chính là thứ tự các dòng trong bảng của trang "Lập lịch".

### Dòng 337–362 — `_settings()`: thiết lập hiện hành của một tác vụ

```python
    # ------------------------------------------------------------------ thiết lập
    def _settings(self, key: str) -> Tuple[bool, ScheduleSpec, Dict[str, str]]:
        """(bật/tắt, lịch, tham số) hiện hành: lấy thiết lập đã lưu, thiếu thì dùng mặc định."""
        definition = self._require(key)
        saved = self._saved.get(key, {})                    # ◄ phần người dùng đã lưu cho tác vụ này (có thể rỗng)

        enabled = saved.get("enabled")
        if not isinstance(enabled, bool):                   # ◄ chưa lưu, hoặc tệp ghi sai kiểu: dùng mặc định của tác vụ
            enabled = definition.default_enabled

        schedule = definition.default_schedule
        if "schedule" in saved:
            try:
                schedule = ScheduleSpec.from_dict(saved["schedule"])
            except ScheduleError as exc:
                # ◄ Lịch trong tệp không hợp lệ: không làm hỏng cả tác vụ, chỉ quay về lịch mặc định và ghi cảnh báo.
                logger.warning("Lịch đã lưu của tác vụ '%s' không hợp lệ (%s); dùng lịch mặc định",
                               key, exc)

        # ◄ Bắt đầu từ giá trị mặc định của MỌI tham số đã khai báo, rồi chép đè giá trị đã lưu (nếu là chuỗi).
        params = {parameter.key: parameter.default for parameter in definition.parameters}
        saved_params = saved.get("params")
        if isinstance(saved_params, dict):
            for parameter in definition.parameters:         # ◄ chỉ đọc tham số có khai báo; khóa lạ trong tệp bị bỏ qua
                value = saved_params.get(parameter.key)
                if isinstance(value, str):
                    params[parameter.key] = value
        return enabled, schedule.normalized(), params
```

Đây là nơi duy nhất trộn "mặc định của lập trình viên" với "lựa chọn của người dùng". Hàm không lưu kết quả lại mà
tính mới mỗi lần được gọi: từ `_apply()`, `update()`, hàm chạy tác vụ và `status()`. Vì `status()` được gọi mỗi lần
bảng làm mới (5 giây một lần khi trang "Lập lịch" đang hiện), một lịch hỏng trong tệp sẽ làm dòng cảnh báo ở trên
lặp lại theo từng lần làm mới, cho tới khi người dùng lưu lại lịch hợp lệ. Nơi gọi phải đang giữ `self._lock`.

### Dòng 364–382 — `_apply()`: đưa tác vụ vào `JobScheduler`

```python
    def _apply(self, key: str, *, user_change: bool) -> None:
        """Đưa tác vụ vào bộ lập lịch theo thiết lập hiện hành. Phải giữ self._lock khi gọi."""
        definition = self._require(key)
        enabled, schedule, _params = self._settings(key)    # ◄ tham số chưa cần ở đây; chúng được đọc lại lúc tác vụ chạy
        self._scheduler.add_job(
            self._make_runner(key),                         # ◄ hàm bọc quanh `handler`, xem `_make_runner()` bên dưới
            schedule.to_trigger(),                          # ◄ lịch người dùng chọn → Trigger của bộ lập lịch
            job_id=self.JOB_PREFIX + key,                   # ◄ ví dụ "task.system.log_cleanup"
            name=definition.title,
            run_on_ui=definition.run_on_ui,
            catch_up=definition.catch_up,
            max_retries=definition.max_retries,
            retry_delay_seconds=definition.retry_delay_seconds,
            jitter_seconds=definition.jitter_seconds,
            enabled=enabled,                                # ◄ tác vụ đang tắt vẫn được đăng ký, chỉ là `enabled=False`
            replace_existing=True,                          # ◄ đã có Job cùng `id` thì thay bằng Job mới
            # Người dùng vừa đổi lịch/bật lại: không chạy bù lượt "đã lỡ" theo lịch mới
            skip_initial_catch_up=user_change,
        )
```

Tác vụ đang tắt vẫn có `Job` trong bộ lập lịch để nút "Chạy ngay" dùng được và để giao diện đọc được lần chạy gần
nhất. Hàm không truyền `misfire_grace_seconds`, nên tác vụ có `catch_up=True` sẽ chạy bù dù đã trễ bao lâu.

**Mỗi lần áp dụng là một `Job` mới.** `add_job(replace_existing=True)` thay hẳn đối tượng `Job`. Nếu người dùng bấm
"Lưu thiết lập" hoặc "Bật/Tắt" đúng lúc tác vụ đang chạy dở thì lượt đó vẫn chạy nốt trên `Job` cũ, còn giao diện đọc
`Job` mới: cột "Kết quả" không hiện "Đang chạy…", nút "Chạy ngay" sáng lại (bấm vào sẽ có hai lượt chạy song song), và
giờ cùng trạng thái của lượt vừa xong chỉ hiện đúng sau lần chạy kế tiếp hoặc sau khi mở lại phần mềm.

### Dòng 384–421 — `update()`: đổi thiết lập từ giao diện

```python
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
            new_enabled = current_enabled if enabled is None else bool(enabled)      # ◄ `None` nghĩa là "giữ nguyên"
            new_schedule = current_schedule if schedule is None else schedule.normalized()
            new_params = dict(current_params)               # ◄ chép ra bản mới rồi mới sửa
            if params is not None:
                for parameter in definition.parameters:
                    if parameter.key in params:
                        # ◄ Mọi giá trị đưa về chuỗi đã bỏ khoảng trắng hai đầu; None thành chuỗi rỗng.
                        new_params[parameter.key] = str(params[parameter.key] or "").strip()
            # ◄ Kiểm tra tham số TRƯỚC khi đụng vào bất cứ thứ gì; đang BẬT thì tham số bắt buộc phải có đủ.
            self._validate_params(definition, new_params, must_be_complete=new_enabled)

            previous = self._saved.get(key)                 # ◄ giữ thiết lập cũ để hoàn lại nếu ghi tệp thất bại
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
                raise                                       # ◄ ném lại lỗi để giao diện báo "Không lưu được thiết lập"
            self._apply(key, user_change=True)              # ◄ lưu xong mới áp dụng; `user_change=True`: không chạy bù
        logger.info("Đã cập nhật tác vụ tự động '%s': %s, %s", key,
                    "bật" if new_enabled else "tắt", new_schedule.describe())
        self._notify(key)
```

Thứ tự trong `update()` là: kiểm tra → ghi tệp → áp dụng vào bộ lập lịch → báo cho giao diện. Bước nào hỏng thì các
bước sau không chạy, nên tệp, bộ nhớ và bộ lập lịch không lệch nhau.

Nơi gọi là `SchedulePage._save()` (nút "Lưu thiết lập", truyền đủ ba phần) và `SchedulePage._toggle()` (nút "Bật/Tắt",
chỉ truyền `enabled`) trong `src/gui/schedule_window.py`. Cả hai bắt `ScheduleError` và `OSError` để hiện dòng thông
báo màu đỏ thay vì để phần mềm báo lỗi. Hàm chạy trên luồng giao diện và có ghi đĩa trong lúc giữ `self._lock`;
tệp nhỏ nên thời gian này chỉ vài mili giây.

Vì `user_change=True`, bật một tác vụ hằng ngày sau giờ hẹn không làm nó chạy ngay; lượt đầu là lượt kế tiếp theo
lịch. Phần giải thích `_plan_first_run()` ở trên có nêu một ngoại lệ khi phần mềm được mở lại trước lượt đó.

### Dòng 423–435 — `_validate_params()`: kiểm tra tham số người dùng nhập

```python
    # ◄ `@staticmethod`: hàm nằm trong lớp cho gọn nhưng không dùng tới `self`.
    @staticmethod
    def _validate_params(definition: TaskDefinition, params: Dict[str, str],
                         *, must_be_complete: bool) -> None:
        for parameter in definition.parameters:
            value = params.get(parameter.key, "")
            if not value:
                if parameter.required and must_be_complete:     # ◄ thiếu tham số bắt buộc chỉ là lỗi khi tác vụ được BẬT
                    raise ScheduleError(f"Cần nhập \"{parameter.label}\" trước khi bật tác vụ")
                continue                                        # ◄ ô để trống thì không có gì để kiểm tra tiếp
            if parameter.validator is not None:
                problem = parameter.validator(value)            # ◄ hàm kiểm tra trả về câu báo lỗi, hoặc None nếu hợp lệ
                if problem:
                    raise ScheduleError(f"{parameter.label}: {problem}")
```

Ví dụ với tác vụ "Gửi email thống kê tài khoản": để trống ô email mà bật tác vụ thì nhận thông báo `Cần nhập "Email
người nhận ..." trước khi bật tác vụ`; nhập `abc` thì nhận `Email người nhận ...: địa chỉ email không hợp lệ: abc`.
Người dùng vẫn lưu được tác vụ đang TẮT với ô để trống.

### Dòng 437–465 — `_make_runner()` và `run_now()`

```python
    # ------------------------------------------------------------------ chạy
    def _make_runner(self, key: str) -> Callable[[], None]:
        """Tạo hàm mà bộ lập lịch sẽ gọi khi tới giờ."""
        # ◄ Hàm lồng (closure): `run` nhớ được `self` và `key` của lần gọi `_make_runner()` đã tạo ra nó.
        def run() -> None:
            with self._lock:
                definition = self._definitions.get(key)     # ◄ lấy định nghĩa MỚI NHẤT tại thời điểm chạy
                if definition is None:
                    return                                  # ◄ tác vụ đã bị gỡ: không làm gì
                _enabled, _schedule, params = self._settings(key)   # ◄ tham số cũng lấy tại thời điểm chạy
            context = TaskRunContext(definition=definition, params=dict(params),
                                     app_context=self._app_context)
            self._notify(key)       # Báo cho giao diện biết tác vụ vừa bắt đầu chạy
            try:
                message = definition.handler(context)       # ◄ GỌI HÀM TÁC VỤ; không giữ khóa nào trong lúc này
            except Exception as exc:
                with self._lock:
                    self._messages[key] = f"Lỗi: {exc}"     # ◄ nhớ câu báo lỗi để hiện ở cột "Kết quả"
                raise                                       # ◄ ném lại để `JobScheduler._execute()` ghi nhận lượt lỗi và hẹn thử lại
            with self._lock:
                self._messages[key] = str(message) if message else "Hoàn tất"

        run.__name__ = f"task_{key}"                        # ◄ đặt tên hàm cho dễ đọc khi gỡ lỗi
        return run

    def run_now(self, key: str) -> bool:
        """Chạy tác vụ ngay (kể cả khi đang tắt). Trả False nếu tác vụ đang chạy dở."""
        with self._lock:
            self._require(key)                              # ◄ không có tác vụ thì ném `KeyError`
        return self._scheduler.run_job_now(self.JOB_PREFIX + key)
```

`run()` là "hàm công việc" theo cách nhìn của `JobScheduler`: nó chạy trên luồng `job-task.<key>` (hoặc trên luồng giao
diện nếu tác vụ khai báo `run_on_ui=True`). Hai quy ước của hàm tác vụ được thực hiện ở đây: chuỗi trả về thành dòng
kết quả, còn ngoại lệ nghĩa là thất bại. Dòng `raise` rất quan trọng: nếu nuốt lỗi ở đây, bộ lập lịch sẽ tưởng tác vụ
thành công, ghi `ok` và không bao giờ thử lại.

`run_now()` được gọi từ nút "Chạy ngay" (`SchedulePage._run_now()`); lượt chạy tay cũng đi qua `run()` như lượt chạy
theo lịch nên kết quả hiện ra theo cùng một cách.

### Dòng 467–497 — `status()` và `statuses()`: số liệu cho giao diện

```python
    # ------------------------------------------------------------------ trạng thái
    def status(self, key: str) -> TaskStatus:
        """Trạng thái hiện tại của một tác vụ."""
        with self._lock:
            definition = self._require(key)
            enabled, schedule, params = self._settings(key)
            message = self._messages.get(key)
        job = self._scheduler.get_job(self.JOB_PREFIX + key)    # ◄ lấy Job tương ứng (sau khi đã nhả khóa của trình quản lý)
        last_status = job.last_status if job is not None else "never"
        # ◄ Vừa mở phần mềm thì chưa có dòng kết quả trong RAM: lấy lỗi gần nhất đã lưu trong tệp trạng thái (nếu có).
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
            next_run=job.next_run if (job is not None and enabled) else None,   # ◄ tác vụ tắt thì không có "lần chạy kế tiếp"
            last_run=job.last_run if job is not None else None,
            last_status=last_status,
            last_message=message,
            last_duration=job.last_duration if job is not None else None,
        )

    def statuses(self) -> List[TaskStatus]:
        """Trạng thái của mọi tác vụ theo thứ tự đăng ký."""
        return [self.status(key) for key in self.keys()]
```

`SchedulePage.refresh()` gọi `statuses()` để vẽ lại bảng. Thiết lập (bật/tắt, lịch, tham số) lấy từ trình quản lý,
còn số liệu chạy lấy từ `Job`. Các trường của `Job` được đọc không qua khóa của bộ lập lịch; mỗi lần đọc một thuộc tính
đều an toàn, có điều các con số có thể thuộc hai thời điểm sát nhau, và lần làm mới sau sẽ tự khớp lại.

Dòng kết quả (`_messages`) chỉ nằm trong RAM. Sau khi mở lại phần mềm, tác vụ thành công hiện "✓ Hoàn tất" (chữ mặc
định của giao diện), tác vụ lỗi hiện thông điệp lấy từ `last_error` trong tệp trạng thái.

### Dòng 499–526 — Listener: báo cho giao diện khi trạng thái thay đổi

```python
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
            listeners = list(self._listeners)               # ◄ chép danh sách trong khóa, gọi khi đã nhả khóa
        for listener in listeners:
            try:
                listener(key)
            except Exception:  # pylint: disable=broad-except
                logger.exception("Lỗi trong hàm nhận thông báo của trình quản lý tác vụ")

    def _on_job_event(self, event: JobEvent) -> None:
        # ◄ Bộ lập lịch báo mọi Job; chỉ quan tâm Job có `id` dạng "task.<key>" rồi cắt tiền tố để lấy lại `key`.
        if event.job_id.startswith(self.JOB_PREFIX):
            self._notify(event.job_id[len(self.JOB_PREFIX):])
```

**Đường đi của một thông báo.** Tác vụ chạy xong → `JobScheduler._emit()` gọi `_on_job_event()` (trên luồng công việc)
→ `_notify(key)` → `SchedulePage._on_task_changed()`. Hàm cuối này không vẽ lại bảng ngay mà gọi
`self.ui(self.debounce, "refresh", 150, self.refresh)`: lời gọi được chuyển về luồng giao diện qua hàng đợi của
`UiDispatcher`, và nhiều thông báo dồn dập trong 150 mili giây chỉ gây một lần vẽ lại. Trang đăng ký listener trong
`on_show()` và gỡ trong `on_hide()`/`cleanup()`, nên khi trang không hiển thị thì không ai phải làm việc thừa.

**Tóm tắt luồng chạy**

- Khởi động: `src/main.py` tạo `ScheduledTaskManager` (đọc `scheduled_tasks.json` bằng `_load()`), rồi
  `register_builtin_tasks()` gọi `register()` cho từng tác vụ → `_apply(user_change=False)` → `JobScheduler.add_job()`.
- Tới giờ: `JobScheduler._execute()` gọi hàm `run()` do `_make_runner()` tạo → đọc tham số hiện hành → `_notify()` →
  `handler(ctx)` → ghi dòng kết quả vào `_messages`.
- Sau lượt chạy: `JobEvent` → `_on_job_event()` → `_notify()` → trang "Lập lịch" làm mới bảng trên luồng giao diện.
- Người dùng bấm "Lưu thiết lập": `SchedulePage._save()` → `update()` → `_validate_params()` → `_save()` →
  `_apply(user_change=True)` (thay `Job` cũ bằng `Job` mới) → `_notify()`.
- Người dùng bấm "Chạy ngay": `SchedulePage._run_now()` → `run_now()` → `JobScheduler.run_job_now()`.
- Bảng tự làm mới 5 giây một lần khi trang đang hiện: `SchedulePage.refresh()` → `statuses()`.

**Lưu ý khi sửa tệp này**

- Không đổi `key` của tác vụ đã phát hành và không đổi tên các khóa `enabled`, `schedule`, `params` trong tệp JSON:
  thiết lập người dùng đã lưu sẽ bị bỏ qua mà không có báo lỗi nào.
- Hàm tác vụ chạy ở luồng nền. Muốn chạm vào widget thì khai báo `run_on_ui=True`, hoặc chuyển lời gọi về luồng giao
  diện qua `ctx.app_context.ui.post(...)`.
- Giữ việc gọi `handler` và `_notify()` ở NGOÀI `self._lock`. Gọi listener trong khóa sẽ dễ gây khóa chết với mã
  giao diện.
- Thêm trường mới vào tệp thiết lập thì `_settings()` phải chịu được tệp cũ chưa có trường đó (lấy giá trị mặc định).
- Sau `update()`, đối tượng `Job` cũ không còn là bản đang dùng. Đừng giữ lại một `Job` lấy từ `get_job()`; mỗi lần
  cần thì lấy lại.
