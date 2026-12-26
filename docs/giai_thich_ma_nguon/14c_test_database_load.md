# Công cụ đo tải tầng cơ sở dữ liệu (test_database_load.py)

Tệp này là một công cụ chạy tay để lập trình viên đo xem tầng CSDL chịu được bao nhiêu yêu cầu đồng thời, nhanh đến mức nào và giới hạn kết nối nào là hợp lý. Nó tạo tải thật lên SQL Server qua lớp `MyDatabase`, rồi xuất kết quả ra Excel, CSV và JSON. Dù tên bắt đầu bằng `test_`, nó không phải bộ unittest: không có `TestCase` nào.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/services/test_database_load.py`](../../src/services/test_database_load.py) | 1070 | Đo tải, thử chịu tải tầng CSDL và lập báo cáo |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

**Một số từ dùng trong tài liệu**

| Từ | Nghĩa |
|---|---|
| capacity | Số lượt được phép cùng giữ kết nối CSDL, do semaphore của `MyDatabase` chặn |
| worker | Một luồng Python liên tục phát yêu cầu |
| thao tác (operation) | Một lượt công việc, ví dụ lấy một trang người dùng |
| phase | Một giai đoạn đo: `warmup` (làm nóng) hoặc `measure` (đo chính) |
| p95 | Mốc thời gian mà ít nhất 95% thao tác không chậm hơn |
| preflight | Lần kiểm tra trước khi tạo tải |

---

## `src/services/test_database_load.py`

**Vai trò.** Chạy một bài đo tải: với mỗi mức `capacity`, tạo một `MyDatabase`, cho nhiều luồng gọi thao tác trong một khoảng thời gian, đo từng lượt rồi chấm đạt hay không. Không phần nào của phần mềm import tệp này; lập trình viên chạy trực tiếp (nút Run). Nó dựa vào `src/services/database_service.py` (`MyDatabase`), qua đó dùng semaphore và phép đo của `src/utils/db_concurrency.py`, cùng thư viện `openpyxl` và `pyodbc`. Script `run_checks.py` trong `.claude/skills` cho tệp này vào danh sách được phép chứa mật khẩu mẫu.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import | 1–27 | Thư viện và đường dẫn tới `src` |
| `CONFIG` | 29–63 | Toàn bộ tham số của bài đo |
| Docstring hướng dẫn | 65–131 | Năm kịch bản cấu hình A–E |
| `SECRET_KEYS`, `validate_config()` | 133–194 | Kiểm tra cấu hình |
| `public_config()`, `percentile()`, `utc_now()` | 197–231 | Hàm phụ |
| `measure_phase()` | 234–427 | Phát tải nhiều luồng trong một phase và tổng hợp |
| `REQUEST_SQL`, `Monitor` | 430–514 | Chụp trạng thái máy chủ mỗi giây |
| `write_csv()`, `export_excel()` | 517–585 | Ghi báo cáo |
| `METRICS` | 588–603 | Giải nghĩa chỉ số cho sheet ReadMe |
| `run_benchmark()` | 605–1004 | Điều phối cả bài đo |
| `main()` và khối `__main__` | 1006–1070 | Điểm chạy và ví dụ thao tác tự viết |

**Cách chạy**

1. Mở tệp, sửa `CONFIG` (máy chủ, CSDL, tài khoản, kịch bản, các mức capacity). Nên trỏ vào CSDL thử.
2. Bấm Run, hoặc chạy `python src/services/test_database_load.py` bằng Python của môi trường ảo dự án.
3. Nếu `password` để rỗng, chương trình hỏi mật khẩu trong terminal.
4. Kết quả nằm ở `src/services/benchmark_results_direct/<thời điểm UTC>_UTC/`: `report.xlsx`, `checkpoint.json` và các tệp `<capacity>_<lần>_<phase>.csv`.

### Dòng 1–27 — Docstring đầu tệp và import

```python
# ◄ chuỗi tài liệu của tệp: chỉ để đọc, không chạy
"""
BENCHMARK NHẬP TRỰC TIẾP — sửa CONFIG rồi bấm Run.
"""
from copy import deepcopy  # ◄ sao chép sâu CONFIG để không sửa bản gốc
from types import SimpleNamespace  # ◄ biến dict thành đối tượng, viết được config.server
import getpass  # ◄ hỏi mật khẩu trong terminal mà không hiện ký tự
from concurrent.futures import ThreadPoolExecutor  # ◄ nhóm luồng dùng sẵn để chạy các worker
import csv  # ◄ ghi tệp CSV
from datetime import datetime, timezone  # ◄ lấy thời gian hiện tại theo UTC
import json  # ◄ ghi JSON
import math  # ◄ math.ceil và math.isfinite
import os  # ◄ đường dẫn, mã tiến trình, thay tệp
import sys  # ◄ để thêm thư mục vào đường tìm module
from pathlib import Path  # ◄ kiểu đường dẫn hướng đối tượng
import random  # ◄ chọn ngẫu nhiên thao tác, trang, người dùng
import threading  # ◄ Event, Lock, Barrier, Thread
import time  # ◄ đồng hồ perf_counter để đo khoảng thời gian
import openpyxl  # ◄ chỉ dùng để ghi số phiên bản vào báo cáo
import pyodbc  # ◄ trình điều khiển SQL Server qua ODBC
from openpyxl import Workbook  # ◄ tạo tệp Excel
from openpyxl.styles import Font, PatternFill, Alignment  # ◄ định dạng ô: chữ, nền, canh lề
from openpyxl.chart import LineChart, Reference  # ◄ vẽ biểu đồ đường


# ◄ thư mục src (cha của thư mục services)
PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(PROJECT_DIR)  # ◄ để import được gói services khi chạy tệp trực tiếp
# ◄ lớp truy cập CSDL thật của dự án, đối tượng bị đo
from services.database_service import MyDatabase
```

**Vì sao viết như vậy.** Khi chạy trực tiếp, Python chỉ tự đưa thư mục chứa tệp (`src/services`) vào `sys.path`. Dòng 25–26 thêm `src` để `from services...` và các import `utils...` bên trong `database_service.py` tìm được.

### Dòng 29–49 — `CONFIG` (phần 1): máy chủ, kịch bản, thời lượng

```python
# =====================================================================
# Cấu hình tham số
# Giới hạn tối đa 100 capacity/workers là giới hạn của bộ test, không phải giới hạn SQL Server
# Nếu máy server có nhiều người đang dùng, ưu tiên sử dụng bản DB test để bài tạo tải liên tục không ảnh hưởng công việc khác
# =====================================================================
# ◄ toàn bộ tham số bài đo; sửa ở đây rồi bấm Run
CONFIG = {
    # ◄ máy chủ SQL Server
    "server": "localhost",                  # VD: r"MAYCHU\SQLEXPRESS"
    # ◄ CSDL sẽ chịu tải
    "database": "DucQuanApp",               # Nên chọn bản DB thử có dữ liệu thật tương đương
    # ◄ tài khoản SQL Server chạy bài đo
    "user_name": "ducquanapp_login",        # Thay bằng SQL login có quyền đọc/EXEC
    # ◄ mật khẩu viết thẳng trong mã; để "" thì được hỏi lúc chạy
    "password": "",                         # Nhập trực tiếp; để rỗng sẽ hỏi khi bấm Run

    # ◄ các mức giới hạn đồng thời, thử lần lượt theo thứ tự này
    "capacities": [4, 6, 8],                # Số giới hạn kết nối tới Database đồng thời (semaphore) để thử nghiệm. Có thể đặt nhiều mức, ví dụ [4, 6, 8] hoặc mỗi 4.
    # ◄ số luồng phát tải; None = bằng capacity của mức đang đo
    "workers": None,                        # Là số luồng phát yêu cầu đồng thời. Có nghĩa là có bao nhiêu luồng Python cùng chạy. Nếu luồng nhiều hơn capacity, các luồng sẽ chờ lấy slot semaphore. None nghĩa là workers = capacity.
    # ◄ "ping", "list" hoặc "mixed"
    "scenario": "list",                     # Là kịch bản tải: ping, list hoặc mixed. Ping chỉ gọi SELECT 1; List gọi list_users_page; Mixed sẽ lấy xác suất 50% gọi list_users_page và 50% gọi get_user_detail
    # ◄ các số trang được chọn ngẫu nhiên khi lấy danh sách
    "pages": [1],                           # Chỉ lấy trang 1; nếu có nhiều trang, hãy thử các trang khác nhau. Nếu page_size=50 và chỉ có 80 người, trang 3 sẽ rỗng. Chọn pages=[1,2] thay vì [1,2,3] để tránh cảnh báo.
    # ◄ số người dùng mỗi trang (tối đa 200)
    "page_size": 50,                        # Yêu cầu tối đa 50 người dùng trong mỗi trang
    # ◄ số giây phát tải của một lần đo chính
    "seconds": 30,                          # Thời gian phát yêu cầu cho MỖI lần đo chính
    # ◄ số giây làm nóng trước mỗi lần đo
    "warmup": 5,                            # Chạy làm nóng 5 giây trước khi đo chính, không gộp vào Summary
    # ◄ số lần lặp cho mỗi capacity
    "repeats": 3,                           # Số lần lặp của MỖI capacity
    # ◄ thời gian nghỉ giữa hai thao tác của một luồng, mili giây
    "think_ms": 0,                          # Nghỉ sau mỗi thao tác: 0=tải liên tục; 200=0,2 giây

```

Hai chú thích gốc cần đọc cẩn thận. Dòng 42 nói Mixed gọi `get_user_detail`, nhưng mã gọi `database.get_user()` (dòng 846); `MyDatabase` không có `get_user_detail`. Dòng 38 chứa một mật khẩu thật hoặc mẫu (`<...>`): vì đã khác rỗng nên chương trình sẽ không hỏi. Nên để `""` trước khi chia sẻ hay đưa mã lên git.

### Dòng 50–63 — `CONFIG` (phần 2): timeout, ngưỡng, giám sát, đầu ra

```python
    # ◄ giây chờ tối đa để lấy lượt từ semaphore
    "acquire_timeout": 3.0,                 # Thời gian chờ lấy slot semaphore; nếu quá thời gian này, worker sẽ báo lỗi và dừng phát.
    # ◄ giây chờ tối đa khi mở kết nối ODBC
    "connect_timeout": 5,                   # Thời gian timeout kết nối ODBC; nếu quá thời gian này, worker sẽ báo lỗi và dừng phát.
    # ◄ giây tối đa cho một câu SQL
    "query_timeout": 15,                    # Thời gian timeout cho mỗi câu SQL; nếu quá thời gian này, worker sẽ báo lỗi và dừng phát.
    # ◄ ngưỡng đạt: p95 của lần đo chính không vượt số này (ms)
    "p95_limit_ms": 1000.0,                 # Nếu P95 latency vượt 1.000 ms, benchmark dừng tăng capacity. P95 là giá trị latency mà 95% thao tác thành công nhanh hơn hoặc bằng
    # ◄ một thao tác chậm hơn số ms này thì dừng phase
    "stop_ms": 10000.0,                     # Nếu một thao tác mất hơn 10 giây, dừng phase.
    # ◄ trần số yêu cầu mỗi phase (giá trị thật là 150000)
    "max_samples": 150000,                  # Mỗi phase tối đa 50.000 request để chặn tăng RAM
    # ◄ số mẫu đầu tiên của mỗi phase được đưa vào Excel
    "excel_samples": 1000,                  # Chỉ đưa 1.000 mẫu đầu vào Excel để file không quá lớn. CSV vẫn giữ toàn bộ mẫu.

    # ◄ True = không kiểm tra chứng chỉ máy chủ khi mã hóa kết nối
    "trust_server_certificate": True,       # True chỉ khi chủ động bỏ kiểm tra cert môi trường thử
    # ◄ có chụp trạng thái máy chủ mỗi giây hay không
    "monitor": True,                        # True: lấy snapshot server, cần quyền DMV (DMV là các view hệ thống của SQL Server). Nếu monitor_user_name rỗng, dùng cùng SQL login ở trên; nếu monitor_user_name khác, cần nhập monitor_password.
    # ◄ tài khoản giám sát riêng; rỗng = dùng tài khoản ở trên
    "monitor_user_name": "",                # Rỗng: monitor dùng cùng SQL login ở trên
    # ◄ mật khẩu của tài khoản giám sát riêng
    "monitor_password": "",                 # Login monitor riêng mà rỗng password -> hỏi khi Run
    # ◄ thư mục kết quả, tính từ thư mục chứa tệp này
    "out": "benchmark_results_direct",      # Thư mục tương đối tính từ vị trí tệp .py này
}
```

Chú thích gốc ở dòng 55 ghi 50.000 nhưng giá trị là 150000. Khi sửa hãy tin giá trị. Dòng 50–52 nói "worker sẽ báo lỗi và dừng phát": lỗi timeout làm thao tác thất bại, và một thao tác thất bại dừng cả phase (dòng 365–371), không chỉ một worker.

### Dòng 65–96 — Hướng dẫn cấu hình: kịch bản A và B

```python
# ◄ chuỗi đứng một mình: không gán cho biến nào, chỉ là tài liệu cho người đọc
"""
CÁCH CẤU HÌNH ĐỂ CHẠY CÁC THỬ NGHIỆM  
  
A. Lần đầu kiểm tra đường kết nối
"capacities": [1],
"workers": None,
"scenario": "ping",
"seconds": 10,
"warmup": 3,
"repeats": 1,
"monitor": False,

Chạy SELECT 1. Nếu lỗi thì xử lý driver, server, database, tài khoản, mạng hoặc chứng chỉ trước. Ping nhanh chưa chứng minh danh sách/báo cáo cũng nhanh.

B. Kiểm tra màn hình danh sách người dùng
"capacities": [4, 6, 8],
"workers": None,
"scenario": "list",
"pages": [1],
"page_size": 50,
"seconds": 30,
"warmup": 5,
"repeats": 3,
"think_ms": 0

Ở mức 4 có 4 worker, ở mức 6 có 6 worker, mức 8 có 8 worker. Một worker gọi lấy một trang, nhận và xử lý xong rồi gọi lần tiếp.
Mỗi mức đo ba lần; mỗi lần gồm 5 giây làm nóng và 30 giây đo. Khoảng thời gian phát tải tổng cộng là 3 mức × 3 lần × (5+30) = 315 giây.
Thời gian thực chạy còn gồm preflight, chờ truy vấn cuối hoàn tất và ghi báo cáo, hoặc ngắn hơn nếu tự dừng.

Nếu chỉ có 80 người, page_size=50 thì trang 1 và 2 có dữ liệu, trang 3 rỗng. Chọn pages=[1,2]; đừng đặt [1,2,3] rồi bỏ qua cảnh báo.
Lặp cùng trang sẽ hưởng lợi từ cache; nên thử các trang và tham số thật khi có dữ liệu đủ lớn.

```

- **A** kiểm tra đường kết nối bằng `SELECT 1`, một luồng, ngắn.
- **B** đo màn hình danh sách người dùng ở ba mức 4, 6, 8. Thời gian phát tải: 3 mức × 3 lần × (5 + 30) giây = 315 giây.

### Dòng 97–131 — Hướng dẫn cấu hình: kịch bản C, D, E

```python
C. Có 20 công việc dồn vào nhưng chỉ cho 4 connection
"capacities": [4, 6, 8],
"workers": 20,
"scenario": "list",
"acquire_timeout": 3.0,
"seconds": 30,
"repeats": 3,

Ở mức 4: tối đa 4 worker giữ lượt vào DB, các worker khác có thể chờ. Khi một worker đóng connection thì trả lượt.
CAPACITY_TIMEOUT nghĩa là một yêu cầu chờ quá 3 giây ở Python, chưa gửi SQL. Semaphore không bảo đảm FIFO; tải liên tục có thể làm một số luồng chờ lâu.

So sánh wait_p95_ms, throughput và p95 giữa 4/6/8, rồi đối chiếu server có còn CPU/I/O/memory không. Không tăng capacity chỉ vì thấy có hàng chờ.

D. Tăng từ 12 đến 100
"capacities": [12, 16, 24, 32, 48, 64, 100],
"workers": None,
"scenario": "list",
"p95_limit_ms": 1000.0,
"stop_ms": 10000.0,

Chỉ làm sau khi các mức thấp hơn vẫn ổn. Nếu mức 16 đã báo P95_LIMIT, chương trình dừng trước 24.
Mục tiêu là tìm mức đáp ứng tốt, không phải cố chạy hết 100.

E. Người dùng vừa mở danh sách vừa xem chi tiết
"capacities": [4, 6, 8],
"workers": 12,
"scenario": "mixed",
"pages": [1],
"think_ms": 200,
"seconds": 60,
"repeats": 3,

Mỗi lượt khoảng 50% lấy chi tiết một UserId thử và 50% lấy danh sách. Có khoảng nghỉ 200 ms sau mỗi thao tác.
Mixed hiện tại CHỈ ĐỌC, không đăng ký, xóa, kích hoạt hoặc tạo OTP. Không suy ra khả năng ghi từ bài này.
"""
```

- **C** tạo hàng chờ: 20 luồng tranh 4 đến 8 lượt, để xem `wait_p95_ms`.
- **D** tăng dần tới 100; chương trình tự dừng ở mức đầu tiên không đạt.
- **E** trộn xem danh sách và xem chi tiết, có nghỉ 200 ms. Chỉ đọc, không ghi.

Muốn dùng kịch bản nào thì chép các giá trị tương ứng vào `CONFIG`; đoạn chữ này không tự có tác dụng.

### Dòng 133–163 — `SECRET_KEYS` và `validate_config()` (phần 1)

```python
# Các khóa chứa thông tin đăng nhập sẽ bị loại bỏ khi xuất Excel/JSON. Nếu muốn xuất ra, hãy xóa khỏi CONFIG.
# ◄ tập các khóa không được ghi vào báo cáo
SECRET_KEYS = {"user_name", "password", "monitor_user_name", "monitor_password"}

def validate_config(settings):  # ◄ ném ValueError ngay khi cấu hình sai
    """
    Kiểm tra cấu hình trước khi chạy benchmark.
    Nếu có lỗi, ném ValueError với thông báo chi tiết.
    """
    # Kiểm tra mọi khóa trong CONFIG có trong settings; nếu thiếu, ném lỗi.
    for key in CONFIG:  # ◄ duyệt mọi khóa mà CONFIG gốc đang có
        if key not in settings:
            raise ValueError(f"Thiếu cấu hình: {key}")

    # Kiểm tra kiểu dữ liệu và giá trị hợp lệ cho từng khóa.
    for key in ("capacities", "pages"):  # ◄ hai khóa phải là danh sách số
        values = settings[key]

        if not isinstance(values, (list, tuple)) or not values:  # ◄ sai kiểu hoặc rỗng
            raise ValueError(f"{key} phải là list không rỗng, ví dụ [4, 6, 8]")

        # ◄ type(v) is not int loại cả True/False và số thực
        if any(type(v) is not int or v < 1 for v in values):
            raise ValueError(f"{key} chỉ chứa số nguyên dương")

        if len(set(values)) != len(values):  # ◄ set bỏ phần tử trùng; ngắn đi nghĩa là có trùng
            raise ValueError(f"{key} không được lặp phần tử")

    if max(settings['capacities']) > 100:  # ◄ chặn trần của riêng bộ đo này
        raise ValueError('capacities tối đa 100 trong bộ test này')

    # ◄ None được phép; nếu có giá trị thì phải là số nguyên từ 1 đến 100
    if settings['workers'] is not None and (type(settings['workers']) is not int or not 1 <= settings['workers'] <= 100):
        raise ValueError('workers phải là None hoặc số nguyên 1..100')
```

### Dòng 165–194 — `validate_config()` (phần 2): số thực, bool, chuỗi

```python
    # ◄ các khóa bắt buộc là số nguyên từ 1 trở lên
    for key in ('page_size','seconds','warmup','repeats','connect_timeout','query_timeout','max_samples'):
        if type(settings[key]) is not int or settings[key] < 1:
            raise ValueError(f'{key} phải là số nguyên dương')

    if settings['page_size'] > 200:  # ◄ khớp giới hạn page_size của list_users_page
        raise ValueError('page_size tối đa 200')

    for key in ('think_ms','excel_samples'):  # ◄ hai khóa được phép bằng 0
        if type(settings[key]) is not int or settings[key] < 0:
            raise ValueError(f'{key} phải là số nguyên >=0')

    for key in ('acquire_timeout','p95_limit_ms','stop_ms'):  # ◄ ba khóa nhận int hoặc float
        value = settings[key]
        # ◄ loại bool, vô cực, NaN, số không dương
        if type(value) not in (int,float) or not math.isfinite(value) or value <= 0:
            raise ValueError(f'{key} phải là số hữu hạn >0')

    for key in ('trust_server_certificate','monitor'):  # ◄ chỉ nhận đúng True hoặc False
        if type(settings[key]) is not bool:
            raise ValueError(f'{key} phải là True hoặc False')

    if settings['scenario'] not in ('ping','list','mixed'):  # ◄ chỉ ba kịch bản có sẵn
        raise ValueError('scenario phải là ping, list hoặc mixed')

    for key in ('server','database','user_name','out'):  # ◄ các khóa chuỗi bắt buộc có nội dung
        if not isinstance(settings[key], str) or not settings[key].strip():
            raise ValueError(f'{key} phải là chuỗi không rỗng')

    # ◄ các khóa chuỗi được phép rỗng
    for key in ('password','monitor_user_name','monitor_password'):
        if not isinstance(settings[key], str):
            raise ValueError(f'{key} phải là chuỗi; để trống dùng ""')
```

Hàm kiểm tra cả `scenario` dù bạn truyền `operation_factory` riêng. `warmup` phải từ 1 trở lên, không thể tắt làm nóng.


### Dòng 197–231 — `public_config()`, `percentile()`, `utc_now()`

```python
def public_config(settings):  # ◄ bản cấu hình đã bỏ thông tin đăng nhập, dùng để ghi báo cáo
    """
    Trả về dict chứa các khóa không nhạy cảm để xuất ra Excel/JSON.
    """
    # ◄ dict comprehension: giữ mọi cặp trừ bốn khóa bí mật
    return {key: value for key,value in settings.items() if key not in SECRET_KEYS}


def percentile(values, p):  # ◄ tìm mốc phân vị p (50, 95, 99) của một danh sách số
    """
    Tính percentiles P50, P95 hoặc P99.  
    Values là danh sách các giá trị thực thi (latency_ms) của các thao tác thành công.  
    Nghĩa là 50%, 95% và 99% request có thời gian thực thi nhỏ hơn hoặc bằng giá trị p.  
    Ví dụ `values = [10, 20, 30, 40]`  
    P50 = 20, có nghĩa là 50% request nhanh hơn hoặc bằng 20.
    P95 = 40, có nghĩa là 95% request nhanh hơn hoặc bằng 40.
    P99 = 40, có nghĩa là 99% request nhanh hơn hoặc bằng 40.
    """
    # Lọc giá trị thiếu rồi sắp xếp: values = [10, None, 30, 20, None] -> [10, 20, 30].
    values = sorted(v for v in values if v is not None)  # ◄ bỏ None rồi sắp tăng dần

    # Nearest-rank: với 100 mẫu, p95 là mẫu thứ 95 sau sắp xếp.
    # math.ceil(len(values) * p / 100) - 1 Là tính vị trí phần tử theo cách nearest-rank (1-based index) rồi trừ đi 1 vì Python bắt đầu bằng 0.
    # Với values = [10, 20, 30, 40]
    # p=95, len(values)=4, vị trí = ceil(4*95/100)-1 = ceil(3.8)-1 = 4-1=3
    # trả về values[3]=40.
    # ◄ lấy phần tử theo cách nearest-rank; danh sách rỗng thì None
    return values[max(0, math.ceil(len(values) * p / 100) - 1)] if values else None


def utc_now():  # ◄ thời điểm hiện tại dạng chuỗi UTC
    """
    Trả về thời gian hiện tại theo chuẩn UTC, ISO 8601, có mili giây.  
    Ví dụ: `2026-09-22T09:01:13.028+00:00`
    """
    # UTC giúp đối chiếu nhiều máy; giờ Việt Nam = UTC+7.
    # ◄ ISO 8601, chính xác tới mili giây, đuôi +00:00
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')
```

`percentile` không nội suy: luôn trả về một giá trị có thật trong mẫu. Ví dụ `percentile([10, 20, 30, 40], 95)` cho `40`.

### Dòng 234–261 — `measure_phase()`: khai báo và docstring

````python
# ◄ đo MỘT phase: một capacity, một lần lặp, warmup hoặc measure
def measure_phase(db, operation, capacity, workers, seconds, repeat,
                  phase, max_samples, think_ms, stop_ms):
    """
    Thực hiện một phase đo với các tham số đã cho.  
    Trả về (summary, samples)
    - summary: dict tóm tắt kết quả, bao gồm capacity, workers, repeat, phase, started_utc, elapsed_s, attempts, successes, errors, error_rate, success_ops_s, status, rows_total, latency_p50_ms, latency_p95_ms, latency_p99_ms, latency_max_ms, wait_p95_ms, connect_p95_ms, work_p95_ms, lease_p95_ms.
    - samples: danh sách mẫu chi tiết, mỗi mẫu là dict chứa thông tin về một lần gọi operation, bao gồm capacity, workers, repeat, phase, worker, started_utc, operation, rows, success, code, sqlstate, native_code, latency_ms, db_calls, wait_ms, connect_ms, work_ms, cleanup_ms, lease_ms, cleanup_failed, error_stage_type.
    Ví dụ:  
    ```python
    summary, samples = measure_phase(
        db=db,
        operation=operation,
        capacity=2,
        workers=5,
        seconds=10,
        repeat=1,
        phase="measure",
        max_samples=1000,
        think_ms=100,
        stop_ms=5000
    )
    ```
    Dùng 5 luồng để làm công việc trong khoảng 10 giây.
    Đối tượng cơ sở dữ liệu đã được cấu hình tối đa 2 lượt sử dụng đồng thời.
    Mỗi luồng nghỉ 100 mili giây sau một thao tác.
    Không phát quá 1.000 lượt.
    Nếu một thao tác trả về sau hơn 5 giây, báo dừng phát thêm công việc.
    """
````

Đầu vào chính: `db` (đã giới hạn sẵn `capacity`), `operation` (hàm nhận bộ random, trả về `(tên, dict kết quả, số dòng)`), số luồng và số giây. Đầu ra là cặp `(summary, samples)`.

### Dòng 262–285 — `measure_phase()`: trạng thái chung và cổng xuất phát

```python
    # Tạo threading.Event để báo dừng cho các worker. Thông qua stop.set() để báo dừng, stop.is_set() để kiểm tra.
    stop = threading.Event()  # ◄ cờ dừng chung; Event là một "lá cờ" an toàn giữa các luồng
    # Tạo khóa để bảo vệ truy cập vào state và samples. Khi một worker đang thay đổi state hoặc samples, các worker khác sẽ chờ lock.
    lock = threading.Lock()  # ◄ khóa để hai luồng không sửa state cùng lúc

    # state chứa thông tin trạng thái chung giữa các worker và luồng chính. 'reason' là lý do dừng, 'issued' là số yêu cầu đã phát.
    state = {'reason': '', 'issued': 0}  # ◄ lý do dừng (rỗng = chưa có) và số yêu cầu đã phát
    # Danh sách mẫu kết quả từ các worker. Mỗi mẫu là dict chứa thông tin về một lần gọi operation.
    samples = []  # ◄ chỉ luồng điều phối ghi vào danh sách này

    def open_gate():  # ◄ chạy đúng một lần, khi đủ người ở cổng
        """
        Ghi thời gian bắt đầu và deadline vào state  
        Điều này giúp thời gian tạo thread không bị tính vào kết quả
        """
        # Ghi mốc thời gian bắt đầu đo và thời gian UTC hiện tại vào state và tính mốc thời gian kết thúc (deadline) dựa trên số giây đã cho.
        # ◄ perf_counter: đồng hồ đơn điệu, không bị ảnh hưởng khi đổi giờ máy
        state['start'] = time.perf_counter()
        state['started_utc'] = utc_now()  # ◄ mốc giờ UTC để ghi báo cáo
        # ◄ hết mốc này thì không phát thêm yêu cầu mới
        state['deadline'] = state['start'] + seconds

    # Barrier để đồng bộ các worker và luồng chính. Khi tất cả worker và luồng chính gọi gate.wait(), barrier action open_gate() sẽ được gọi.
    # Ví dụ có 4 worker và 1 luồng điều phối chính, barrier sẽ chặn cho đến khi cả 5 gọi gate.wait(). Khi cả 5 đã sẵn sàng, open_gate() chạy và các worker được tiếp tục.
    # Cách này tránh việc worker 1 chạy trước trong khi worker 4 còn đang được khởi tạo.
    # ◄ chờ đủ số worker + 1 luồng điều phối rồi mở cho tất cả cùng chạy
    gate = threading.Barrier(workers + 1, action=open_gate)
```

`threading.Barrier(n, action=f)` giữ các luồng tại `wait()` cho tới khi đủ `n` luồng, chạy `f` một lần rồi thả tất cả. Nhờ vậy thời gian tạo luồng không bị tính vào kết quả.

### Dòng 287–312 — `worker()`: chuẩn bị và xin số thứ tự yêu cầu

```python
    def worker(worker_id):  # ◄ hàm chạy trong mỗi luồng
        """
        Mỗi worker chạy trong một luồng riêng. worker_id là số thứ tự của worker, từ 0 đến workers-1.  
        Mô phỏng cho 1 luồng người dùng gọi operation liên tục trong thời gian đo.  
        """
        # Sinh bộ random riêng cho mỗi worker để tránh xung đột. Dùng seed = 2026 + worker_id để đảm bảo kết quả có thể tái lập.  
        # ví dụ worker 0 có seed 2026 thì rng sẽ sinh ra cùng một chuỗi số ngẫu nhiên mỗi lần chạy
        # ◄ bộ random riêng, hạt giống cố định nên lần nào cũng cùng chuỗi số
        rng = random.Random(2026 + worker_id)
        # Nơi lưu kết quả của worker này. Cuối cùng sẽ trả về danh sách chung samples. Mỗi worker có danh sách riêng để tránh xung đột khi ghi vào samples.
        local = []  # ◄ mẫu của riêng luồng này, không cần khóa
        # Báo worker này đã sẵn sàng và chờ các worker khác sẵn sàng.
        gate.wait()  # ◄ đứng chờ ở cổng

        # Worker tiếp tục chạy khi chưa có tín hiệu dừng và chưa hết thời gian.
        # ◄ còn chưa bị báo dừng và chưa hết giờ
        while not stop.is_set() and time.perf_counter() < state['deadline']:
            # Lock để bảo vệ truy cập vào state. Khi một worker đang thay đổi state, các worker khác sẽ chờ lock.
            with lock:  # ◄ "with lock": tự nhả khóa khi ra khỏi khối
                # Kiểm tra đã đạt đến số lượng mẫu tối đa, worker sẽ báo dừng và ghi lý do dừng là 'SAMPLE_CAP'.
                if state['issued'] >= max_samples:  # ◄ đã chạm trần số mẫu
                    if not state['reason']:  # ◄ chỉ ghi lý do đầu tiên
                        state['reason'] = 'SAMPLE_CAP'
                    stop.set()  # ◄ báo mọi luồng dừng
                    break  # ◄ thoát vòng while của luồng này

                # Tăng bộ đếm phát yêu cầu. Mỗi worker tăng 1 cho mỗi lần gọi operation.
                state['issued'] += 1  # ◄ giữ chỗ một yêu cầu
```

Kiểm tra trần và tăng bộ đếm nằm chung một khóa, nên tổng số yêu cầu không bao giờ vượt `max_samples`.

### Dòng 314–341 — `worker()`: chạy một thao tác và đo

```python
            # Bắt đâu đo thời gian cho thao tác.
            t0 = time.perf_counter()  # ◄ mốc bắt đầu của cả thao tác
            # Tạo 1 bản ghi mẫu kết quả với thông tin về capacity, workers, repeat, phase, worker_id và thời gian bắt đầu.
            # ◄ một dòng dữ liệu cho lượt này
            row = dict(capacity=capacity, workers=workers, repeat=repeat,
                       phase=phase, worker=worker_id, started_utc=utc_now())

            # Bắt đầu đo thời gian cho thao tác. db.begin_db_measurement() sẽ ghi lại thời gian bắt đầu và các thông tin liên quan đến thao tác.
            db.begin_db_measurement()  # ◄ bật ghi số đo cho riêng luồng này
            result = {}  # ◄ giá trị tạm, sẽ được thay bằng kết quả thật
            try:  # ◄ lỗi ném ra từ thao tác không được làm chết luồng
                # Gọi operation với bộ random riêng của worker. operation trả về (tên thao tác, dict kết quả, số dòng trả về).
                # rng.choice(ids) sẽ chọn ngẫ nhiên một id từ danh sách ids. rng.random() sẽ sinh ra số thực ngẫu nhiên trong khoảng [0,1).
                name, result, count = operation(rng)  # ◄ gọi thao tác: tên, dict kết quả, số dòng

                # Cập nhật thông tin vào row. Nếu result là None hoặc không có các khóa success, code, sqlstate, native_code, sẽ ghi None.
                row.update(operation=name, rows=count,  # ◄ ghép kết quả vào dòng mẫu
                           # chỉ ghi success, code, sqlstate, native_code khi mà result trả về dict có các khóa này. Nếu result là None hoặc không có các khóa này, sẽ ghi None.
                           success=result.get('success') is True,   # success là True nếu thao tác thành công, False nếu thất bại.
                           code=str(result.get('code', 'UNKNOWN')), # code là mã lỗi hoặc thông báo kết quả, ví dụ 'OK', 'TIMEOUT', 'ERROR'.
                           sqlstate=result.get('sqlstate'),         # sqlstate là mã trạng thái SQL chuẩn, ví dụ '00000' cho thành công, 'HYT00' cho timeout.
                           native_code=result.get('native_code'))   # native_code là mã lỗi gốc từ SQL Server, ví dụ 0 cho thành công, 1205 cho deadlock.

            # ◄ bắt mọi ngoại lệ, coi là một lượt thất bại
            except Exception as exc: # pylint: disable=broad-except
                # ◄ chỉ lưu tên lớp lỗi, không lưu nội dung (tránh lộ dữ liệu)
                row.update(operation='exception', rows=0, success=False,
                           code=type(exc).__name__, sqlstate=None, native_code=None)
            finally:  # ◄ luôn chạy, kể cả khi lỗi
                # Kết thúc đo thời gian cho thao tác operation. db.end_db_measurement() sẽ trả về danh sách các span (khoảng thời gian) của thao tác, ví dụ {'wait_ms': 10, 'connect_ms': 20, 'work_ms': 30, 'cleanup_ms': 5, 'lease_ms': 65}.
                # ◄ tắt ghi đo và lấy danh sách số đo của từng cursor
                spans = db.end_db_measurement()
```

`begin_db_measurement()` và `end_db_measurement()` nằm trong `src/utils/db_concurrency.py`. Số đo được giữ trong `threading.local`, nên mỗi luồng chỉ thấy số của mình. Mỗi lần `_cursor` đóng lại sẽ thêm một "span" gồm `wait_ms`, `connect_ms`, `work_ms`, `cleanup_ms`, `lease_ms`, `error_type`, `cleanup_failed`.

Với thao tác có sẵn, `sqlstate` và `native_code` luôn là None: dict kết quả của `MyDatabase` không có hai khóa này (xem `_error` và `_success` trong `database_service.py`). Muốn biết lỗi gì thì xem cột `code`, ví dụ `CAPACITY_TIMEOUT` hoặc `DATABASE_ERROR`.

### Dòng 343–377 — `worker()`: gộp số đo, quyết định dừng

```python
            # Ghi lại thông tin về thời gian thực hiện thao tác, số lần gọi DB, các khoảng thời gian chi tiết và trạng thái lỗi.
            # ◄ tổng thời gian người dùng phải chờ, gồm cả xử lý Python
            row['latency_ms'] = (time.perf_counter() - t0) * 1000  # chuyển từ giây sang mili giây

            # Đếm số lần gọi DB trong spans. Mỗi span là một lần gọi DB, ví dụ một thao tác list có thể gọi nhiều câu SQL.
            row['db_calls'] = len(spans)  # ◄ số lần mở cursor trong thao tác này

            # Gộp các khoảng thời gian từ spans. Nếu spans có nhiều span, sẽ tính tổng các khoảng thời gian wait_ms, connect_ms, work_ms, cleanup_ms, lease_ms. Nếu spans rỗng hoặc không có khóa nào, sẽ ghi None.
            # vì 1 thao tác có thể gọi nhiều câu SQL, mỗi câu SQL có thể có wait_ms, connect_ms, work_ms, cleanup_ms, lease_ms khác nhau. Gộp lại để biết tổng thời gian cho thao tác.
            # ◄ cộng từng loại thời gian qua các span
            for key in ('wait_ms', 'connect_ms', 'work_ms', 'cleanup_ms', 'lease_ms'):
                # Lấy các giá trị của key từ spans mà có giá trị không None. Nếu không có giá trị nào, numbers sẽ là danh sách rỗng.
                # ◄ bỏ những giai đoạn chưa từng bắt đầu
                numbers = [s[key] for s in spans if s.get(key) is not None]
                # ◄ không có số nào thì để None, không ghi 0
                row[key] = sum(numbers) if numbers else None

            # Gộp thông tin lỗi từ spans. Nếu bất kỳ span nào có cleanup_failed=True, thì row['cleanup_failed'] sẽ là True. Nếu tất cả span đều không có cleanup_failed, thì row['cleanup_failed'] sẽ là False.
            # ◄ True nếu bất kỳ lần đóng tài nguyên nào bị lỗi
            row['cleanup_failed'] = any(s.get('cleanup_failed') for s in spans)
            # Gộp các loại lỗi từ spans. Nếu bất kỳ span nào có error_type, sẽ gộp tất cả các error_type thành một chuỗi phân tách bằng dấu chấm phẩy. Nếu không có lỗi nào, sẽ ghi rỗng.
            # ◄ tên các loại lỗi, bỏ trùng, nối bằng dấu chấm phẩy
            row['error_stage_type'] = ';'.join(sorted({s['error_type'] for s in spans if s['error_type']}))

            # Thêm mẫu kết quả của worker vào danh sách local. Cuối cùng, worker sẽ trả về danh sách local cho luồng chính.
            local.append(row)  # ◄ lưu mẫu

            # Kiểm tra xem có lỗi nào xảy ra không. Nếu có, dừng lại và ghi lý do.
            # ◄ thất bại, dọn dẹp lỗi, hoặc quá chậm
            if not row['success'] or row['cleanup_failed'] or row['latency_ms'] > stop_ms:
                with lock:
                    if not state['reason']:  # ◄ giữ lý do của sự cố đầu tiên
                        # ◄ ERROR được ưu tiên hơn SLOW_OPERATION
                        state['reason'] = 'ERROR' if not row['success'] or row['cleanup_failed'] else 'SLOW_OPERATION'

                # Thông báo cho các luồng khác ngừng bắt đầu vòng làm việc tiếp theo. Dùng stop.set() để báo dừng cho các worker khác.
                stop.set()  # ◄ chỉ cần một lượt xấu là dừng cả phase

            # Nếu think_ms > 0, worker sẽ nghỉ một khoảng thời gian trước khi phát yêu cầu tiếp theo. Điều này giúp giảm tải cho server và mô phỏng hành vi người dùng thực tế.
            if think_ms:  # ◄ chỉ nghỉ khi có cấu hình
                stop.wait(think_ms / 1000)  # ◄ nghỉ nhưng tỉnh ngay nếu có cờ dừng
        # Khi worker kết thúc vòng lặp, trả về danh sách local chứa các mẫu kết quả của worker này. Luồng chính sẽ thu thập tất cả các mẫu từ các worker.
        return local  # ◄ trả mẫu về cho luồng điều phối
```

`stop_ms` chỉ được so **sau khi** thao tác đã trả về. Nó không cắt ngang một truy vấn đang treo; giới hạn thật cho việc đó là `query_timeout`.

### Dòng 379–403 — `measure_phase()`: chạy các luồng và thu kết quả

```python
    # Tiến hành đo với ThreadPoolExecutor để chạy các worker đồng thời. Mỗi worker sẽ chạy hàm worker(worker_id) trong một luồng riêng.
    # ◄ tạo nhóm luồng; ra khỏi with thì chờ mọi luồng xong
    with ThreadPoolExecutor(max_workers=workers) as executor:
        # Tạo danh sách các Future đại diện cho các worker. Mỗi worker được submit vào executor và sẽ chạy hàm worker(worker_id). worker_id là số thứ tự của worker, từ 0 đến workers-1.
        # ◄ mỗi Future là "phiếu hẹn" kết quả của một worker
        futures = [executor.submit(worker, i) for i in range(workers)]
        # Chờ tất cả worker sẵn sàng và mở cổng để bắt đầu đo. Khi tất cả worker gọi gate.wait(), barrier action open_gate() sẽ được gọi và các worker sẽ tiếp tục.
        gate.wait()  # ◄ luồng điều phối là người cuối cùng tới cổng
        # Ghi thời gian bắt đầu và thời gian UTC khi bắt đầu đo. Thời gian này sẽ được dùng để tính elapsed time và ghi vào kết quả cuối cùng.
        start = state['start']  # ◄ mốc bắt đầu do open_gate ghi
        started_utc = state['started_utc']
        try:  # ◄ để bắt Ctrl+C trong lúc chờ
            # Chờ tất cả worker hoàn thành và thu thập kết quả từ các Future. Khi một worker hoàn thành, future.result() sẽ trả về danh sách mẫu của worker đó. Gộp tất cả mẫu từ các worker vào danh sách samples.
            for future in futures:  # ◄ chờ lần lượt từng worker
                samples.extend(future.result())  # ◄ nối mẫu của worker vào danh sách chung
        except KeyboardInterrupt:  # ◄ người chạy bấm Ctrl+C
            # Nếu người dùng nhấn Ctrl+C, sẽ báo dừng và ghi lý do là 'INTERRUPTED'.
            state['reason'] = 'INTERRUPTED'  # ◄ đánh dấu phase bị ngắt
            stop.set()  # ◄ báo các worker dừng

            # Xóa danh sách đã gom một phần rồi gom lại đầy đủ để tránh đếm trùng.
            samples = []  # ◄ làm lại từ đầu để không đếm trùng
            for future in futures:
                samples.extend(future.result())  # ◄ future đã xong trả lại ngay cùng kết quả

        # Tính thời gian elapsed từ khi bắt đầu đo đến khi tất cả worker hoàn thành. Thời gian này sẽ được ghi vào kết quả cuối cùng.
        # ◄ thời gian thật của phase, gồm cả chờ các lượt cuối
        elapsed = time.perf_counter() - start
```

Trên Windows với Python 3.12, việc chờ một khóa không có thời hạn thường không bị Ctrl+C cắt ngang. Vì vậy phản ứng với Ctrl+C có thể chỉ đến sau khi phase đã gần kết thúc.

### Dòng 405–427 — `measure_phase()`: tổng hợp kết quả

```python
    # Lấy những thao tác thành công, đồng thời không lỗi dọn tài nguyên.
    # ◄ chỉ lượt thành công và dọn sạch mới tính là tốt
    ok = [s for s in samples if s['success'] and not s['cleanup_failed']]

    # Gộp kết quả cuối cùng vào dict result.
    # ◄ dòng tổng hợp của phase
    result = dict(capacity=capacity, workers=workers, repeat=repeat, phase=phase,
                  started_utc=started_utc, elapsed_s=elapsed, attempts=len(samples),
                  successes=len(ok), errors=len(samples)-len(ok),
                  # ◄ tỷ lệ lỗi; không có mẫu thì None
                  error_rate=(len(samples)-len(ok))/len(samples) if samples else None,
                  # ◄ thông lượng = số lượt tốt chia thời gian thật
                  success_ops_s=len(ok)/elapsed, status=state['reason'] or 'COMPLETE',
                  # ◄ tổng số dòng nghiệp vụ đã lấy được
                  rows_total=sum(s['rows'] for s in ok)) # Tổng số dòng trả về, kể cả khi cùng một người dùng được lấy lặp lại nhiều lần.

    # Không trộn latency lỗi nhanh vào latency thành công.
    for p in (50, 95, 99):  # ◄ ba mốc phân vị của thời gian phản hồi
        # Tính percentile p của latency thành công. Nếu không có mẫu thành công, sẽ trả về None.
        # ◄ chỉ tính trên lượt thành công
        result[f'latency_p{p}_ms'] = percentile([s['latency_ms'] for s in ok], p)

    # Tính latency tối đa của tất cả mẫu, kể cả lỗi. Nếu không có mẫu nào, sẽ trả về None.
    # ◄ lượt chậm nhất, kể cả lượt lỗi
    result['latency_max_ms'] = max((s['latency_ms'] for s in samples), default=None)
    # Tính p95 của các khoảng thời gian wait_ms, connect_ms, work_ms, lease_ms từ các mẫu thành công. Nếu không có mẫu thành công, sẽ trả về None.
    for key in ('wait_ms','connect_ms','work_ms','lease_ms'):  # ◄ p95 của từng giai đoạn bên trong
        # ◄ ví dụ khóa 'wait_ms' thành 'wait_p95_ms'
        result[key.replace('_ms','_p95_ms')] = percentile([s[key] for s in ok], 95)

    return result, samples  # ◄ tóm tắt và toàn bộ mẫu
```

Cột `status` ở đây là `COMPLETE`, `ERROR`, `SLOW_OPERATION`, `SAMPLE_CAP` hoặc `INTERRUPTED`. `run_benchmark` còn đổi `COMPLETE` của lần đo chính thành `PASS`, `P95_LIMIT` hoặc `INSUFFICIENT_SAMPLES`.

### Dòng 430–446 — `REQUEST_SQL`: ảnh chụp session và request

```python
# Câu lệnh SQL để lấy thông tin về các session và request đang chạy trên SQL Server. Chỉ lấy các session của người dùng với chương trình DucQuanApp.Benchmark, cùng host_process_id và host_name hiện tại.
# Trả về các cột như session_id, request_id, status, elapsed time, cpu time, logical reads, waits, blocking session id, open transaction count và sql_handle.

# programe_name = 'DucQuanApp.Benchmark' có nghĩa là tên chương trình được truyền vào khi thiết lập kết nối ODBC.
# Ví dụ: self.connection_string = f'DRIVER={driver};SERVER={server};DATABASE={database};UID={user_name};PWD={password};APP=DucQuanApp.Benchmark;TrustServerCertificate=Yes'
# ◄ câu SQL đọc DMV; dấu ? là tham số host_process_id
REQUEST_SQL = """
# ◄ giờ máy chủ, mã session, mã request
SELECT SYSUTCDATETIME() AS sample_utc, s.session_id, r.request_id,
       # ◄ trạng thái, thời gian chạy, CPU, số trang đọc/ghi, đang chờ gì, bị ai chặn
       s.status AS session_status, r.status AS request_status,
       r.total_elapsed_time AS elapsed_ms, r.cpu_time AS cpu_ms,
       r.logical_reads, r.reads, r.writes, r.wait_type, r.wait_time AS wait_ms,
       r.wait_resource, r.blocking_session_id, s.open_transaction_count,
       # ◄ handle của câu SQL, đổi sang chuỗi hex; không lấy nội dung SQL
       CONVERT(varchar(130),r.sql_handle,1) AS sql_handle
FROM sys.dm_exec_sessions s  # ◄ mọi session trên máy chủ
# ◄ ghép request đang chạy; session rảnh vẫn hiện, cột request là NULL
LEFT JOIN sys.dm_exec_requests r ON s.session_id=r.session_id
# ◄ chỉ lấy session của tiến trình này, trên máy này
WHERE s.is_user_process=1 AND s.program_name=N'DucQuanApp.Benchmark'
  AND s.host_process_id=? AND s.host_name=HOST_NAME();
"""
```

`APP=DucQuanApp.Benchmark` là giá trị mặc định của tham số `application_name` trong `MyDatabase.__init__`, nên kết nối tải tự mang tên đó. Kết nối giám sát cũng mang tên đó và cùng tiến trình, nên **chính truy vấn giám sát cũng xuất hiện** trong sheet `ServerRequests` ở mỗi lần chụp. Khi đọc báo cáo hãy bỏ dòng ấy ra.

### Dòng 449–460 — `class Monitor`: khởi tạo

```python
class Monitor:  # ◄ người quan sát máy chủ, chạy ở luồng riêng
    """
    Một connection riêng ngoài semaphore, lấy mẫu 1 giây/lần.
    Không lưu SQL text hay dữ liệu người dùng. Không quan sát được request rất ngắn.
    Không có quyền -> ghi Diagnostics; tuyệt đối không coi là server không có tải.
    """
    # ◄ db: đối tượng MyDatabase dành cho giám sát; enabled: bật hay tắt
    def __init__(self, db, enabled):
        self.db, self.enabled = db, enabled  # ◄ gán hai thuộc tính một lượt
        self.samples, self.diagnostics = [], []  # ◄ mẫu thu được và lỗi gặp phải
        self.stop = threading.Event()  # ◄ cờ yêu cầu dừng
        self.lock = threading.Lock()  # ◄ bảo vệ hai danh sách trên
        self.label = ''  # ◄ nhãn phase đang chạy, do run_benchmark gán
```

### Dòng 462–493 — `Monitor.run()`: vòng lấy mẫu

```python
    def run(self):  # ◄ thân của luồng giám sát
        """
        Lấy mẫu server DMV mỗi giây. Nếu không có quyền, ghi Diagnostics.
        """
        conn = cursor = None  # ◄ khai báo trước để finally dùng được
        try:
            # ◄ mở thẳng kết nối, không qua semaphore nên không chiếm lượt của bài đo
            conn = self.db._connect(autocommit=True)  # Cố ý một connection giám sát riêng.
            conn.timeout = 5  # ◄ truy vấn giám sát tối đa 5 giây
            cursor = conn.cursor()  # ◄ con trỏ để chạy SQL
            # ◄ SQL Server 2022 (bản 16) trở lên dùng quyền tên mới; bản cũ dùng VIEW SERVER STATE
            cursor.execute("""SELECT CASE WHEN CONVERT(int,SERVERPROPERTY('ProductMajorVersion'))>=16
                THEN HAS_PERMS_BY_NAME(NULL,NULL,'VIEW SERVER PERFORMANCE STATE')
                ELSE HAS_PERMS_BY_NAME(NULL,NULL,'VIEW SERVER STATE') END""")
            if cursor.fetchone()[0] != 1:  # ◄ 1 nghĩa là có quyền
                # ◄ thiếu quyền thì chuyển xuống except
                raise PermissionError('Monitor requires server DMV permission')
            while not self.stop.is_set():  # ◄ lặp tới khi close() bật cờ
                label = self.label  # ◄ chụp nhãn trước khi truy vấn
                # ◄ truyền mã tiến trình hiện tại vào dấu ?
                cursor.execute(REQUEST_SQL, os.getpid())
                cols = [c[0] for c in cursor.description]  # ◄ tên cột của kết quả
                # ◄ mỗi dòng thành dict, thêm cột phase_label
                rows = [dict(zip(cols, tuple(r)), phase_label=label) for r in cursor.fetchall()]
                with self.lock:  # ◄ khóa trong lúc thêm
                    self.samples.extend(rows)
                self.stop.wait(1)  # ◄ chờ 1 giây, tỉnh ngay nếu có lệnh dừng
        except Exception as exc:  # ◄ mọi lỗi giám sát đều không làm hỏng bài đo
            with self.lock:
                # ◄ ghi một dòng chẩn đoán
                self.diagnostics.append(dict(time_utc=utc_now(), component='monitor',
                                             code=type(exc).__name__,
                                             # ◄ lấy 5 ký tự đầu của đối số lỗi làm SQLSTATE
                                             sqlstate=str(exc.args[0])[:5] if exc.args else ''))
        finally:  # ◄ dọn tài nguyên
            for obj in (cursor, conn):  # ◄ đóng cursor trước, connection sau
                if obj is not None:
                    try: obj.close()  # ◄ lỗi khi đóng được bỏ qua
                    except Exception: pass
```

Khi có một lỗi, luồng giám sát kết thúc hẳn, không thử lại. Các phase sau không còn ảnh chụp.

Dòng 488 chỉ đúng với lỗi của `pyodbc`, vì đối số đầu là SQLSTATE. Với `PermissionError` ở dòng 475, cột `sqlstate` sẽ là `Monit` (5 chữ đầu của thông báo), không phải mã lỗi SQL.

### Dòng 495–514 — `Monitor.start()`, `snapshot()`, `close()`

```python
    def start(self):  # ◄ bật giám sát
        """
        Bắt đầu luồng giám sát nếu enabled. Nếu không, thread là None.
        """
        # ◄ daemon=True: luồng này không giữ chương trình sống khi thoát
        self.thread = threading.Thread(target=self.run, daemon=True) if self.enabled else None
        if self.thread: self.thread.start()  # ◄ chỉ chạy khi được bật

    def snapshot(self):  # ◄ lấy bản sao dữ liệu hiện có
        """
        Trả về snapshot hiện tại của các mẫu và diagnostics. Sao chép danh sách để tránh thay đổi trong khi đọc.
        """
        with self.lock:  # ◄ khóa để không đọc giữa lúc luồng kia đang thêm
            # ◄ trả bản sao, không trả danh sách gốc
            return list(self.samples), list(self.diagnostics)

    def close(self):  # ◄ dừng giám sát
        """
        Dừng luồng giám sát và chờ kết thúc. Nếu không có thread, không làm gì.
        """
        self.stop.set()  # ◄ bật cờ dừng
        if self.thread: self.thread.join()  # ◄ chờ luồng dọn xong kết nối
```

### Dòng 517–527 — `write_csv()`

```python
def write_csv(path, rows):  # ◄ ghi danh sách dict ra CSV
    """
    Ghi dữ liệu vào file CSV.
    """
    if not rows: return  # ◄ không có dữ liệu thì không tạo tệp
    # Lấy mọi tên cột theo thứ tự xuất hiện; BOM giúp Excel đọc đúng tiếng Việt.
    # ◄ gom tên cột, dict.fromkeys bỏ trùng mà giữ thứ tự
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w', newline='', encoding='utf-8-sig') as f:  # ◄ utf-8-sig thêm BOM cho Excel
        writer = csv.DictWriter(f, fieldnames=keys)  # ◄ ghi theo tên cột
        writer.writeheader()  # ◄ dòng tiêu đề
        writer.writerows(rows)  # ◄ toàn bộ dữ liệu
```

### Dòng 530–555 — `export_excel()` (phần 1): tạo sheet và ghi dữ liệu

```python
# ◄ sheets: dict {tên sheet: danh sách dict}
def export_excel(path, sheets):
    """
    Ghi dữ liệu vào file Excel. Mỗi key trong sheets là tên sheet, value là danh sách dict mẫu.
    """
    wb = Workbook()  # ◄ sổ tính mới trong bộ nhớ
    wb.remove(wb.active)  # ◄ xóa sheet trống mặc định
    for title, rows in sheets.items():  # ◄ mỗi mục thành một sheet, đúng thứ tự
        ws = wb.create_sheet(title)
        if not rows:  # ◄ bảng rỗng vẫn có sheet kèm lời nhắn
            ws.append(['Thông tin'])
            ws.append(['Không có dữ liệu; xem Diagnostics/Config.'])
        else:
            keys = list(dict.fromkeys(k for row in rows for k in row))  # ◄ tên cột, bỏ trùng
            ws.append(keys)  # ◄ dòng tiêu đề
            for row in rows:  # ◄ từng dòng dữ liệu
                cells = []
                for key in keys:
                    value = row.get(key)  # ◄ thiếu khóa thì ô trống
                    if isinstance(value, datetime):  # ◄ kiểu ngày giờ đổi thành chuỗi
                        value = value.isoformat()  # thời gian ghi rõ UTC trong tên cột
                    # ◄ dict, list, tuple đổi thành chuỗi JSON
                    elif isinstance(value, (dict,list,tuple)):
                        value = json.dumps(value, ensure_ascii=False)
                    # ◄ chuỗi mở đầu bằng ký tự công thức
                    if isinstance(value, str) and value.startswith(('=', '+', '-', '@')):
                        # ◄ thêm dấu nháy đơn (nó hiện luôn trong ô)
                        value = "'" + value  # không cho chuỗi log trở thành công thức Excel
                    cells.append(value)
                ws.append(cells)  # ◄ ghi dòng vào sheet
```

Dòng 552–553 chống "CSV/Excel injection": dữ liệu lấy từ log hoặc máy chủ không được tự biến thành công thức. Việc này chỉ áp dụng cho Excel; `write_csv` không làm.

### Dòng 556–585 — `export_excel()` (phần 2): định dạng, biểu đồ, lưu

```python
            for j, key in enumerate(keys, 1):  # ◄ duyệt cột, đánh số từ 1 như Excel
                if key == 'error_rate': fmt = '0.00%'  # ◄ cột tỷ lệ lỗi hiện dạng phần trăm
                # ◄ cột đuôi _ms, _s hiện hai chữ số thập phân
                elif key.endswith(('_ms','_s')): fmt = '#,##0.00'
                else: continue  # ◄ cột khác giữ nguyên
                # ◄ lấy các ô dữ liệu của cột, bỏ dòng tiêu đề
                for col in ws.iter_cols(min_col=j, max_col=j, min_row=2):
                    for cell in col: cell.number_format = fmt  # ◄ gán định dạng số
        ws.freeze_panes = 'A2'  # ◄ cố định dòng tiêu đề khi cuộn
        ws.auto_filter.ref = ws.dimensions  # ◄ bật bộ lọc trên bảng
        ws.row_dimensions[1].height = 42  # ◄ tiêu đề cao để chữ xuống dòng
        for cell in ws[1]:  # ◄ định dạng từng ô tiêu đề
            cell.fill = PatternFill('solid', fgColor='17365D')  # ◄ nền xanh đậm
            cell.font = Font(name='Calibri', size=11, bold=True, color='FFFFFF')  # ◄ chữ trắng đậm
            # ◄ tự xuống dòng, canh giữa theo chiều dọc
            cell.alignment = Alignment(wrap_text=True, vertical='center')
            # ◄ độ rộng cột theo độ dài tên, trong khoảng 18 đến 44
            ws.column_dimensions[cell.column_letter].width = min(44, max(18, len(str(cell.value))+2))
    ws = wb['Summary']  # ◄ thêm biểu đồ vào sheet tổng hợp
    if ws.max_row > 1 and ws.cell(1,1).value != 'Thông tin':  # ◄ chỉ khi có dữ liệu thật
        names = [c.value for c in ws[1]]  # ◄ tên cột để tìm vị trí
        # Các điểm là từng lần lặp theo thứ tự thực hiện, không phải phép gộp p95.
        # ◄ hai biểu đồ: thông lượng (ở cột A) và p95 (ở cột K), đặt dưới bảng
        for metric, anchor, label in [('success_ops_s','A{}'.format(ws.max_row+4),'Thao tác thành công/giây'),
                                     ('latency_p95_ms','K{}'.format(ws.max_row+4),'p95 thành công (ms)')]:
            chart = LineChart()  # ◄ biểu đồ đường
            chart.title = label  # ◄ tiêu đề biểu đồ
            # ◄ dãy giá trị, dòng 1 là tên chuỗi
            chart.add_data(Reference(ws,min_col=names.index(metric)+1,min_row=1,max_row=ws.max_row),titles_from_data=True)
            # ◄ nhãn trục ngang là capacity
            chart.set_categories(Reference(ws,min_col=names.index('capacity')+1,min_row=2,max_row=ws.max_row))
            chart.x_axis.title = 'Giới hạn kết nối (lặp theo từng lần thử)'  # ◄ tên trục ngang
            chart.height, chart.width = 9, 18  # ◄ kích thước (cm)
            ws.add_chart(chart,anchor)  # ◄ đặt biểu đồ vào ô neo
    temp = path.with_name(path.stem+'.tmp.xlsx')  # ◄ tên tệp tạm
    wb.save(temp)  # ◄ ghi ra tệp tạm trước
    os.replace(temp,path)  # ◄ đổi tên đè lên tệp thật, tránh để lại report.xlsx ghi dở
```

Nếu `report.xlsx` đang mở trong Excel, `os.replace` ném `PermissionError`. `save_report` bắt lỗi này ở dòng 773; tệp `report.tmp.xlsx` sẽ còn lại trong thư mục kết quả.

### Dòng 588–603 — `METRICS`: nội dung sheet ReadMe

```python
# ◄ danh sách cặp (tên chỉ số, giải nghĩa) ghi vào báo cáo
METRICS = [
 ('capacity','Số lượt tối đa được phép cùng truy cập cơ sở dữ liệu trong một thời điểm. Đây là giới hạn của bài đo, không phải số kết nối thật của máy chủ.'),
 ('workers','Số luồng cùng phát yêu cầu. Mỗi luồng xử lý một yêu cầu tại một thời điểm.'),
 ('success_ops_s','Số thao tác thành công trung bình trong một giây, tính cả thời gian chờ các thao tác cuối hoàn tất. Đây không phải số câu lệnh SQL trong một giây.'),
 ('latency_p95_ms','Mốc thời gian mà ít nhất 95% thao tác thành công hoàn tất không lâu hơn. Bao gồm thời gian chờ lượt, kết nối, nhận dữ liệu và xử lý trong Python.'),
 ('latency_p99_ms','Mốc thời gian mà ít nhất 99% thao tác thành công hoàn tất không lâu hơn. Cần nhiều mẫu mới đáng tin cậy; vài chục mẫu chưa đủ để kết luận.'),
 ('wait_p95_ms','Mốc thời gian chờ lấy lượt truy cập cơ sở dữ liệu của ít nhất 95% thao tác thành công. Đây không phải thời gian chờ khóa trong SQL Server.'),
 ('connect_p95_ms','Mốc thời gian thực hiện bước kết nối của ít nhất 95% thao tác thành công. Có thể chương trình lấy lại kết nối có sẵn, nên không đồng nghĩa với mở kết nối mới.'),
 ('work_p95_ms','Mốc thời gian thực hiện phần việc chính của ít nhất 95% thao tác thành công: chuẩn bị, chạy câu lệnh, nhận dữ liệu, xử lý Python và hoàn tất giao dịch. Đây không phải riêng thời gian CPU của SQL Server.'),
 ('lease_p95_ms','Mốc thời gian một thao tác thành công giữ lượt truy cập cơ sở dữ liệu, gồm kết nối, thực hiện công việc và dọn dẹp. Không cộng các chỉ số P95 với nhau để suy ra tổng thời gian.'),
 ('rows_total','Tổng số dòng dữ liệu nghiệp vụ mà các thao tác thành công trả về. Dùng để kiểm tra bài đo có thực sự lấy được dữ liệu hay không.'),
 ('error_rate','Tỷ lệ thao tác thất bại hoặc dọn dẹp tài nguyên bị lỗi trên tổng số lần gọi. Chương trình không tự gọi lại khi lỗi.'),
 ('status','Kết quả đánh giá của phía chương trình đo. PASS chỉ có nghĩa là bài đo đạt điều kiện đã đặt ra, không khẳng định toàn bộ máy chủ hoạt động tối ưu.'),
 ('ServerRequests','Ảnh chụp các yêu cầu đang chạy trên máy chủ, được lấy khoảng một giây một lần. Không cộng thời gian hoặc CPU giữa các ảnh chụp vì một yêu cầu có thể xuất hiện nhiều lần.'),
 ('RawSample','Một phần mẫu chi tiết, tối đa N bản ghi đầu tiên của mỗi giai đoạn, dùng để kiểm tra và tìm lỗi. Đây không phải mẫu đại diện ngẫu nhiên; tệp CSV vẫn giữ toàn bộ mẫu.'),
]
```

Chữ `N` ở dòng 602 nằm nguyên trong báo cáo; giá trị thật là `excel_samples` trong sheet `Config`.


### Dòng 605–629 — `run_benchmark()`: khai báo và hợp đồng của `operation_factory`

```python
# ◄ điều phối toàn bộ bài đo
def run_benchmark(settings, operation_factory=None):
    """
    Chạy kiểm thử và xuất kết quả.

    settings:
        Dictionary chứa cấu hình.

    operation_factory:
        Không truyền:
            Dùng các lựa chọn có sẵn: ping, list, mixed.

        Có truyền:
            Dùng hàm do bạn cung cấp để tạo thao tác kiểm thử.
            Nhờ đó có thể thử bảng, truy vấn hoặc database khác.

        Hàm này phải nhận:
            operation_factory(db, config)

        Và trả về một hàm:
            operation(rng)

        Mỗi lần operation(rng) chạy phải trả về:
            (tên_thao_tác, dictionary_kết_quả, số_dòng)
    """

```

`operation_factory(db, config)` là hàm "sản xuất thao tác": nhận đối tượng CSDL và cấu hình, trả về `operation(rng)`. Đây là chỗ mở rộng để đo truy vấn của bạn mà không sửa `run_benchmark`.

### Dòng 630–649 — Chuẩn bị: sao chép cấu hình, kiểm tra, hỏi mật khẩu

```python
    # Tạo bản sao để việc bổ sung mật khẩu không sửa CONFIG ban đầu.
    settings = deepcopy(settings)  # ◄ bản sao độc lập; CONFIG không bị ghi thêm mật khẩu
    # Kiểm tra cấu hình trước khi tạo tải lên cơ sở dữ liệu.
    validate_config(settings)  # ◄ sai cấu hình thì dừng tại đây

    # Nếu chưa nhập mật khẩu trong CONFIG thì hỏi qua terminal.
    if not settings["password"]:  # ◄ mật khẩu rỗng
        # ◄ getpass không hiện ký tự khi gõ
        settings["password"] = getpass.getpass("Mật khẩu SQL Server: ")

    # Không tiếp tục khi mật khẩu vẫn rỗng.
    if not settings["password"]:  # ◄ người dùng bấm Enter không
        raise ValueError("Chưa nhập mật khẩu SQL Server")

    # Chỉ hỏi mật khẩu giám sát khi bật giám sát và dùng tài khoản riêng.
    # ◄ chỉ khi bật giám sát, có tài khoản riêng, chưa có mật khẩu
    if (settings["monitor"] and settings["monitor_user_name"] and not settings["monitor_password"]):
        # ◄ hỏi mật khẩu của tài khoản đó
        settings["monitor_password"] = getpass.getpass("Mật khẩu tài khoản giám sát: ")

        # Tài khoản giám sát riêng phải có mật khẩu.
        if not settings["monitor_password"]:  # ◄ vẫn rỗng thì dừng
            raise ValueError("Chưa nhập mật khẩu tài khoản giám sát")
```

### Dòng 651–669 — Chuẩn bị thư mục kết quả

```python
    # Cho phép viết config.server thay vì settings["server"].
    config = SimpleNamespace(**settings)  # ◄ từ đây dùng config.ten_khoa
    # Sao chép danh sách các mức giới hạn đồng thời cần thử.
    capacities = list(config.capacities)  # ◄ các mức capacity
    # Sao chép danh sách trang dùng cho bài thử người dùng có sẵn.
    pages = list(config.pages)  # ◄ các trang sẽ thử

    # Chuyển thư mục đầu ra thành đối tượng đường dẫn.
    output_root = Path(config.out).expanduser()  # ◄ expanduser đổi dấu ~ thành thư mục người dùng
    # Nếu đường dẫn tương đối, đặt nó cạnh tệp Python đang chạy.
    if not output_root.is_absolute():  # ◄ đường dẫn tương đối
        # ◄ thì tính từ thư mục chứa tệp này, không phải thư mục đang đứng
        output_root = (Path(__file__).resolve().parent / output_root)

    # Đặt tên thư mục riêng theo thời gian UTC của lần chạy.
    # ◄ tên theo giờ UTC đến micro giây
    folder_name = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f_UTC")
    # Ghép thư mục gốc với tên thư mục của lần chạy này.
    output_directory = output_root / folder_name  # ◄ thư mục của lần chạy này
    # Tạo thư mục; báo lỗi nếu tên này đã tồn tại.
    # ◄ tạo cả thư mục cha; trùng tên thì báo lỗi, không ghi đè
    output_directory.mkdir(parents=True, exist_ok=False)
```

Mặc định kết quả nằm ngay trong cây mã nguồn (`src/services/benchmark_results_direct`). Hãy dọn hoặc loại thư mục này trước khi đóng gói hay đưa lên git.

### Dòng 671–694 — `make_database()`: tạo đối tượng DB cho một mức

```python
    def make_database(capacity, for_monitor=False):  # ◄ hàm con, dùng được biến config bên ngoài
        """Tạo đối tượng truy cập cơ sở dữ liệu."""

        # Chỉ dùng tài khoản riêng khi đây là đối tượng giám sát.
        # ◄ chỉ True khi là giám sát và có tài khoản riêng
        use_monitor_account = (for_monitor and bool(config.monitor_user_name))
        # Chọn tên đăng nhập phù hợp với mục đích của đối tượng.
        # ◄ chọn tên đăng nhập
        username = (config.monitor_user_name if use_monitor_account else config.user_name)
        # Chọn mật khẩu đi cùng tên đăng nhập.
        # ◄ chọn mật khẩu tương ứng
        password = (config.monitor_password if use_monitor_account else config.password)

        # Tạo đối tượng DB có giới hạn semaphore tương ứng.
        return MyDatabase(  # ◄ tạo MyDatabase mới
            server_name=config.server,  # ◄ máy chủ
            database_name=config.database,  # ◄ cơ sở dữ liệu
            user_name=username,  # ◄ tài khoản
            password=password,
            max_concurrent_connections=capacity,  # ◄ chính là capacity: kích thước semaphore
            acquire_timeout=config.acquire_timeout,  # ◄ giây chờ lượt
            connect_timeout=config.connect_timeout,  # ◄ giây chờ kết nối
            query_timeout=config.query_timeout,  # ◄ giây chờ truy vấn
            trust_server_certificate=(  # ◄ có bỏ kiểm tra chứng chỉ không
                config.trust_server_certificate
            ),
        )
```

`MyDatabase` ở đây không đọc cấu hình của phần mềm (`db_config.py`): mọi thông số lấy từ `CONFIG`. Nó cũng tự chọn ODBC Driver mới nhất trên máy, không có driver thì ném `DatabaseError`.

### Dòng 696–727 — Thông tin nhận diện lần chạy (sheet Config)

```python
    # Xác định câu truy vấn thử dùng lựa chọn có sẵn hay thao tác riêng.
    # ◄ ghi rõ dùng thao tác tự viết hay có sẵn
    operation_source = "Thao tác tự chọn" if operation_factory is not None else f"Lựa chọn có sẵn: {config.scenario}"

    # Chỉ đưa cấu hình đã loại thông tin đăng nhập vào báo cáo.
    report_config = [  # ◄ danh sách dòng {setting, value}
        {"setting": key, "value": value}
        for key, value in public_config(settings).items()  # ◄ chỉ các khóa không bí mật
    ]

    # Bổ sung thông tin giúp nhận biết và đối chiếu lần chạy.
    report_config.extend([  # ◄ thêm vài thông tin để đối chiếu
        {
            "setting": "started_utc",  # ◄ giờ bắt đầu
            "value": utc_now(),
        },
        {
            "setting": "client_pid",  # ◄ mã tiến trình, khớp với host_process_id trên máy chủ
            "value": os.getpid(),
        },
        {
            "setting": "operation_source",  # ◄ nguồn thao tác
            "value": operation_source,
        },
        {
            "setting": "method",  # ◄ mô tả phương pháp đo
            "value": "Mỗi luồng chờ thao tác trước hoàn tất; làm nóng trước khi đo; hàm kiểm thử không tự gọi lại thao tác lỗi",
        },
        {
            "setting": "versions",  # ◄ phiên bản thư viện
            "value": f"pyodbc={pyodbc.version}; openpyxl={openpyxl.__version__}",
        },
    ])
```

Tên tài khoản và mật khẩu bị loại, nhưng tên máy chủ và tên CSDL vẫn được ghi vào báo cáo.

### Dòng 729–741 — Danh sách kết quả và bộ giám sát

```python
    # Lưu bảng tổng hợp của các giai đoạn đo chính.
    summaries = []  # ◄ tổng hợp của các lần đo chính
    # Lưu bảng tổng hợp của các giai đoạn làm nóng.
    warmups = []  # ◄ tổng hợp của các lần làm nóng
    # Lưu một phần mẫu chi tiết để đưa vào Excel.
    raw_samples = []  # ◄ phần mẫu chi tiết đưa vào Excel
    # Lưu lỗi hoặc nguyên nhân khiến bài thử không tiếp tục.
    diagnostics = []  # ◄ lỗi và lý do dừng

    # Chỉ tạo đối tượng DB dành cho giám sát khi được bật.
    # ◄ db giám sát, chỉ tạo khi bật
    monitor_database = make_database(1, for_monitor=True) if config.monitor else None
    # Tạo bộ giám sát; kết nối riêng được mở trong mã Monitor.
    monitor = Monitor(monitor_database, config.monitor)  # ◄ tạo người quan sát (chưa chạy)
```

### Dòng 743–775 — `save_report()`: ghi báo cáo sau mỗi phase

```python
    def save_report():  # ◄ hàm con, đọc các danh sách ở trên
        """Lưu trạng thái kết quả hiện tại."""
        # Lấy bản sao dữ liệu và lỗi giám sát hiện có.
        # ◄ ảnh chụp máy chủ và lỗi giám sát tới lúc này
        server_rows, monitor_errors = monitor.snapshot()

        # Mỗi khóa là tên một bảng dữ liệu trong báo cáo.
        tables = {  # ◄ mỗi khóa là một sheet
            "Summary": summaries,
            "Warmup": warmups,
            "RawSample": raw_samples,
            "ServerRequests": server_rows,
            "Diagnostics": diagnostics + monitor_errors,  # ◄ gộp lỗi của bộ đo và của giám sát
            "Config": report_config,
            "ReadMe": [  # ◄ bảng giải nghĩa từ METRICS
                {"metric": key, "meaning": meaning}
                for key, meaning in METRICS
            ],
        }

        # Chuyển bảng dữ liệu thành chuỗi JSON dễ đọc.
        # ◄ default=str để ghi được datetime; giữ nguyên tiếng Việt
        checkpoint_text = json.dumps(tables, default=str, ensure_ascii=False, indent=2)

        # Lưu JSON trước để vẫn có dữ liệu nếu Excel ghi thất bại.
        checkpoint_path = output_directory / "checkpoint.json"  # ◄ tệp JSON dự phòng
        checkpoint_path.write_text(checkpoint_text, encoding="utf-8")  # ◄ ghi đè mỗi lần

        try:  # ◄ Excel có thể đang bị mở
            # Xuất các bảng dữ liệu thành một tệp Excel.
            export_excel(output_directory / "report.xlsx", tables)  # ◄ ghi báo cáo Excel

        except PermissionError:  # ◄ không có quyền ghi hoặc tệp bị khóa
            # Không khẳng định CSV đã có nếu chưa chạy giai đoạn đo.
            # ◄ chỉ cảnh báo, bài đo vẫn tiếp tục
            print("Không ghi được report.xlsx. Hãy đóng tệp Excel và kiểm tra quyền ghi. checkpoint.json đã được lưu.", flush=True)
```

Mỗi lần gọi ghi lại toàn bộ dữ liệu tích lũy. Với `excel_samples` lớn hoặc nhiều phase, thời gian ghi giữa các phase sẽ dài dần, nhưng không tính vào số đo.

### Dòng 777–796 — Vòng ngoài: từng mức capacity, chuẩn bị thao tác

```python
    try:  # ◄ bao cả bài đo để luôn lưu được báo cáo
        # Bắt đầu luồng giám sát nếu cấu hình cho phép.
        monitor.start()  # ◄ bật giám sát
        # Thử từng mức giới hạn đồng thời theo đúng thứ tự cấu hình.
        for capacity in capacities:  # ◄ thử từng mức theo thứ tự đã ghi
            # Tất cả luồng của mức này dùng chung đối tượng DB này.
            database = make_database(capacity)  # ◄ semaphore mới đúng bằng mức này

            # Nếu không đặt số luồng riêng, dùng bằng capacity.
            workers = capacity if config.workers is None else config.workers  # ◄ số luồng phát tải

            # Có hàm chọn thao tác riêng thì bỏ phần tra cứu Users.
            if operation_factory is not None:  # ◄ người gọi đưa thao tác riêng

                # Tạo hàm thao tác dành cho đối tượng DB hiện tại.
                # ◄ tạo thao tác gắn với db của mức này
                operation = operation_factory(database, config)

                # Phát hiện sớm trường hợp trả về sai kiểu dữ liệu.
                if not callable(operation):  # ◄ phải là thứ gọi được
                    raise TypeError("operation_factory phải trả về một hàm")  # ◄ sai thì báo lỗi
```

### Dòng 798–823 — Preflight cho thao tác có sẵn: kiểm tra từng trang

```python
            else:
                # Danh sách ID phục vụ bài thử vừa xem danh sách, vừa xem chi tiết người dùng.
                user_ids = []  # ◄ ID người dùng thu được, dùng cho mixed

                # Nếu không chọn ping, cần kiểm tra dữ liệu trước khi tạo tải.
                if config.scenario != "ping":  # ◄ ping không cần dữ liệu

                    # Kiểm tra từng trang trước khi tạo tải. Có thể thay hàm operation_factory để lấy danh sách người dùng từ bảng khác, nhưng bài thử này chỉ dùng bảng Users có sẵn.
                    for page in pages:  # ◄ kiểm tra từng trang sẽ dùng
                        # ◄ gọi thật procedure lấy danh sách
                        check = database.list_users_page( page, config.page_size)

                        # Yêu cầu trang có dữ liệu.
                        # ◄ lỗi, hoặc trang rỗng
                        if (check.get("success") is not True or not check.get("users")):
                            diagnostics.append({  # ◄ ghi lý do
                                "component": "preflight",
                                "code": (  # ◄ mã lỗi nếu gọi hỏng, EMPTY_PAGE nếu chạy được mà rỗng
                                    check.get("code", "QUERY_FAILED")
                                    if check.get("success") is not True
                                    else "EMPTY_PAGE"
                                ),
                                "detail": f"Trang {page} lỗi hoặc rỗng; dừng bài thử danh sách người dùng.",
                            })
                            return  # ◄ bỏ cả bài đo; khối finally vẫn lưu báo cáo

                        # Lấy ID để các luồng có thể chọn xem chi tiết.
                        # ◄ lấy UserId của mọi người trong trang
                        user_ids.extend(user["UserId"] for user in check["users"])
```

Khi preflight thất bại, màn hình chỉ in dòng "Kết quả: ..." mà không nói lỗi. Phải mở sheet `Diagnostics` để biết.

### Dòng 825–864 — `operation()` có sẵn: ping, list, mixed

```python
                def operation(rng):  # ◄ hàm mà các worker gọi lặp lại
                    """
                    Thực hiện một thao tác người dùng có sẵn.
                    """

                    # Lựa chọn ping chỉ chạy một truy vấn rất nhỏ.
                    if config.scenario == "ping":  # ◄ kịch bản nhẹ nhất
                        # ◄ chạy SELECT 1 ở chế độ autocommit, không transaction
                        result = database._execute_query("SELECT 1 AS Ping",transactional=False,)

                        # Giữ cách đọc kết quả của lớp DB hiện tại.
                        # ◄ số dòng là 1 nếu thành công, 0 nếu lỗi
                        return ("ping", result, len(result.get("data", [])))

                    # Khi chọn mixed, mỗi lượt có xác suất 50% thực hiện thao tác xem chi tiết.
                    # ◄ mixed: tung đồng xu 50%
                    if (config.scenario == "mixed" and rng.random() < 0.5):
                        # Bảo vệ trường hợp danh sách ID bị rỗng.
                        if not user_ids:  # ◄ không có ID nào để xem
                            # ◄ coi là thất bại
                            return ("get", {"success": False, "code": "NO_TEST_USER"}, 0)

                        # Chọn một ID trong dữ liệu đã kiểm tra.
                        user_id = rng.choice(user_ids)  # ◄ chọn một người dùng
                        # Thực hiện một lần xem chi tiết người dùng.
                        result = database.get_user(user_id=user_id)  # ◄ gọi procedure lấy chi tiết

                        # Có thể dữ liệu đã bị xóa sau bước kiểm tra.
                        # ◄ chạy được nhưng không thấy người này
                        if (result.get("success") and not result.get("user")):
                            # ◄ tạo dict mới đánh dấu thất bại
                            result = dict(result, success=False, code="EXPECTED_USER_MISSING")

                        # Có người dùng thì tính một dòng; không có là 0.
                        # ◄ bool của user đổi thành 1 hoặc 0
                        return ("get", result, int(bool(result.get("user"))))

                    # Lựa chọn list, hoặc nửa còn lại của mixed, thực hiện lấy một trang người dùng.
                    page = rng.choice(pages)  # ◄ chọn một trang trong danh sách
                    result = database.list_users_page(page, config.page_size)  # ◄ lấy trang đó

                    # Đánh dấu nếu trang kỳ vọng có dữ liệu lại rỗng.
                    # ◄ trang đáng lẽ có dữ liệu lại rỗng
                    if (result.get("success") and not result.get("users")):
                        # ◄ đánh dấu thất bại
                        result = dict(result, success=False, code="EXPECTED_PAGE_EMPTY")

                    # Một lần gọi lấy trang được tính một thao tác.
                    # ◄ tên, kết quả, số người nhận được
                    return ("list", result, len(result.get("users", [])))
```

`operation` là closure: hàm định nghĩa bên trong, nhớ được `database`, `config`, `user_ids`, `pages` của vòng hiện tại. `_execute_query`, `get_user`, `list_users_page` không ném lỗi CSDL ra ngoài mà trả dict có `success=False`, nên worker nhận biết thất bại qua khóa `success`.

### Dòng 866–893 — Gọi thử một lần trước khi tạo tải

```python
            # Gọi thử đúng thao tác đã chọn trước khi chạy nhiều luồng.
            # Lượt kiểm tra này không tính vào kết quả đo chính.
            # ◄ chạy đúng thao tác một lần, một luồng
            check_name, check_result, check_count = operation(random.Random(2026))

            # Bắt lỗi hợp đồng trả về của thao tác tự chọn.
            if not isinstance(check_name, str):  # ◄ kiểm tra đúng kiểu cho cả ba giá trị trả về
                raise TypeError("Tên thao tác phải là chuỗi")

            if not isinstance(check_result, dict):  # ◄ kết quả phải là dict
                raise TypeError("Kết quả thao tác phải là dictionary")

            if type(check_count) is not int or check_count < 0:  # ◄ số dòng là số nguyên không âm
                raise ValueError("Số dòng trả về phải là số nguyên không âm")

            # Không tạo tải nếu lần gọi kiểm tra đã thất bại.
            if check_result.get("success") is not True:  # ◄ chạy thử đã hỏng
                diagnostics.append({  # ◄ ghi lý do
                    "component": "preflight",
                    "operation": check_name,
                    "code": str(check_result.get("code", "QUERY_FAILED")),
                })
                return  # ◄ bỏ cả bài đo, không chỉ mức này

            # Ghi thao tác kiểm tra vào cấu hình để nhận diện bài thử.
            report_config.append({  # ◄ ghi vào sheet Config mức nào đã qua kiểm tra
                "setting": f"Kiểm_tra_trước_khi_chạy_capacity_{capacity}",
                "value": check_name,
            })
```

### Dòng 895–928 — Vòng các lần lặp: làm nóng rồi đo

```python
            # Cờ dùng để thoát các vòng lặp bên ngoài khi cần dừng.
            stop_levels = False  # ◄ bật lên khi cần dừng hết

            # Lặp lại bài đo để so sánh độ ổn định giữa các lần.
            for repeat in range(1, config.repeats + 1):  # ◄ lần 1 đến repeats

                # Mỗi lần gồm làm nóng trước, đo chính sau.
                # Làm nóng giúp các kết nối được tạo sẵn, dữ liệu được cache và các luồng được khởi tạo trước khi đo chính. Khi đó kết quả đo chính sẽ phản ánh đúng hơn khả năng chịu tải của cơ sở dữ liệu.
                phases = [  # ◄ hai giai đoạn của mỗi lần
                    ("warmup", config.warmup),
                    ("measure", config.seconds),
                ]

                # Thực hiện lần lượt hai giai đoạn.
                for phase, seconds in phases:  # ◄ warmup trước, measure sau

                    # Gắn nhãn cho các mẫu giám sát.
                    # ◄ để ảnh chụp máy chủ biết đang ở phase nào
                    monitor.label = f"capacity={capacity};repeat={repeat};phase={phase}"
                    # Hiển thị tiến độ ngay trên terminal.
                    # ◄ flush=True: in ra ngay
                    print(f"{phase}: capacity={capacity}, workers={workers}, repeat={repeat}", flush=True)

                    # Giao việc chạy nhiều luồng và đo thời gian cho hàm measure_phase đang có.
                    summary, samples = measure_phase(  # ◄ phát tải và đo
                        db=database,
                        operation=operation,
                        capacity=capacity,
                        workers=workers,
                        seconds=seconds,
                        repeat=repeat,
                        phase=phase,
                        max_samples=config.max_samples,
                        think_ms=config.think_ms,
                        stop_ms=config.stop_ms,
                    )
```

Mỗi lần gọi `measure_phase` dùng lại seed theo số thứ tự worker, nên các lần lặp và các mức đều sinh cùng chuỗi lựa chọn.

### Dòng 930–969 — Chấm điểm, lưu và quyết định dừng

```python
                    # Chỉ đánh giá ngưỡng p95 ở giai đoạn đo chính.
                    if phase == "measure":  # ◄ warmup không bị chấm
                        # Chỉ chấm tiếp nếu giai đoạn hoàn tất bình thường.
                        if summary["status"] == "COMPLETE":  # ◄ chỉ chấm khi không có sự cố
                            # Quy tắc của bộ thử: cần ít nhất 100 mẫu.
                            # ◄ dưới 100 lượt tốt thì p95 chưa đáng tin
                            if summary["successes"] < 100:
                                summary["status"] = ("INSUFFICIENT_SAMPLES")  # ◄ đánh dấu thiếu mẫu

                            # p95 là mốc thời gian mà khoảng 95%  thao tác thành công không vượt quá.
                            # ◄ chậm hơn ngưỡng
                            elif (summary["latency_p95_ms"] > config.p95_limit_ms):
                                summary["status"] = "P95_LIMIT"  # ◄ không đạt

                            # Đạt các điều kiện phía chương trình đo.
                            else:
                                summary["status"] = "PASS"  # ◄ đạt

                        # Lưu tổng hợp của giai đoạn đo chính.
                        summaries.append(summary)  # ◄ đưa vào bảng Summary
                    else:
                        # Lưu làm nóng riêng, không gộp vào đo chính.
                        warmups.append(summary)  # ◄ đưa vào bảng Warmup

                    # Tạo tên CSV riêng cho mức, lần lặp và giai đoạn.
                    # ◄ ví dụ 4_1_measure.csv
                    csv_path = output_directory / (f"{capacity}_{repeat}_{phase}.csv")
                    # CSV giữ toàn bộ mẫu đã thu được của giai đoạn.
                    write_csv(csv_path, samples)  # ◄ CSV giữ đủ mẫu

                    # Excel chỉ giữ một phần mẫu theo cấu hình.
                    raw_samples.extend(samples[:config.excel_samples])  # ◄ Excel chỉ giữ phần đầu

                    # Cập nhật báo cáo sau mỗi giai đoạn.
                    save_report()  # ◄ lưu ngay để không mất nếu bị ngắt

                    # In bảng tổng hợp để bạn theo dõi ngay.
                    print(json.dumps(summary, ensure_ascii=False), flush=True)  # ◄ in dòng tổng hợp

                    # Dừng nếu lỗi, chạm giới hạn mẫu hoặc không đạt ngưỡng.
                    if summary["status"] not in ("COMPLETE", "PASS"):  # ◄ mọi trạng thái xấu
                        stop_levels = True  # ◄ báo vòng ngoài dừng
                        break  # ◄ thoát vòng warmup/measure
```

Chỉ `COMPLETE` (warmup) và `PASS` (measure) mới được đi tiếp. `INSUFFICIENT_SAMPLES` cũng dừng hết các mức sau: nếu thao tác chậm hoặc `seconds` ngắn tới mức không đủ 100 lượt, hãy tăng `seconds`. Ngược lại, thao tác quá nhanh có thể chạm `max_samples` và dừng với `SAMPLE_CAP`; khi đó lần đo không được chấm.

### Dòng 971–1004 — Thoát vòng lặp, bắt lỗi, dọn dẹp

```python
                # Thoát vòng lặp các lần đo.
                if stop_levels:  # ◄ thoát vòng repeat
                    break

            # Thoát vòng các mức capacity và chỉ in thông báo một lần.
            if stop_levels:  # ◄ thoát vòng capacity
                # ◄ báo cho người chạy
                print("Dừng các lần đo tiếp theo. Xem trạng thái trong Summary hoặc Warmup, và thông tin trong Diagnostics.", flush=True)
                break

    except KeyboardInterrupt:  # ◄ Ctrl+C ngoài lúc measure_phase tự xử lý
        # Ghi nhận khi người chạy chủ động yêu cầu ngắt.
        diagnostics.append({  # ◄ ghi vào chẩn đoán
            "component": "runner",
            "code": "INTERRUPTED",
        })

    except Exception as exc:  # ◄ mọi lỗi khác
        # Chỉ ghi loại lỗi, tránh in nội dung có thể chứa thông tin đăng nhập.
        diagnostics.append({  # ◄ chỉ ghi tên lớp lỗi
            "component": "runner",
            "code": type(exc).__name__,
        })

        print("Bài kiểm thử gặp lỗi. Xem Diagnostics.", flush=True)  # ◄ báo có lỗi

    finally:  # ◄ luôn chạy, kể cả khi return ở preflight
        try:
            # Yêu cầu bộ giám sát dừng và hoàn tất việc dọn tài nguyên.
            monitor.close()  # ◄ dừng và chờ luồng giám sát
        finally:  # ◄ finally lồng: đóng giám sát lỗi vẫn lưu được
            # Vẫn thử lưu báo cáo kể cả khi đóng giám sát có lỗi. Lỗi ghi tệp khác PermissionError vẫn có thể phát sinh.
            save_report()  # ◄ ghi báo cáo lần cuối
            # In đường dẫn để mở thư mục kết quả.
            # ◄ in đường dẫn đầy đủ của thư mục kết quả
            print("Kết quả:", output_directory.resolve(), flush=True)
```

`make_database` cho giám sát (dòng 739) nằm ngoài `try`. Nếu nó ném lỗi (ví dụ chưa cài ODBC Driver), chương trình dừng với traceback và để lại một thư mục kết quả rỗng. Với lỗi bên trong `try`, chương trình không ném lại, nên mã thoát vẫn là 0.

### Dòng 1006–1033 — `main()`, khối `__main__` và ví dụ factory (docstring)

````python
def main():  # ◄ điểm chạy chuẩn
    """Bấm Run sẽ chạy cấu hình ở đầu tệp."""
    run_benchmark(CONFIG)  # ◄ chạy với CONFIG ở đầu tệp


if __name__ == '__main__':  # ◄ chỉ đúng khi chạy tệp trực tiếp, không đúng khi import

    # Ví dụ muốn đổi câu truy vấn thử, hãy tạo hàm operation_factory riêng và truyền vào run_benchmark. Nếu không, sẽ dùng lựa chọn có sẵn.
    def create_product_list_test(database, config):  # ◄ ví dụ operation_factory cho bảng hàng hóa
        """
        Ta cần hiểu rõ cách tạo hàm operation_factory. Nó phải nhận hai tham số: database và config, và trả về một hàm operation(rng).  
        Mỗi lần gọi operation(rng) sẽ thực hiện một thao tác thử nghiệm và trả về ba giá trị: tên thao tác, kết quả (dạng dict), và số dòng dữ liệu trả về.
        Hình dung:
        - create_operation() chuẩn bị bản hướng dẫn công việc.
        - operation() thực hiện một lượt công việc theo bản hướng dẫn đó.
        ```python
        def create_operation(database, config):
            # Chạy một lần khi chuẩn bị mỗi mức capacity.

            def operation(rng):
                # Chạy nhiều lần trong các luồng.
                ...
                return ten_thao_tac, ket_qua, so_dong

            return operation.
        ```
        """

````

### Dòng 1034–1070 — Ví dụ thao tác tự viết và lời gọi chạy

```python
        # Câu truy vấn cố định của bài thử.
        # ORDER BY giúp xác định rõ thứ tự lấy dữ liệu.
        # ◄ truy vấn của ví dụ: 50 sản phẩm đầu theo mã
        query = """
            SELECT TOP (50)
                ProductId,
                ProductName,
                Quantity
            FROM dbo.Products
            ORDER BY ProductId;
        """

        def operation(rng):  # ◄ thao tác worker sẽ gọi
            # Tạo một số ngẫu nhiên để sử dụng trong truy vấn.
            random_number = rng.randint(1, 100)  # ◄ ví dụ dùng rng; số này chưa được dùng
            # Hoặc có thể dùng random_number để thay đổi truy vấn, ví dụ: thêm điều kiện WHERE hoặc ORDER BY ngẫu nhiên.

            # Thực hiện một lần lấy danh sách hàng hóa.
            # ◄ chạy truy vấn, không transaction
            result = database._execute_query(query, transactional=False)

            # Lấy các dòng trả về theo hợp đồng của lớp cơ sở dữ liệu.
            rows = result.get("data") or []  # ◄ lấy các dòng; None thì thành danh sách rỗng

            # Không coi trang rỗng là đại diện cho tải danh sách có dữ liệu.
            if result.get("success") is True and not rows:  # ◄ chạy được mà không có dòng nào
                result = dict(  # ◄ đổi thành thất bại
                    result,
                    success=False,
                    code="EXPECTED_PRODUCTS_MISSING",
                )

            # Trả đúng ba thành phần mà measure_phase yêu cầu.
            return "danh_sach_hang_hoa", result, len(rows)  # ◄ đúng ba thành phần

        return operation  # ◄ factory trả về thao tác
    # Sau khi tạo hàm operation_factory, hãy truyền nó vào run_benchmark. Nếu không, sẽ dùng lựa chọn có sẵn.
    # run_benchmark(CONFIG, operation_factory=create_stock_report_test)
    main()  # ◄ chạy bài đo; ví dụ ở trên không được dùng
```

Hàm `create_product_list_test` được định nghĩa nhưng không được truyền vào đâu. Dòng 1069 (đang bị chú thích) gọi `create_stock_report_test`, một tên **không tồn tại**: bỏ dấu `#` sẽ bị `NameError`. Muốn đo ví dụ này, thay dòng `main()` bằng:

`run_benchmark(CONFIG, operation_factory=create_product_list_test)`

Ví dụ cần bảng `dbo.Products`; không có bảng thì lần gọi thử thất bại và không tạo tải. Docstring ở dòng 1022–1030 dùng tên `create_operation` chỉ để minh họa.

**Tóm tắt luồng chạy**

- `main()` → `run_benchmark(CONFIG)` → `validate_config()` → hỏi mật khẩu nếu thiếu → tạo thư mục kết quả.
- Bật `Monitor` (luồng riêng, kết nối riêng).
- Với mỗi capacity: tạo `MyDatabase` → preflight (kiểm tra trang, gọi thử một lần).
- Với mỗi lần lặp: `measure_phase()` cho `warmup`, rồi cho `measure`.
- Trong `measure_phase()`: các worker chờ ở `Barrier` → lặp gọi `operation(rng)` → gom số đo → tổng hợp p50/p95/p99.
- Sau mỗi phase: chấm trạng thái, ghi CSV, `save_report()`; trạng thái xấu thì dừng mọi mức còn lại.
- Cuối cùng: đóng `Monitor`, lưu báo cáo lần cuối, in đường dẫn.

**Lưu ý khi sửa tệp này**

- Thêm khóa vào `CONFIG` thì thêm kiểm tra trong `validate_config()`; nếu khóa bí mật thì thêm vào `SECRET_KEYS`, nếu không nó sẽ nằm trong báo cáo.
- Thao tác tự viết không được mở hai cursor lồng nhau (bị `DatabaseReentrantCall`), và nên trả dict có `success` đúng kiểu `True`, vì dòng 331 so bằng `is True`.
- Đừng chạy vào CSDL đang phục vụ người dùng: đây là tải thật, liên tục.
