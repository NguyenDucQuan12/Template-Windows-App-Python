# Cấu hình kết nối CSDL: theo người dùng và theo máy

Hai tệp này trả lời một câu hỏi: lúc khởi động, phần mềm lấy tên máy chủ, tên CSDL, tài khoản và mật khẩu SQL Server ở đâu, khi trong mã nguồn không được phép có mật khẩu nào. `db_config.py` gom mọi nguồn cấu hình thành một đối tượng `DatabaseSettings` duy nhất theo một thứ tự ưu tiên cố định. `db_machine_config.py` lo riêng nguồn "tệp dùng chung cho cả máy" trong `%PROGRAMDATA%` và ba lệnh dòng lệnh dành cho quản trị viên: `--provision-db`, `--show-machine-db`, `--remove-machine-db`.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/services/db_config.py`](../../src/services/db_config.py) | 431 | Lớp `DatabaseSettings`: nạp, trộn, kiểm tra và lưu thông số kết nối |
| [`src/services/db_machine_config.py`](../../src/services/db_machine_config.py) | 596 | Tệp cấu hình chung của máy (DPAPI phạm vi máy, quyền NTFS, kiểm tra chủ sở hữu) và lệnh `--provision-db` |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-26. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

**Thứ tự ưu tiên thật sự trong mã** (theo dòng 168–211 của `db_config.py`; bậc cao ghi đè bậc thấp):

| Bậc | Nguồn | Nằm ở đâu | Ai tạo | Mật khẩu |
|---|---|---|---|---|
| 1 (thấp nhất) | Giá trị mặc định của `DatabaseSettings` | trong mã nguồn | lập trình viên | không có |
| 2 | Tệp mặc định đi kèm | `<thư mục cài đặt>/data/database.json` | người đóng gói | luôn bị bỏ qua |
| 3 | Cấu hình nhúng trong exe | module `core/_embedded_db.py`, do `src/services/db_embedded_config.py` sinh | người đóng gói | mã hóa, khóa nằm trong exe |
| 4 | Tệp chung của máy | `%PROGRAMDATA%\DucQuan\database.json` | quản trị viên, lệnh `--provision-db` | DPAPI phạm vi máy |
| 5 | Tệp của người dùng | `%APPDATA%\DucQuan\data\database.json` | hộp thoại "Cấu hình kết nối cơ sở dữ liệu" | DPAPI phạm vi tài khoản Windows |
| 6 (cao nhất) | Biến môi trường / tệp `.env` | `DB_SERVER`, `DB_USER`, `DB_PASSWORD`... | người dùng, lập trình viên | dạng thường hoặc `dpapi:...` |

Khi bậc 3 hoặc bậc 4 được tạo kèm `--lock` (cấu hình bị "khóa"), bậc 5 và bậc 6 bị bỏ qua hoàn toàn. Tài liệu này không giải thích `db_embedded_config.py`, chỉ nhắc tới các hàm của nó mà `db_config.py` gọi.

---

## `src/services/db_config.py`

**Vai trò.** Định nghĩa `DatabaseSettings`, một lớp dữ liệu bất biến chứa 12 thông số kết nối, cùng các hàm đọc từng nguồn cấu hình rồi trộn chúng lại. `src/main.py` gọi `DatabaseSettings.load_draft()` trong `run_app()` (và trong `App.__init__` khi `App` được tạo mà không truyền sẵn cấu hình), sau đó đưa kết quả cho `MyDatabase.from_settings()` của `src/services/database_service.py`. Hộp thoại `src/gui/db_setup_dialog.py` gọi `save()`, `local_config_path()` và `environment_overrides()`. `src/main.py` còn gọi `configuration_locked()` trong `open_database_setup()` và lúc tạo màn hình đăng nhập để quyết định có cho người dùng tự cấu hình hay không. Tệp dựa vào `src/core/env.py` (tệp `.env`), `src/core/paths.py` (vị trí tệp), `src/utils/secret_box.py` (mã hóa DPAPI), `src/services/db_embedded_config.py` và `src/services/db_machine_config.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring đầu tệp | 1–45 | Liệt kê các nguồn cấu hình và cách dùng |
| Import, hằng nội bộ | 46–66 | Thư viện và các hằng `_SECRET_*`, `_TRUE_VALUES`, `_FALSE_VALUES` |
| `DatabaseConfigError`, `DatabaseNotConfiguredError` | 69–74 | Hai lớp lỗi cấu hình |
| `DatabaseSettings` (các trường) | 77–92 | 12 thông số kết nối và giá trị mặc định |
| `DatabaseSettings.validated()` | 95–112 | Kiểm tra thông số, trả về chính đối tượng |
| `DatabaseSettings.to_database_kwargs()` | 114–129 | Đổi thành tham số cho `MyDatabase(...)` |
| `DatabaseSettings.local_config_path()` | 132–135 | Đường dẫn tệp của người dùng trong `%APPDATA%` |
| `DatabaseSettings.load()` | 137–148 | Nạp cấu hình, có lỗi thì ném ngoại lệ |
| `DatabaseSettings.load_draft()` | 150–227 | Nạp và trộn mọi nguồn, không ném lỗi |
| `DatabaseSettings.save()` | 229–241 | Ghi tệp của người dùng, mật khẩu được mã hóa |
| `_FIELD_TYPES`, `_ENVIRONMENT_NAMES` | 244–258 | Kiểu của từng trường; biến môi trường ứng với từng trường |
| `environment_overrides()`, `_same_file()` | 261–273 | Tên các biến `DB_*` đang được đặt; so hai đường dẫn |
| `_convert()`, `_convert_all()` | 276–318 | Ép kiểu giá trị đọc từ tệp/biến môi trường |
| `_read_environment()` | 321–337 | Đọc nguồn biến môi trường |
| `settings_from_mapping()`, `configuration_locked()` | 340–358 | Tạo cấu hình từ dict; hỏi cấu hình có bị khóa không |
| `_read_embedded()` | 361–370 | Đọc nguồn nhúng trong exe |
| `_read_machine_file()` | 373–396 | Đọc nguồn tệp chung của máy |
| `_read_config_file()` | 399–431 | Đọc một tệp `database.json` (đi kèm hoặc của người dùng) |

### Dòng 1–33 — Docstring đầu tệp: các nguồn cấu hình

```python
# ◄ chuỗi tài liệu của cả module: không chạy, chỉ để người đọc mã và hàm help() xem
"""
Cấu trúc kết nối cơ sở dữ liệu của ứng dụng.

Toàn bộ thông số kết nối được gom vào MỘT đối tượng `DatabaseSettings`. Trong mã nguồn KHÔNG có
tài khoản hay mật khẩu nào: chúng chỉ tồn tại trên từng máy, ở các nguồn sau (nguồn trên ghi đè
nguồn dưới):

  1. Biến môi trường / tệp .env đặt cạnh chương trình (xem core/env.py và tệp .env.example):
     DB_PASSWORD có thể viết dạng đã mã hóa "dpapi:..." (tạo bằng: python -m utils.secret_box).

  2. Tệp của TỪNG MÁY:  %APPDATA%/<APP_FOLDER_DATA>/data/database.json
     Do hộp thoại "Cấu hình kết nối cơ sở dữ liệu" của chương trình ghi ra (tự mở ở lần chạy đầu
     tiên, hoặc từ liên kết trên màn hình đăng nhập). Mật khẩu trong tệp được mã hóa bằng Windows
     DPAPI; nếu ai đó sửa tay và viết mật khẩu dạng thường thì lần chạy kế tiếp nó tự được mã hóa.

  2a. Cấu hình NHÚNG SẴN TRONG EXE (tùy chọn 2 - client chỉ tải exe về là dùng, không hỏi gì):
     tạo trên máy lập trình trước khi đóng gói bằng
        tools/embed_db_config.py   (sửa khối THÔNG SỐ ở đầu tệp rồi chạy; xem docs/HUONG_DAN_KHOA_BI_MAT.md)
    Không có cấu hình nhúng -> tùy chọn 1: hộp thoại hỏi người dùng ở lần chạy đầu rồi lưu vào
     tệp của từng máy (mục 2).

  2b. Tệp DÙNG CHUNG CHO CẢ MÁY:  %PROGRAMDATA%/<APP_FOLDER_DATA>/database.json  (tùy chọn)
     Do quản trị viên tạo bằng lệnh  DucQuan.exe --provision-db <tệp nguồn> [--lock]
     (xem services/db_machine_config.py). Mật khẩu mã hóa DPAPI phạm vi MÁY nên mọi tài khoản
     Windows trên máy tự kết nối được mà KHÔNG cần biết mật khẩu. Có "locked": true thì tệp của
     từng người dùng (mục 2) bị bỏ qua.
  3. Tệp MẶC ĐỊNH đi kèm chương trình:  <thư mục cài đặt hoặc dự án>/data/database.json  (tùy chọn)
     Chỉ dùng cho thông tin KHÔNG bí mật để đỡ phải nhập trên từng máy, ví dụ:
        { "server": "MAYCHU\\\\SQLEXPRESS", "database": "DucQuanApp", "auth_mode": "windows" }
     Mật khẩu ghi trong tệp này luôn BỊ BỎ QUA (tệp có thể bị đóng gói vào exe hoặc đưa lên git).
  4. Giá trị mặc định của dự án mẫu: máy chủ localhost, cơ sở dữ liệu DucQuanApp.

Chưa có nguồn 1-3 nào -> `load()` ném DatabaseNotConfiguredError và chương trình mở hộp thoại cấu hình.
```

Docstring liệt kê các nguồn từ ưu tiên cao xuống thấp. Có ba điểm cần đọc cho đúng với mã bên dưới:

- **Mục 2a và 2b.** Trong mã (dòng 184–194), tệp chung của máy (2b) được đọc **sau** cấu hình nhúng (2a) nên nó ghi đè cấu hình nhúng. Thứ tự đúng từ cao xuống thấp là: 1 → 2 → 2b → 2a → 3 → 4.
- **Mục 2 "tệp của TỪNG MÁY".** `%APPDATA%` là thư mục riêng của từng tài khoản Windows, nên chính xác hơn đây là tệp của từng người dùng trên máy. Mật khẩu trong tệp cũng chỉ tài khoản Windows đó giải mã được.
- **Dòng 29.** Docstring là chuỗi thường (không có tiền tố `r`), nên bốn dấu `\\\\` trong mã là hai dấu `\\` trong chuỗi, tức là cách JSON viết một dấu gạch ngược: tên máy chủ thật là `MAYCHU\SQLEXPRESS`.

DPAPI (Data Protection API) là dịch vụ mã hóa có sẵn của Windows: chương trình đưa dữ liệu cho Windows mã hóa bằng khóa gắn với tài khoản Windows (hoặc với máy) và không phải tự giữ khóa.

### Dòng 35–45 — Docstring đầu tệp: cách dùng và hai loại kết nối

```python
Cách dùng (xem main.run_app):

    settings = DatabaseSettings.load()
    database = MyDatabase.from_settings(settings)      # tạo MỘT lần, truyền cho mọi trang

Phân biệt hai loại kết nối trong dự án:
- `MyDatabase` (services/database_service.py): CSDL của chính ứng dụng (tài khoản, phiên đăng nhập).
  Mỗi thao tác mượn một connection từ ODBC pool, số connection đồng thời bị giới hạn bằng semaphore.
- `SqlServerSession` (services/sql_server_session.py): kết nối quản trị tới máy chủ SQL bất kỳ do
  người dùng nhập ở trang "Cơ sở dữ liệu" (sao lưu, khôi phục, kiểm tra...).
"""
```

Ví dụ trong docstring dùng `load()`, nhưng `run_app()` trong `src/main.py` thực tế gọi `load_draft()` để không bị ném lỗi và còn có bản nháp điền sẵn vào hộp thoại. `load()` chỉ được gọi ở đoạn chạy thử `if __name__ == "__main__"` của `src/gui/home_window.py`, `src/services/database_service.py` và trong các bài kiểm thử. `DatabaseSettings` chỉ phục vụ `MyDatabase`; trang "Cơ sở dữ liệu" có phiên kết nối riêng và không đọc tệp này.

### Dòng 46–61 — Import và logger

```python
# ◄ từ đây mọi chú thích kiểu được giữ ở dạng chuỗi, chưa tính ngay: viết được kiểu của chính lớp đang định nghĩa
from __future__ import annotations

import json                                  # ◄ đọc lại tệp JSON thô khi mật khẩu của tệp chung không giải mã được (dòng 385–386)
import logging                               # ◄ ghi log thông tin và cảnh báo
import os                                    # ◄ os.environ (biến môi trường), os.path, kiểu os.PathLike
# ◄ dataclass: tự sinh __init__/__repr__/__eq__ từ danh sách trường; field: tinh chỉnh một trường
# ◄ asdict: đổi đối tượng thành dict để ghi JSON; replace: tạo bản sao với vài trường đổi giá trị
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path                     # ◄ đường dẫn dạng đối tượng, nối bằng toán tử /
from typing import Any, Dict, List, Mapping, Optional, Tuple, Union   # ◄ các tên chỉ dùng trong chú thích kiểu

from core.env import decode_secret, load_env_files     # ◄ giải mã giá trị "dpapi:..." và nạp tệp .env (src/core/env.py)
from core.paths import data_path, shipped_data_path    # ◄ vị trí tệp trong %APPDATA% và tệp mặc định đi kèm (src/core/paths.py)
from services import db_embedded_config, db_machine_config   # ◄ hai nguồn cấu hình do người đóng gói/quản trị viên cấp
from utils.constants import FILE_PATH                  # ◄ FILE_PATH["DATABASE_CONFIG"] là tên tệp "database.json"
# ◄ đọc/ghi tệp JSON có trường bí mật được mã hóa bằng Windows DPAPI (src/utils/secret_box.py)
from utils.secret_box import SecretUnavailableError, load_protected_json, save_protected_json

logger = logging.getLogger(__name__)         # ◄ logger tên "services.db_config", dùng chung cấu hình log đặt ở src/main.py
```

`db_config.py` nhập `db_machine_config` ngay ở đầu tệp. Chiều ngược lại (`db_machine_config.py` cần `settings_from_mapping` của tệp này) được nhập muộn bên trong hàm `provision_from_file()` để hai module không nhập vòng tròn lẫn nhau.

### Dòng 63–74 — Hằng nội bộ và hai lớp lỗi

```python
# ◄ "mục đích" trộn vào DPAPI: chuỗi mã hóa cho cấu hình CSDL không giải mã được bằng mục đích khác (ví dụ của .env)
_SECRET_PURPOSE = "DatabaseConfig"
_SECRET_FIELDS = ("password",)                 # ◄ các trường phải mã hóa khi ghi tệp; dấu phẩy cuối để thành tuple một phần tử
_TRUE_VALUES = {"1", "true", "yes", "y", "on"}       # ◄ các cách viết "bật" được chấp nhận cho trường kiểu bool
_FALSE_VALUES = {"0", "false", "no", "n", "off"}     # ◄ các cách viết "tắt"


class DatabaseConfigError(ValueError):         # ◄ lỗi "cấu hình sai"; kế thừa ValueError nên nơi nào bắt ValueError cũng bắt được
    """Thông số kết nối cơ sở dữ liệu không hợp lệ (thông báo hiển thị được cho người dùng)."""


class DatabaseNotConfiguredError(DatabaseConfigError):   # ◄ trường hợp riêng: chưa có nguồn cấu hình nào (lần chạy đầu)
    """Máy này chưa được cấu hình kết nối cơ sở dữ liệu (lần chạy đầu tiên)."""
```

Hàm `open_database_setup()` của `src/main.py` phân biệt hai lớp lỗi để chọn lời nhắc: `DatabaseNotConfiguredError` thì hiện "Máy này chưa được cấu hình...", lỗi còn lại thì hiện "Cấu hình kết nối hiện tại chưa dùng được: ...". Nội dung của ngoại lệ được đưa thẳng lên giao diện, vì vậy mọi thông báo trong tệp này viết bằng tiếng Việt và không chứa mật khẩu.

### Dòng 77–92 — `DatabaseSettings`: 12 thông số kết nối

```python
# ◄ decorator @dataclass sinh sẵn __init__, __repr__, __eq__ từ các trường khai báo bên dưới
# ◄ frozen=True làm đối tượng bất biến: gán lại một trường sẽ ném FrozenInstanceError, muốn đổi phải tạo bản sao bằng replace()
@dataclass(frozen=True)
class DatabaseSettings:
    """Thông số kết nối tới cơ sở dữ liệu của ứng dụng."""

    server: str = "localhost"                  # ◄ tên máy chủ hoặc instance SQL Server, ví dụ MAYCHU\SQLEXPRESS
    database: str = "DucQuanApp"               # ◄ tên CSDL của ứng dụng
    # ◄ cách đăng nhập: "sql" cần username + password; "windows" dùng tài khoản Windows đang đăng nhập
    auth_mode: str = "sql"                                       # "sql" hoặc "windows"
    # ◄ tên đăng nhập SQL; Optional[str] nghĩa là "chuỗi hoặc None"
    username: Optional[str] = None                               # Không có mặc định: nhập trên từng máy
    # ◄ field(repr=False): mật khẩu không xuất hiện khi in đối tượng, tránh lọt vào log
    password: Optional[str] = field(default=None, repr=False)    # Không bao giờ nằm trong mã nguồn
    # ◄ tên ODBC Driver muốn ép dùng, ví dụ "ODBC Driver 18 for SQL Server"
    driver: Optional[str] = None                                 # None = ODBC Driver mới nhất trên máy
    trust_server_certificate: bool = True      # ◄ True: chấp nhận chứng chỉ tự ký của máy chủ nội bộ (TrustServerCertificate=yes)
    connect_timeout: int = 5                                     # giây chờ thiết lập kết nối
    query_timeout: int = 15                                      # giây chờ một truy vấn
    # ◄ giới hạn của semaphore trong MyDatabase: nhiều nhất bấy nhiêu luồng cùng giữ connection
    max_concurrent_connections: int = 4                          # số connection đồng thời tối đa
    # ◄ quá thời gian này mà chưa tới lượt thì thao tác báo lỗi CAPACITY_TIMEOUT
    acquire_timeout: float = 10                                  # giây chờ tới lượt dùng connection
    # ◄ tên này giúp lọc kết nối của phần mềm trong sys.dm_exec_sessions
    application_name: str = "DucQuanApp"                         # hiện ở program_name trên SQL Server
```

**Vì sao viết như vậy.** Đối tượng bất biến an toàn khi nhiều nơi cùng giữ: `src/main.py`, hộp thoại cấu hình và `MyDatabase` không thể vô tình sửa cấu hình của nhau. Mọi trường đều có giá trị mặc định nên `DatabaseSettings()` luôn tạo được; đó cũng là bậc 1 (thấp nhất) trong thứ tự ưu tiên. `username` và `password` cố ý không có mặc định: thiếu chúng ở chế độ `"sql"` thì `validated()` báo lỗi và hộp thoại cấu hình mở ra.

### Dòng 94–112 — `validated()`: kiểm tra thông số

```python
    # ------------------------------------------------------------------ kiểm tra
    def validated(self) -> "DatabaseSettings":
        """Trả về chính nó nếu hợp lệ, ngược lại ném DatabaseConfigError."""
        if not isinstance(self.server, str) or not self.server.strip():       # ◄ server phải là chuỗi và không chỉ toàn khoảng trắng
            raise DatabaseConfigError("Thiếu tên máy chủ SQL Server (server)")
        if not isinstance(self.database, str) or not self.database.strip():   # ◄ tương tự với tên CSDL
            raise DatabaseConfigError("Thiếu tên cơ sở dữ liệu (database)")
        if self.auth_mode not in ("sql", "windows"):                          # ◄ chỉ có hai cách đăng nhập
            raise DatabaseConfigError("auth_mode phải là 'sql' hoặc 'windows'")
        # ◄ đăng nhập SQL mà thiếu tên hoặc thiếu mật khẩu (None hay chuỗi rỗng) thì không thể kết nối
        if self.auth_mode == "sql" and (not self.username or not self.password):
            raise DatabaseConfigError(
                "Chế độ đăng nhập SQL cần cả tên đăng nhập và mật khẩu (chưa được cấu hình trên máy này)")
        for name in ("connect_timeout", "query_timeout", "max_concurrent_connections"):   # ◄ ba trường số nguyên dùng chung một phép kiểm
            value = getattr(self, name)                                       # ◄ lấy giá trị của trường theo tên
            # ◄ dùng type(...) is not int thay cho isinstance để loại cả True/False (bool là lớp con của int)
            if type(value) is not int or value < 1:  # pylint: disable=unidiomatic-typecheck
                raise DatabaseConfigError(f"{name} phải là số nguyên dương")
        # ◄ acquire_timeout nhận cả số nguyên lẫn số thực, miễn là lớn hơn 0
        if not isinstance(self.acquire_timeout, (int, float)) or self.acquire_timeout <= 0:
            raise DatabaseConfigError("acquire_timeout phải là số dương")
        return self                                                           # ◄ trả lại chính nó để viết nối: replace(...).validated()
```

Hàm này là chốt chặn dùng chung: `load_draft()` gọi sau khi trộn các nguồn (dòng 224), `save()` gọi trước khi ghi tệp (dòng 235), `settings_from_mapping()` gọi cho tệp nguồn của `--provision-db` (dòng 349), và `collect()` của `src/gui/db_setup_dialog.py` gọi cho dữ liệu người dùng vừa nhập.

Giới hạn cần biết: phép kiểm `acquire_timeout <= 0` để lọt hai giá trị đặc biệt `inf` và `nan` (ví dụ đặt `DB_ACQUIRE_TIMEOUT=inf`). `MyDatabase` thì từ chối chúng (`_init_concurrency` trong `src/utils/db_concurrency.py` đòi số hữu hạn), nên khi đó `run_app()` báo "Không thể khởi động phần mềm" thay vì mở hộp thoại cấu hình.

### Dòng 114–129 — `to_database_kwargs()`: đổi thành tham số của `MyDatabase`

```python
    def to_database_kwargs(self) -> Dict[str, Any]:
        """Tham số để khởi tạo MyDatabase(**kwargs)."""
        use_sql_login = self.auth_mode == "sql"                    # ◄ True khi đăng nhập bằng tài khoản SQL
        return {                                                   # ◄ tên khóa trùng tên tham số của MyDatabase.__init__
            "server_name": self.server,
            "database_name": self.database,
            "user_name": self.username if use_sql_login else "",   # ◄ chuỗi rỗng là tín hiệu "dùng tài khoản Windows" cho MyDatabase
            "password": self.password if use_sql_login else None,  # ◄ chế độ Windows không gửi mật khẩu
            "connect_timeout": self.connect_timeout,
            "query_timeout": self.query_timeout,
            "trust_server_certificate": self.trust_server_certificate,
            "max_concurrent_connections": self.max_concurrent_connections,
            "acquire_timeout": self.acquire_timeout,
            "driver": self.driver,
            "application_name": self.application_name,
        }
```

Nơi gọi duy nhất là `MyDatabase.from_settings()` trong `src/services/database_service.py`: `cls(**settings.to_database_kwargs())`.

**Vì sao là `""` chứ không phải `None`.** Trong `MyDatabase.__init__`, `user_name=None` có nghĩa "tự đọc `DB_USER`/`DB_PASSWORD` từ biến môi trường", còn `user_name=""` có nghĩa "chủ động đăng nhập bằng tài khoản Windows". Truyền chuỗi rỗng bảo đảm `MyDatabase` không tự lấy tài khoản từ biến môi trường sau lưng `DatabaseSettings`. Điều này quan trọng khi cấu hình bị khóa: biến môi trường đã bị `load_draft()` bỏ qua thì cũng không được lọt vào ở bước này.

### Dòng 131–148 — `local_config_path()` và `load()`

```python
    # ------------------------------------------------------------------- nạp/lưu
    @staticmethod                                        # ◄ hàm không cần self hay cls: gọi thẳng DatabaseSettings.local_config_path()
    def local_config_path() -> Path:
        """Tệp cấu hình của máy này (trong %APPDATA%), nơi hộp thoại cấu hình ghi thông số."""
        # ◄ %APPDATA%\DucQuan\data\database.json; for_write=True: luôn trả vị trí ghi được và tạo sẵn thư mục cha
        return data_path(FILE_PATH["DATABASE_CONFIG"], for_write=True)

    @classmethod                                         # ◄ nhận lớp (cls) thay cho đối tượng: dùng làm một "hàm tạo" khác
    def load(cls, config_path: Union[str, os.PathLike, None] = None,
             environ: Optional[Mapping[str, str]] = None) -> "DatabaseSettings":
        """
        Nạp thông số theo thứ tự ưu tiên: biến môi trường > tệp của máy > tệp mặc định đi kèm.
        Ném DatabaseNotConfiguredError nếu máy chưa được cấu hình, DatabaseConfigError nếu thông số
        không hợp lệ.
        """
        settings, problem = cls.load_draft(config_path, environ)   # ◄ mọi việc do load_draft làm; nhận về (thông số, lỗi hoặc None)
        if problem is not None:
            raise problem                                # ◄ có lỗi thì ném ra, không trả bản nháp
        return settings
```

`local_config_path()` được gọi ở dòng 171 (đọc), dòng 234 (ghi) và trong hàm khởi tạo của hộp thoại cấu hình (`src/gui/db_setup_dialog.py`). `data_path(..., for_write=True)` trong `src/core/paths.py` tạo thư mục `%APPDATA%\DucQuan\data` bằng `mkdir`; nếu không tạo được (hồ sơ người dùng chỉ đọc, thư mục `AppData` chuyển hướng lên mạng đang mất kết nối) thì lệnh đó ném `OSError`, và lỗi này đi xuyên qua cả `load_draft()` dù docstring của `load_draft()` ghi "KHÔNG ném lỗi".

Docstring của `load()` chỉ nhắc ba nguồn; thứ tự đầy đủ gồm sáu bậc như bảng ở đầu tài liệu.

### Dòng 150–178 — `load_draft()`: chữ ký, biến gom kết quả, tệp mặc định đi kèm

```python
    @classmethod
    # ◄ ba tham số đều tùy chọn và phục vụ kiểm thử; lúc chạy thật src/main.py gọi load_draft() không tham số
    def load_draft(cls, config_path: Union[str, os.PathLike, None] = None,
                   environ: Optional[Mapping[str, str]] = None,
                   machine_path: Union[str, os.PathLike, None] = None,
                   ) -> Tuple["DatabaseSettings", Optional[DatabaseConfigError]]:   # ◄ trả về một cặp: (thông số, lỗi hoặc None)
        """
        Như load() nhưng KHÔNG ném lỗi: trả về (thông số đọc được, lỗi hoặc None).
        Dùng cho hộp thoại cấu hình để điền sẵn những gì đã có kể cả khi cấu hình chưa đủ/chưa đúng.

        - config_path: chỉ định trực tiếp tệp của máy (dùng trong kiểm thử); khi đó bỏ qua tệp mặc định
          và tệp dùng chung (trừ khi truyền machine_path).
        - environ: bảng biến môi trường thay cho os.environ (dùng trong kiểm thử).
        - machine_path: chỉ định tệp dùng chung cho cả máy (mặc định %PROGRAMDATA%, dùng trong kiểm thử).
        """
        problems: List[DatabaseConfigError] = []     # ◄ gom lỗi của từng nguồn: các hàm _read_* chỉ thêm vào đây, không ném
        values: Dict[str, Any] = {}                  # ◄ thông số đã trộn; nguồn đọc sau ghi đè nguồn đọc trước bằng values.update()
        configured = False                           # ◄ đã có nguồn nào cho ít nhất một giá trị chưa (phân biệt "chưa cấu hình" với "cấu hình sai")

        if config_path:                              # ◄ nhánh kiểm thử: chỉ dùng tệp được chỉ định, bỏ qua tệp đi kèm
            local_path = Path(config_path)
        else:
            local_path = cls.local_config_path()     # ◄ tệp của người dùng trong %APPDATA%
            shipped_path = shipped_data_path(FILE_PATH["DATABASE_CONFIG"])   # ◄ tệp đi kèm chương trình, None nếu không có
            # ◄ _same_file: nếu phần mềm đặt ngay trong %APPDATA%\DucQuan thì hai đường dẫn là một tệp, không đọc nó hai lần
            if shipped_path is not None and not _same_file(shipped_path, local_path):
                shipped = _read_config_file(shipped_path, problems, shipped=True)   # ◄ shipped=True: mật khẩu trong tệp bị bỏ
                configured = configured or bool(shipped)     # ◄ bool({}) là False: tệp không có trường nào thì chưa tính là đã cấu hình
                values.update(shipped)               # ◄ bậc 2 vào trước, các nguồn sau ghi đè lên
            if machine_path is None:
                machine_path = db_machine_config.machine_config_path()      # ◄ %PROGRAMDATA%\DucQuan\database.json
```

Ba biến `problems`, `values`, `configured` đi xuyên suốt hàm. Các hàm đọc nguồn (`_read_config_file`, `_read_embedded`, `_read_machine_file`, `_read_environment`) đều nhận `problems` và chỉ **thêm** lỗi vào danh sách chứ không ném ngoại lệ. Nhờ vậy một nguồn hỏng không ngăn việc đọc các nguồn còn lại, và hộp thoại cấu hình vẫn có dữ liệu để điền sẵn.

`shipped_data_path()` (`src/core/paths.py`) tìm `data/database.json` cạnh tệp exe trước, rồi tới gói tài nguyên chỉ đọc của bản đóng gói.

### Dòng 180–211 — `load_draft()`: cấu hình nhúng, tệp chung của máy, tệp người dùng, biến môi trường

```python
        locked = False                               # ◄ thành True khi cấu hình nhúng hoặc tệp chung của máy bật "locked"
        # Tùy chọn 2: cấu hình nhúng sẵn trong exe lúc đóng gói (services/db_embedded_config.py).
        # Không có thì bỏ qua -> tùy chọn 1 (hộp thoại hỏi người dùng). Kiểm thử truyền config_path
        # nên không bị ảnh hưởng bởi cấu hình nhúng trên máy lập trình.
        if not config_path:
            embedded, locked = _read_embedded(problems)      # ◄ bậc 3: nhận (thông số nhúng, có khóa không)
            configured = configured or bool(embedded)
            values.update(embedded)                  # ◄ ghi đè tệp mặc định đi kèm

        # Tệp dùng chung cho cả máy (do quản trị viên cấp bằng --provision-db): ghi đè cấu hình nhúng
        if machine_path is not None:
            machine, machine_locked = _read_machine_file(Path(machine_path), problems)   # ◄ bậc 4
            locked = locked or machine_locked        # ◄ một trong hai nguồn khóa là đủ
            configured = configured or bool(machine)
            values.update(machine)                   # ◄ ghi đè cấu hình nhúng

        # Tệp của từng người dùng: bị bỏ qua khi quản trị viên đã KHÓA cấu hình chung
        if locked:
            logger.info("Cấu hình kết nối CSDL do quản trị viên khóa: bỏ qua %s", local_path)
        else:
            # ◄ bậc 5; shipped=False: mật khẩu viết dạng thường sẽ được mã hóa lại ngay trong tệp
            local = _read_config_file(local_path, problems, shipped=False)
            configured = configured or bool(local)
            values.update(local)

        # Biến môi trường / .env: người dùng tự đặt được nên cũng bị bỏ qua khi cấu hình chung bị khóa
        if not locked:
            if environ is None:                      # ◄ lúc chạy thật không ai truyền environ
                load_env_files()                     # ◄ nạp tệp .env vào os.environ (src/core/env.py); chỉ đọc tệp ở lần gọi đầu
                environ = os.environ
            from_environment = _read_environment(environ, problems)   # ◄ bậc 6: các biến DB_*
            configured = configured or bool(from_environment)
            values.update(from_environment)          # ◄ ghi đè mọi nguồn trước đó
```

Bốn đoạn có chung một khuôn: đọc nguồn → cập nhật `configured` → `values.update(...)`. `update` ghi đè các khóa trùng tên, nên nguồn đọc sau cùng thắng. Thứ tự các đoạn trong hàm chính là thứ tự ưu tiên của cả hệ thống.

- `if not config_path` (dòng 184) và `if machine_path is not None` (dòng 190): khi bài kiểm thử truyền `config_path`, cấu hình nhúng và tệp chung thật của máy không được đọc, nên kết quả kiểm thử không phụ thuộc vào máy đang chạy.
- Khi `locked` là True, cả tệp của người dùng lẫn biến môi trường đều bị bỏ. Người dùng thường tự tạo được hai nguồn này; nếu vẫn đọc thì "khóa" mất ý nghĩa. Phía giao diện, `open_database_setup()` trong `src/main.py` cũng không mở hộp thoại cấu hình khi `configuration_locked()` trả True mà chỉ báo "Hãy liên hệ quản trị viên".
- `load_env_files()` nạp tệp `.env` với `override=False`: biến môi trường thật của Windows thắng giá trị trong tệp `.env`.

### Dòng 213–227 — `load_draft()`: tạo đối tượng và chọn lỗi trả về

```python
        try:
            settings = replace(cls(), **values)      # ◄ lấy giá trị mặc định (bậc 1) rồi thay các trường có trong values
        except TypeError as exc:                     # ◄ phòng xa: values có khóa không phải tên trường (_convert_all vốn chỉ trả tên hợp lệ)
            return cls(), DatabaseConfigError(f"Thông số kết nối không hợp lệ: {exc}")

        if problems:
            return settings, problems[0]             # ◄ có nguồn bị lỗi: báo lỗi ĐẦU TIÊN, kèm bản nháp để hộp thoại điền sẵn
        if not configured:                           # ◄ không nguồn nào có dữ liệu: lần chạy đầu tiên trên máy
            return settings, DatabaseNotConfiguredError(
                "Máy này chưa được cấu hình kết nối cơ sở dữ liệu.")
        try:
            settings.validated()                     # ◄ đọc được hết nhưng vẫn có thể thiếu, ví dụ auth_mode "sql" mà chưa có mật khẩu
        except DatabaseConfigError as exc:
            return settings, exc
        return settings, None                        # ◄ None nghĩa là cấu hình dùng được
```

Thứ tự xét lỗi có chủ ý:

1. Có nguồn nào đọc lỗi thì báo lỗi ấy trước, vì người dùng cần biết tệp hỏng hay mật khẩu không giải mã được.
2. Không có lỗi nhưng cũng không có dữ liệu thì trả `DatabaseNotConfiguredError` (lần chạy đầu).
3. Có dữ liệu thì `validated()` kiểm tra xem đã đủ chưa.

Trong cả ba trường hợp `settings` vẫn được trả về để hộp thoại điền sẵn. `problems[0]` là lỗi của nguồn được đọc sớm nhất trong số các nguồn bị lỗi; các lỗi sau đó không được hiển thị.

Ví dụ: tệp của người dùng có `server`, `database`, `auth_mode: "sql"`, `username`, nhưng chuỗi mật khẩu `dpapi:...` được chép từ máy khác. `_read_config_file()` thêm một lỗi vào `problems` và trả các trường còn lại. `load_draft()` trả cặp (thông số không có mật khẩu, lỗi "Không giải mã được mật khẩu đã lưu..."). `run_app()` tạo `App` với `database_service=None`, và hộp thoại cấu hình mở ra với các ô đã điền sẵn, chỉ thiếu mật khẩu.

### Dòng 229–241 — `save()`: ghi tệp của người dùng

```python
    def save(self, config_path: Union[str, os.PathLike, None] = None) -> Path:
        """
        Ghi thông số ra tệp cấu hình của máy (mật khẩu được mã hóa bằng DPAPI). Trả về đường dẫn tệp.
        Ném DatabaseConfigError nếu thông số không hợp lệ, OSError nếu không ghi được tệp.
        """
        path = Path(config_path) if config_path else self.local_config_path()   # ◄ mặc định ghi vào tệp của người dùng trong %APPDATA%
        payload = asdict(self.validated())           # ◄ kiểm tra trước, rồi đổi 12 trường thành dict để ghi JSON
        if self.auth_mode != "sql":
            # Đăng nhập bằng tài khoản Windows: không lưu tên/mật khẩu SQL còn sót lại
            payload["username"] = None
            payload["password"] = None
        save_protected_json(path, payload, _SECRET_FIELDS, _SECRET_PURPOSE)     # ◄ đổi password thành "dpapi:<base64>" rồi ghi tệp
        return path
```

`save()` được gọi từ `_commit()` của `src/gui/db_setup_dialog.py` khi người dùng lưu thông số trong hộp thoại. `save_protected_json()` (`src/utils/secret_box.py`) ghi kiểu nguyên tử: ghi vào tệp tạm rồi đổi tên đè lên tệp chính, nên mất điện giữa chừng không để lại tệp hỏng. Nếu Windows DPAPI không dùng được, `protect_text()` ghi cảnh báo vào log và lưu mật khẩu ở dạng thường để người dùng không mất cấu hình.

Hàm luôn ghi vào tệp của người dùng. Nó không bao giờ ghi tệp chung của máy; việc đó thuộc về `write_machine_config()` trong `src/services/db_machine_config.py`.

### Dòng 244–258 — `_FIELD_TYPES` và `_ENVIRONMENT_NAMES`: hai bảng tra

```python
# ◄ kiểu mong muốn của từng trường: _convert() dựa vào đây để ép kiểu, _convert_all() dùng nó làm danh sách trường hợp lệ
_FIELD_TYPES = {
    "server": str, "database": str, "auth_mode": str, "username": str, "password": str,
    "driver": str, "application_name": str, "trust_server_certificate": bool,
    "connect_timeout": int, "query_timeout": int, "max_concurrent_connections": int,
    "acquire_timeout": float,
}

# ◄ tên biến môi trường -> tên trường; vài tên không trùng nhau: DB_NAME -> database, DB_USER -> username,
# ◄ DB_MAX_CONNECTIONS -> max_concurrent_connections
_ENVIRONMENT_NAMES = {
    "DB_SERVER": "server", "DB_NAME": "database", "DB_AUTH_MODE": "auth_mode",
    "DB_USER": "username", "DB_PASSWORD": "password", "DB_DRIVER": "driver",
    "DB_TRUST_SERVER_CERTIFICATE": "trust_server_certificate",
    "DB_CONNECT_TIMEOUT": "connect_timeout", "DB_QUERY_TIMEOUT": "query_timeout",
    "DB_MAX_CONNECTIONS": "max_concurrent_connections", "DB_ACQUIRE_TIMEOUT": "acquire_timeout",
    "DB_APPLICATION_NAME": "application_name",
}
```

Hai bảng này cùng với danh sách trường của `DatabaseSettings` phải luôn khớp nhau. Một trường có trong `DatabaseSettings` mà thiếu trong `_FIELD_TYPES` thì giá trị ghi trong tệp hay biến môi trường bị bỏ qua mà không có cảnh báo nào, vì `_convert_all()` chỉ duyệt các tên trong `_FIELD_TYPES`.

### Dòng 261–273 — `environment_overrides()` và `_same_file()`

```python
def environment_overrides(environ: Optional[Mapping[str, str]] = None) -> List[str]:
    """
    Tên các biến môi trường DB_* đang được đặt (kể cả trong tệp .env). Những biến này được ưu tiên
    hơn tệp cấu hình của máy, nên hộp thoại cấu hình dùng danh sách này để nhắc người dùng.
    """
    if environ is None:
        load_env_files()                             # ◄ nạp .env trước để các biến viết trong tệp .env cũng được tính
        environ = os.environ
    return [variable for variable in _ENVIRONMENT_NAMES if environ.get(variable)]   # ◄ giữ tên những biến có giá trị khác rỗng


def _same_file(first: Path, second: Path) -> bool:
    # ◄ abspath đổi về đường dẫn tuyệt đối; normcase trên Windows đổi về chữ thường và dấu \ để so sánh không phân biệt hoa/thường
    return os.path.normcase(os.path.abspath(first)) == os.path.normcase(os.path.abspath(second))
```

`src/gui/db_setup_dialog.py` gọi `environment_overrides()` khi dựng hộp thoại. Nếu danh sách khác rỗng, hộp thoại hiện dòng "Lưu ý: biến môi trường/tệp .env đang ghi đè DB_SERVER, DB_USER...". Lý do: người dùng lưu thông số mới vào tệp (bậc 5) nhưng ở lần mở sau biến môi trường (bậc 6) vẫn thắng, và họ sẽ không hiểu vì sao thông số vừa lưu "không ăn".

### Dòng 276–303 — `_convert()`: ép kiểu một giá trị

```python
def _convert(name: str, value: Any) -> Any:
    """Ép kiểu một giá trị đọc từ tệp/biến môi trường về đúng kiểu của trường `name`."""
    expected = _FIELD_TYPES[name]                    # ◄ kiểu mong muốn: str, bool, int hoặc float
    if value is None:
        return None                                  # ◄ None (JSON null) giữ nguyên
    try:
        if expected is bool:
            if isinstance(value, bool):
                return value                         # ◄ JSON true/false đã đúng kiểu
            text = str(value).strip().lower()        # ◄ biến môi trường luôn là chuỗi: "True", " yes ", "0"...
            if text in _TRUE_VALUES:
                return True
            if text in _FALSE_VALUES:
                return False
            raise ValueError(value)                  # ◄ chuỗi lạ như "maybe": báo lỗi chứ không đoán
        if expected is int:
            if isinstance(value, bool):              # ◄ chặn true/false trong JSON bị hiểu thành 1/0 (bool là lớp con của int)
                raise ValueError(value)
            return int(str(value).strip())           # ◄ đi qua str() để nhận cả 5 lẫn "5"; 5.5 hay "5.0" thì int() báo lỗi
        if expected is float:
            if isinstance(value, bool):
                raise ValueError(value)
            return float(str(value).strip())         # ◄ nhận 10, "10", "2.5"
        return str(value)                            # ◄ các trường chuỗi: đổi mọi thứ về str (số 123 thành "123")
    except (TypeError, ValueError) as exc:
        # Không đưa giá trị vào thông báo nếu đó là mật khẩu
        shown = "***" if name == "password" else repr(value)
        # ◄ "from exc" gắn lỗi gốc làm nguyên nhân (__cause__) để log còn đủ dấu vết
        raise DatabaseConfigError(f"Giá trị của '{name}' không hợp lệ: {shown}") from exc
```

Cùng một hàm phải phục vụ hai kiểu đầu vào: giá trị JSON đã có kiểu (số, `true`/`false`, chuỗi) và giá trị biến môi trường luôn là chuỗi. Vì thế số được đổi qua `str()` rồi mới `int()`/`float()`, còn kiểu bật/tắt nhận cả `true` lẫn `"yes"`, `"1"`, `"on"`.

Ví dụ: `DB_CONNECT_TIMEOUT=abc` sinh lỗi "Giá trị của 'connect_timeout' không hợp lệ: 'abc'". Với trường `password`, giá trị được thay bằng `***` để mật khẩu không lọt vào hộp thoại báo lỗi và tệp log.

### Dòng 306–318 — `_convert_all()`: ép kiểu cả một nguồn

```python
def _convert_all(raw: Mapping[str, Any], problems: List[DatabaseConfigError]) -> Dict[str, Any]:
    """Ép kiểu các trường đã biết; trường sai kiểu được ghi vào `problems` và bỏ qua."""
    values: Dict[str, Any] = {}
    for name in _FIELD_TYPES:                        # ◄ chỉ duyệt 12 tên trường đã biết: khóa lạ trong tệp (ví dụ "locked") tự bị bỏ
        if raw.get(name) is None:                    # ◄ không có khóa hoặc giá trị null: để nguyên giá trị của nguồn ưu tiên thấp hơn
            continue
        try:
            values[name] = _convert(name, raw[name])
        except DatabaseConfigError as exc:
            problems.append(exc)                     # ◄ ghi nhận lỗi rồi đi tiếp để vẫn đọc được các trường còn lại
    if values.get("auth_mode"):
        values["auth_mode"] = values["auth_mode"].strip().lower()   # ◄ chấp nhận " SQL " hay "Windows": chuẩn hóa về chữ thường
    return values
```

Mọi nguồn cấu hình đều đi qua hàm này. Hệ quả của dòng 310: một nguồn ưu tiên cao không thể "xóa" giá trị của nguồn thấp hơn bằng cách ghi `null`; nó chỉ có thể ghi đè bằng một giá trị khác. Chuỗi rỗng `""` thì khác: nó không phải `None` nên vẫn được chép vào và ghi đè.

### Dòng 321–337 — `_read_environment()`: đọc các biến `DB_*`

```python
def _read_environment(environ: Mapping[str, str],
                      problems: List[DatabaseConfigError]) -> Dict[str, Any]:
    raw: Dict[str, Any] = {}
    for variable, name in _ENVIRONMENT_NAMES.items():   # ◄ variable là tên biến (DB_SERVER), name là tên trường (server)
        value = environ.get(variable)
        if value is None or value == "":             # ◄ biến không đặt hoặc đặt rỗng: coi như không có
            continue
        if name == "password":
            # Chấp nhận DB_PASSWORD=dpapi:... (tạo bằng python -m utils.secret_box)
            value = decode_secret(value, variable)   # ◄ chuỗi thường giữ nguyên, chuỗi "dpapi:..." được giải mã, giải mã hỏng thì trả None
            if value is None:
                problems.append(DatabaseConfigError(
                    "Không giải mã được DB_PASSWORD trong tệp .env (được mã hóa trên máy hoặc tài "
                    "khoản Windows khác). Hãy tạo lại bằng: python -m utils.secret_box"))
                continue                             # ◄ bỏ mật khẩu hỏng, vẫn đọc tiếp các biến khác
        raw[name] = value
    return _convert_all(raw, problems)               # ◄ ép kiểu: mọi giá trị ở đây đang là chuỗi
```

`decode_secret()` nằm trong `src/core/env.py`. Chuỗi `dpapi:...` trong `.env` được mã hóa với mục đích `"Env"`, khác mục đích `"DatabaseConfig"` của tệp `database.json`. Vì vậy không thể chép chuỗi mã hóa từ `database.json` sang `.env` (hay ngược lại) rồi mong giải mã được.

### Dòng 340–358 — `settings_from_mapping()` và `configuration_locked()`

```python
def settings_from_mapping(raw: Mapping[str, Any]) -> DatabaseSettings:
    """
    Tạo DatabaseSettings đã kiểm tra từ một dict (ví dụ tệp nguồn của lệnh --provision-db).
    Ném DatabaseConfigError nếu sai kiểu hoặc thiếu thông số bắt buộc.
    """
    problems: List[DatabaseConfigError] = []
    values = _convert_all(raw, problems)             # ◄ ép kiểu giống hệt lúc phần mềm khởi động
    if problems:
        raise problems[0]                            # ◄ khác load_draft(): ở đây ném ngay lỗi đầu tiên
    return replace(DatabaseSettings(), **values).validated()   # ◄ đặt lên giá trị mặc định rồi kiểm tra đủ thông số


def configuration_locked() -> bool:
    """
    Người dùng có bị cấm tự cấu hình kết nối không: cấu hình nhúng trong exe hoặc cấu hình chung
    của máy được tạo với --lock. Màn hình đăng nhập dùng hàm này để ẩn liên kết cấu hình.
    """
    # ◄ "or" dừng ngay khi vế đầu là True: đã có khóa nhúng thì không cần mở tệp trong %PROGRAMDATA%
    return (db_embedded_config.is_embedded_config_locked()
            or db_machine_config.is_machine_config_locked())
```

`settings_from_mapping()` là cửa kiểm tra cho hai công cụ cấp cấu hình: `provision_from_file()` trong `src/services/db_machine_config.py` (dòng 472) và phần đọc tệp nguồn của `src/services/db_embedded_config.py`. Dùng chung một hàm bảo đảm tệp nguồn được chấp nhận lúc cấp thì chắc chắn cũng được chấp nhận lúc phần mềm khởi động.

`configuration_locked()` đọc lại tệp mỗi lần gọi, không lưu kết quả. `src/main.py` gọi nó ở hai nơi: `open_database_setup()` (đang khóa thì báo lỗi "Hãy liên hệ quản trị viên" thay vì mở hộp thoại) và lúc tạo `LoginWindow` (đang khóa thì không truyền `on_configure_database`, tức là ẩn liên kết cấu hình).

### Dòng 361–370 — `_read_embedded()`: nguồn nhúng trong exe

```python
def _read_embedded(problems: List[DatabaseConfigError]) -> Tuple[Dict[str, Any], bool]:
    """Đọc cấu hình nhúng trong exe. Trả về (thông số, có bị khóa không)."""
    try:
        raw = db_embedded_config.load_embedded_config()      # ◄ dict thông số đã giải mã; {} khi bản này không nhúng cấu hình
    except db_embedded_config.EmbeddedConfigError as exc:    # ◄ có nhúng nhưng dữ liệu hỏng hoặc bị sửa
        problems.append(DatabaseConfigError(f"{exc}. Hãy tải lại bản cài đặt phần mềm."))
        # ◄ vẫn giữ trạng thái khóa: cấu hình nhúng hỏng không được mở đường cho người dùng tự cấu hình
        return {}, db_embedded_config.is_embedded_config_locked()
    if not raw:
        return {}, False                             # ◄ không nhúng gì: không có thông số, không khóa
    # ◄ trường "locked" trong dữ liệu nhúng cho biết có khóa; _convert_all() tự bỏ qua khóa "locked"
    return _convert_all(raw, problems), bool(raw.get(db_embedded_config.LOCK_FIELD))
```

Toàn bộ việc mã hóa, giải mã và tạo cấu hình nhúng nằm trong `src/services/db_embedded_config.py`. `db_config.py` chỉ dùng bốn tên của module đó: `load_embedded_config()`, `is_embedded_config_locked()`, `EmbeddedConfigError` và `LOCK_FIELD`.

### Dòng 373–396 — `_read_machine_file()`: nguồn tệp chung của máy

```python
# ◄ trả về (thông số đọc được, có bị khóa không); lỗi không ném ra mà được thêm vào problems
def _read_machine_file(path: Path, problems: List[DatabaseConfigError]) -> Tuple[Dict[str, Any], bool]:
    """
    Đọc tệp dùng chung cho cả máy. Trả về (thông số, có bị khóa không).
    Lỗi đọc/giải mã được ghi vào `problems` -> phần mềm mở hộp thoại cấu hình kèm lời nhắc.
    """
    try:
        raw = db_machine_config.read_machine_config(path)    # ◄ dict có mật khẩu đã giải mã; {} nếu máy không có tệp chung, hoặc tệp bị bỏ qua (xem dưới)
    # ◄ MachineSecretError là lớp con của MachineConfigError nên phải đứng TRƯỚC: Python dùng nhánh except khớp đầu tiên
    except db_machine_config.MachineSecretError as exc:
        problems.append(DatabaseConfigError(str(exc)))
        # Vẫn dùng các thông số không bí mật để điền sẵn hộp thoại
        locked = db_machine_config.is_machine_config_locked(path)   # ◄ đọc riêng cờ khóa, việc này không cần giải mã
        try:
            # ◄ "with" là trình quản lý ngữ cảnh: tệp tự đóng khi ra khỏi khối, kể cả khi có lỗi
            # ◄ "utf-8-sig" đọc được cả tệp có BOM (ba byte đầu tệp do Notepad thêm vào)
            with open(path, "r", encoding="utf-8-sig") as stream:
                raw = json.load(stream)
            raw.pop("password", None)                # ◄ bỏ chuỗi mật khẩu không giải mã được
        except (OSError, ValueError, AttributeError):   # ◄ AttributeError: JSON không phải object nên không có .pop
            return {}, locked
        return _convert_all(raw, problems), locked
    except db_machine_config.MachineConfigError as exc:      # ◄ tệp hỏng hoặc không mở được
        problems.append(DatabaseConfigError(str(exc)))
        return {}, False                             # ◄ tệp hỏng thì không coi là khóa
    if not raw:
        return {}, False                             # ◄ không có tệp chung, hoặc tệp không do quản trị viên tạo và bị bỏ qua: nguồn này không đóng góp gì
    return _convert_all(raw, problems), bool(raw.get(db_machine_config.LOCK_FIELD))
```

`read_machine_config()` trả `{}` trong hai trường hợp: máy không có tệp chung, hoặc `IGNORE_UNTRUSTED_MACHINE_CONFIG` là `True` và tệp không do quản trị viên tạo ra. Với `load_draft()` hai trường hợp này như nhau.

Trường hợp đáng chú ý nhất là tệp chung được chép từ máy khác sang. DPAPI phạm vi máy chỉ giải mã được trên đúng máy đã mã hóa, nên `read_machine_config()` ném `MachineSecretError`. Khi đó hàm vẫn giữ cờ khóa và các thông số không bí mật, đồng thời thêm lỗi vào `problems`. Nếu tệp có `"locked": true`, người dùng sẽ thấy thông báo "Kết nối cơ sở dữ liệu do quản trị viên thiết lập sẵn... hiện chưa dùng được" và phải nhờ quản trị viên chạy lại `--provision-db` trên máy đó.

### Dòng 399–431 — `_read_config_file()`: đọc một tệp `database.json`

```python
# ◄ dấu * trong danh sách tham số buộc shipped phải truyền theo tên (shipped=True), đọc nơi gọi là hiểu ngay
def _read_config_file(path: Path, problems: List[DatabaseConfigError], *,
                      shipped: bool) -> Dict[str, Any]:
    """
    Đọc một tệp database.json.
    - shipped=False: tệp của máy; mật khẩu dạng thường được mã hóa lại ngay trong tệp.
    - shipped=True : tệp mặc định đi kèm chương trình; mật khẩu (nếu ai đó lỡ ghi vào) bị bỏ qua.
    """
    try:
        if shipped:
            # ◄ danh sách trường bí mật rỗng (): không giải mã gì; encrypt_in_place=False: không ghi ngược vào tệp đi kèm
            raw = load_protected_json(path, (), _SECRET_PURPOSE, encrypt_in_place=False)
        else:
            # ◄ giải mã password; nếu password đang viết dạng thường thì ghi lại tệp với giá trị đã mã hóa
            raw = load_protected_json(path, _SECRET_FIELDS, _SECRET_PURPOSE)
    except SecretUnavailableError:                   # ◄ chuỗi "dpapi:..." không giải mã được (tệp chép từ máy hoặc tài khoản khác)
        problems.append(DatabaseConfigError(
            "Không giải mã được mật khẩu đã lưu (tệp cấu hình được tạo trên máy hoặc tài khoản "
            "Windows khác). Hãy nhập lại mật khẩu kết nối cơ sở dữ liệu."))
        # Vẫn dùng các thông số còn lại để điền sẵn vào hộp thoại cấu hình
        try:
            raw = load_protected_json(path, (), _SECRET_PURPOSE, encrypt_in_place=False)   # ◄ đọc lại, lần này không giải mã trường nào
        except (OSError, ValueError):
            return {}
        raw.pop("password", None)                    # ◄ bỏ chuỗi đã mã hóa: người dùng phải nhập lại mật khẩu
    except (OSError, ValueError) as exc:             # ◄ không mở được tệp, JSON hỏng, hoặc JSON không phải object
        problems.append(DatabaseConfigError(
            f"Không đọc được tệp cấu hình cơ sở dữ liệu {path}: {exc}"))
        return {}

    if shipped and raw.get("password"):
        logger.warning(
            "Bỏ qua mật khẩu ghi trong tệp mặc định %s: tệp này có thể bị đóng gói vào exe hoặc "
            "đưa lên git. Hãy xóa mật khẩu khỏi tệp và nhập trên từng máy.", path)
        raw.pop("password", None)                    # ◄ nguyên tắc: tệp đi kèm không bao giờ được cấp mật khẩu
    return _convert_all(raw, problems)
```

`load_protected_json()` (`src/utils/secret_box.py`) trả `{}` khi tệp không tồn tại, nên "chưa có tệp" không phải là lỗi và không sinh mục nào trong `problems`. `SecretUnavailableError` kế thừa `ValueError`; vì vậy nhánh `except SecretUnavailableError` phải đứng trước nhánh `except (OSError, ValueError)`, nếu không nó sẽ bị nhánh sau nuốt mất.

**Vì sao tự mã hóa lại tệp.** Quản trị viên có thể tạo tệp `database.json` bằng tay với mật khẩu viết thường. Ở lần chạy đầu tiên, `load_protected_json()` đọc được mật khẩu đó, rồi ghi lại tệp với `password` ở dạng `dpapi:...`. Sau lần chạy đầu, trên đĩa không còn mật khẩu dạng thường. Nếu không ghi lại được (tệp chỉ đọc), hàm chỉ ghi cảnh báo vào log và phần mềm vẫn chạy.

**Tóm tắt luồng chạy**

- Lúc khởi động, `run_app()` trong `src/main.py` gọi `DatabaseSettings.load_draft()` một lần.
- `load_draft()` đọc lần lượt: tệp mặc định đi kèm → cấu hình nhúng trong exe → tệp chung của máy → tệp của người dùng → biến môi trường/`.env`. Hai nguồn cuối bị bỏ qua khi cấu hình bị khóa.
- Mỗi nguồn trả về một dict đã ép kiểu qua `_convert_all()`; `values.update()` làm nguồn đọc sau ghi đè nguồn đọc trước. Lỗi của từng nguồn được gom vào `problems`.
- `replace(cls(), **values)` đặt kết quả lên giá trị mặc định của `DatabaseSettings`.
- Hàm trả `(settings, None)` khi cấu hình dùng được. Nếu không, nó trả `(settings, lỗi)`: lỗi đọc nguồn đầu tiên, hoặc `DatabaseNotConfiguredError`, hoặc lỗi của `validated()`.
- Không có lỗi: `MyDatabase.from_settings(settings)` gọi `to_database_kwargs()` để tạo dịch vụ CSDL. Có lỗi: `App` mở hộp thoại cấu hình, hoặc báo "Hãy liên hệ quản trị viên" khi cấu hình bị khóa.
- Người dùng lưu trong hộp thoại: `collect()` tạo `DatabaseSettings` mới và gọi `validated()`, `save()` ghi `%APPDATA%\DucQuan\data\database.json` với mật khẩu đã mã hóa, rồi `_on_database_configured()` của `src/main.py` tạo lại `MyDatabase`.

**Lưu ý khi sửa tệp này**

- Thêm một thông số mới phải sửa đủ các nơi: trường của `DatabaseSettings`, `_FIELD_TYPES`, `_ENVIRONMENT_NAMES` (nếu muốn đặt bằng biến môi trường), `to_database_kwargs()` cùng tham số của `MyDatabase.__init__`, và `ALLOWED_FIELDS` trong `src/services/db_machine_config.py` (nếu muốn cấp bằng `--provision-db`).
- Thứ tự các đoạn trong `load_draft()` chính là thứ tự ưu tiên. Đổi chỗ hai đoạn là đổi hành vi của phần mềm trên mọi máy. Khi sửa, nhớ sửa cả docstring đầu tệp (hiện mục 2a và 2b đang viết ngược với mã).
- Không đưa giá trị mật khẩu vào thông báo của `DatabaseConfigError` hay vào log: các thông báo này hiện thẳng lên giao diện.
- `_SECRET_PURPOSE` tham gia vào việc mã hóa. Đổi chuỗi này thì mọi mật khẩu đã lưu trong `database.json` trên các máy sẽ không giải mã được nữa và người dùng phải nhập lại.

---

## `src/services/db_machine_config.py`

**Vai trò.** Quản lý tệp cấu hình dùng chung cho cả máy `%PROGRAMDATA%\DucQuan\database.json`: mã hóa mật khẩu bằng DPAPI phạm vi máy, đặt quyền NTFS cho thư mục, kiểm tra tệp có do quản trị viên tạo ra không, đọc/ghi/xóa tệp và xử lý ba lệnh dòng lệnh của quản trị viên. Khối `if __name__ == "__main__"` của `src/main.py` gọi `wants_cli()` rồi `run_cli()` trước khi mở giao diện. `src/services/db_config.py` gọi `machine_config_path()`, `read_machine_config()`, `is_machine_config_locked()` và dùng `MachineConfigError`, `MachineSecretError`, `LOCK_FIELD`. `src/services/secret_store.py` và `src/services/secret_cli.py` dùng lại phần mã hóa, phần kiểm tra chủ sở hữu và phần chuẩn bị thư mục cho kho khóa `secrets.json` nằm cùng thư mục. Tệp dựa vào `DPAPIProtector`, `StoreError`, `atomic_write` của `src/utils/secure_session_store.py`, lệnh `icacls` của Windows và hàm `settings_from_mapping()` của `db_config.py`. Bài kiểm thử nằm ở `tests/test_db_machine_config.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring đầu tệp | 1–51 | Bài toán, cách cấp cấu hình, giới hạn bảo mật |
| Import, hằng | 52–88 | Thư viện; `MACHINE_PREFIX`, `LOCK_FIELD`, `PROVISION_PASSWORD_VARIABLE`, `ALLOWED_FIELDS`, các SID |
| `_TRUSTED_OWNERS`, `UNTRUSTED_SUFFIX`, `IGNORE_UNTRUSTED_MACHINE_CONFIG`, `_warned_untrusted` | 90–107 | Chủ sở hữu được tin; cách xử lý tệp không đáng tin |
| `MachineConfigError`, `MachineSecretError` | 110–115 | Hai lớp lỗi |
| `_MachineProtector` | 118–122 | DPAPI phạm vi máy |
| `machine_config_path()` | 129–132 | Đường dẫn tệp chung của máy |
| `protect_machine_text()`, `unprotect_machine_text()` | 135–149 | Mã hóa, giải mã chuỗi `dpapi-machine:...` |
| `owner_sid()` | 156–186 | Hỏi Windows chủ sở hữu của một tệp/thư mục |
| `is_trusted()`, `is_trusted_file()` | 189–210 | Tệp/thư mục có do quản trị viên tạo ra không |
| `check_machine_file()` | 213–227 | Cảnh báo một lần và quyết định dùng hay bỏ qua tệp |
| `read_machine_config()` | 234–261 | Đọc tệp và giải mã mật khẩu |
| `is_machine_config_locked()` | 264–274 | Đọc riêng cờ `locked` |
| `write_machine_config()` | 277–304 | Mã hóa, chuẩn bị thư mục, ghi tệp, đặt chủ sở hữu |
| `remove_machine_config()` | 307–314 | Xóa tệp |
| `_icacls()`, `set_admin_owner()` | 317–334 | Chạy `icacls` và báo lỗi; đặt chủ sở hữu là Administrators |
| `_restrict_access()` | 337–365 | Đặt chủ sở hữu, gỡ quyền cũ và đặt quyền NTFS cho thư mục |
| `prepare_machine_folder()` | 368–407 | Tạo thư mục, hoặc thay thư mục không đáng tin, rồi khóa quyền và kiểm tra lại |
| `_set_aside()` | 410–430 | Đổi tên thư mục không đáng tin sang một bên, báo các tệp nằm trong đó |
| `_config_files_in()` | 433–445 | Tìm `database.json`/`secrets.json` trong một thư mục; không đọc được thì coi như không có |
| `masked()` | 448–453 | Bản sao che mật khẩu để in ra |
| `provision_from_file()` | 460–490 | Đọc tệp nguồn, kiểm tra, ghi cấu hình chung |
| `CLI_FLAGS`, `wants_cli()` | 497–502 | Nhận biết lệnh quản trị trên dòng lệnh |
| `_is_admin()` | 505–511 | Kiểm tra quyền Administrator |
| `_attach_console()`, `_print()` | 514–539 | In kết quả ra cửa sổ dòng lệnh |
| `run_cli()` | 542–610 | Xử lý ba lệnh và trả mã thoát |

### Dòng 1–37 — Docstring đầu tệp: bài toán, cách cấp cấu hình, các lệnh

```python
# ◄ chuỗi tài liệu của module; đây là chuỗi thường nên mỗi cặp \\ trong mã là MỘT dấu gạch ngược khi hiển thị
"""
Cấu hình kết nối CSDL DÙNG CHUNG CHO CẢ MÁY - người dùng không phải nhập mật khẩu CSDL.

Bài toán
--------
Nhiều người dùng, không thể (hoặc không muốn) đưa mật khẩu tài khoản SQL cho từng người, nhưng phần
mềm vẫn phải tự kết nối được CSDL.

Cách làm
--------
Quản trị viên "cấp cấu hình" (provision) cho từng MÁY một lần, bằng quyền Administrator:

    DucQuan.exe --provision-db \\\\may-chu\\trien-khai\\db_provision.json --lock
    (chạy mã nguồn:  python src\\main.py --provision-db D:\\db_provision.json --lock)

Lệnh trên đọc tệp nguồn (dạng thường, chỉ quản trị viên giữ) rồi ghi ra
    %PROGRAMDATA%\\<APP_FOLDER_DATA>\\database.json      (ví dụ C:\\ProgramData\\DucQuan\\database.json)
trong đó:
  - mật khẩu được mã hóa bằng Windows DPAPI phạm vi MÁY (cờ CRYPTPROTECT_LOCAL_MACHINE): mọi tài
    khoản Windows trên máy này giải mã được -> ai đăng nhập Windows rồi mở phần mềm cũng tự kết nối
    được, không cần biết mật khẩu. Chép tệp sang máy KHÁC thì không giải mã được.
  - thư mục và tệp được đặt quyền: chỉ Administrators/SYSTEM được ghi, Users chỉ được đọc
    -> người dùng thường không sửa/xóa/thay được cấu hình.
  - thư mục và tệp mang chủ sở hữu là nhóm Administrators. Phần mềm dựa vào đó để biết tệp do quản trị
    viên tạo ra chứ không phải do một người dùng thường đặt sẵn (xem is_trusted, check_machine_file).
  - "locked": true (tùy chọn --lock): phần mềm bỏ qua cấu hình riêng của từng người dùng
    (%APPDATA%) và ẩn liên kết "⚙ Cấu hình kết nối CSDL" trên màn hình đăng nhập.

Tệp nguồn (db_provision.json) giống hệt định dạng database.json:
    { "server": "MAYCHU\\\\SQL2022", "database": "DucQuanApp", "auth_mode": "sql",
      "username": "app_runtime", "password": "..." }
Không muốn ghi mật khẩu vào tệp nguồn thì bỏ trường "password" và đặt biến môi trường
DB_PROVISION_PASSWORD cho tiến trình chạy lệnh (ví dụ trong script triển khai).

Các lệnh khác (đều cần quyền Administrator trừ --show-machine-db):
    --show-machine-db      in cấu hình chung hiện tại (mật khẩu được che)
    --remove-machine-db    xóa cấu hình chung của máy
```

Cách đọc các dấu gạch ngược: dòng 13 khi gõ thật là `DucQuan.exe --provision-db \\may-chu\trien-khai\db_provision.json --lock` (đường dẫn mạng dạng UNC). Dòng 30 khi viết trong tệp JSON là `"MAYCHU\\SQL2022"`, tức tên máy chủ `MAYCHU\SQL2022`.

Tệp chung khác tệp của người dùng (mô tả ở `db_config.py`) ở ba điểm:

| | Tệp của người dùng | Tệp chung của máy |
|---|---|---|
| Vị trí | `%APPDATA%\DucQuan\data\database.json` | `%PROGRAMDATA%\DucQuan\database.json` |
| Ai giải mã được mật khẩu | chỉ tài khoản Windows đã lưu (`dpapi:...`) | mọi tài khoản trên máy đó (`dpapi-machine:...`) |
| Ai sửa được tệp | chính người dùng | chỉ Administrators và SYSTEM |

Dòng 24–25 nói tới **chủ sở hữu** (owner): Windows ghi cho mỗi tệp, mỗi thư mục một chủ sở hữu, bình thường là người tạo ra nó. Vì sao phần mềm phải nhìn vào đó được giải thích ở phần `is_trusted()` bên dưới.

### Dòng 39–51 — Docstring đầu tệp: giới hạn cần biết

```python
GIỚI HẠN CẦN BIẾT (đọc kỹ)
--------------------------
Đây là "giấu" chứ không phải "bí mật tuyệt đối". Phần mềm chạy trên máy người dùng và tự kết nối
được thì bất kỳ chương trình nào chạy trên máy đó cũng có thể làm y như vậy (DPAPI phạm vi máy
giải mã được cho mọi tài khoản của máy). Nó chống được: nhìn thấy mật khẩu trên màn hình, đọc
trộm tệp cấu hình, chép cấu hình sang máy khác, đẩy nhầm lên git. Nó KHÔNG chống được một người
dùng cố tình viết chương trình giải mã trên chính máy đó. Vì vậy:
  1. Tài khoản SQL cấp cho phần mềm phải có QUYỀN TỐI THIỂU (chỉ EXECUTE các thủ tục / đọc-ghi
     đúng các bảng cần thiết, không db_owner, không sysadmin) - xem README mục 6.
  2. Máy thuộc domain: tốt nhất dùng "auth_mode": "windows" (không có mật khẩu nào để lộ).
  3. Cần giấu tuyệt đối (người dùng ngoài công ty, qua Internet): đặt một máy chủ API ở giữa,
     phần mềm gọi API bằng tài khoản của từng người, chỉ máy chủ API giữ chuỗi kết nối CSDL.
"""
```

Đoạn này là phần quan trọng nhất của docstring. Toàn bộ mã bên dưới chỉ nâng mức khó của việc lấy mật khẩu, không biến máy người dùng thành nơi giữ bí mật an toàn. Lớp bảo vệ thật sự là quyền hạn của tài khoản SQL trên máy chủ.

### Dòng 52–68 — Import và logger

```python
from __future__ import annotations                          # ◄ chú thích kiểu được giữ dạng chuỗi, không tính lúc chạy

import argparse                                             # ◄ phân tích tham số dòng lệnh (--provision-db, --lock...)
import base64                                               # ◄ đổi dữ liệu nhị phân đã mã hóa thành chữ để ghi được vào JSON
import ctypes                                               # ◄ gọi thẳng hàm trong các DLL của Windows (đọc chủ sở hữu tệp, IsUserAnAdmin, AttachConsole)
import json
import logging
import os
import subprocess                                           # ◄ chạy lệnh icacls để đặt chủ sở hữu và quyền NTFS
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Union    # ◄ Set: kiểu của `_warned_untrusted`; List: kết quả của `_config_files_in()`

from utils.constants import APP_FOLDER_DATA, FILE_PATH      # ◄ tên thư mục dữ liệu ("DucQuan") và bảng tên tệp (FILE_PATH["DATABASE_CONFIG"])
# ◄ DPAPIProtector: lớp gọi CryptProtectData/CryptUnprotectData của Windows; StoreError: lỗi của lớp đó
# ◄ atomic_write: ghi tệp tạm rồi đổi tên đè lên tệp chính (cả ba nằm trong src/utils/secure_session_store.py)
from utils.secure_session_store import DPAPIProtector, StoreError, atomic_write

logger = logging.getLogger(__name__)                        # ◄ logger tên "services.db_machine_config"
```

Tệp này không nhập `services.db_config` ở đầu tệp. `db_config.py` đã nhập `db_machine_config`; nếu nhập ngược lại ngay tại đây thì hai module chờ nhau lúc nạp. Chỗ duy nhất cần `db_config` là `provision_from_file()`, và nó nhập bên trong thân hàm (dòng 469).

### Dòng 70–88 — Hằng: tiền tố, tên trường, danh sách trắng, SID

```python
# Tiền tố của mật khẩu đã mã hóa bằng DPAPI phạm vi MÁY (khác "dpapi:" là phạm vi TÀI KHOẢN)
MACHINE_PREFIX = "dpapi-machine:"                  # ◄ nhìn tiền tố là biết chuỗi được mã hóa theo phạm vi nào
# Trường đánh dấu "khóa": bỏ qua cấu hình riêng của từng người dùng
LOCK_FIELD = "locked"                              # ◄ db_config.py dùng tên này qua db_machine_config.LOCK_FIELD
# Biến môi trường chứa mật khẩu khi tệp nguồn không ghi mật khẩu
PROVISION_PASSWORD_VARIABLE = "DB_PROVISION_PASSWORD"

# Các trường được phép ghi vào cấu hình chung (giống các trường của DatabaseSettings)
ALLOWED_FIELDS = (                                 # ◄ danh sách trắng: khóa lạ trong tệp nguồn không bao giờ được chép sang tệp chung
    "server", "database", "auth_mode", "username", "password", "driver",
    "trust_server_certificate", "connect_timeout", "query_timeout",
    "max_concurrent_connections", "acquire_timeout", "application_name",
)

# SID cố định của các nhóm Windows (dùng SID thay cho tên vì tên nhóm đổi theo ngôn ngữ Windows)
_SID_SYSTEM = "*S-1-5-18"                          # ◄ tài khoản hệ thống LocalSystem; dấu * báo cho icacls đây là SID chứ không phải tên
_SID_ADMINISTRATORS = "*S-1-5-32-544"              # ◄ nhóm Administrators của máy
_SID_USERS = "*S-1-5-32-545"                       # ◄ nhóm Users (người dùng thường)
_CREATE_NO_WINDOW = 0x08000000                     # ◄ cờ tạo tiến trình của Windows: chạy lệnh con mà không bật cửa sổ console đen
```

SID (Security Identifier) là mã định danh của một tài khoản hay nhóm trong Windows. Ba SID trên giống nhau trên mọi máy Windows. Tên nhóm thì đổi theo ngôn ngữ cài đặt (bản tiếng Đức gọi nhóm Users là `Benutzer`), nên lệnh `icacls` viết theo tên sẽ hỏng trên Windows không phải tiếng Anh.

### Dòng 90–107 — Hằng: chủ sở hữu được tin và cách xử lý tệp không đáng tin

```python
# Chủ sở hữu của một tệp/thư mục "do quản trị viên tạo ra": SYSTEM, nhóm Administrators, TrustedInstaller.
# Người dùng thường không thể tự đặt các chủ sở hữu này cho tệp của mình (xem is_trusted).
# ◄ frozenset: tập hợp không sửa được, hợp với một danh sách cố định dùng để tra cứu
_TRUSTED_OWNERS = frozenset({
    _SID_SYSTEM.lstrip("*"),                                # ◄ bỏ dấu * đầu chuỗi: dấu này chỉ dành cho icacls, còn Windows trả SID không có dấu *
    _SID_ADMINISTRATORS.lstrip("*"),
    "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464",    # ◄ TrustedInstaller: dịch vụ cài đặt của Windows, chủ của nhiều tệp hệ thống
})
# Đuôi gắn vào thư mục bị gạt sang một bên vì không do quản trị viên tạo ra (xem prepare_machine_folder)
UNTRUSTED_SUFFIX = ".khong-tin-cay"                         # ◄ ví dụ thư mục "DucQuan" bị đổi tên thành "DucQuan.khong-tin-cay"
# Gặp database.json KHÔNG do quản trị viên tạo ra thì làm gì:
#   False = vẫn dùng, chỉ ghi cảnh báo vào log (giữ nguyên cách chạy của các máy đã cấp bằng bản cũ);
#   True  = bỏ qua như thể không có tệp (an toàn hơn).
# Chỉ bật True sau khi đã chạy lại --provision-db bằng bản này trên mọi máy: lệnh cấp của bản này luôn đặt
# chủ sở hữu là Administrators, còn tệp do bản cũ ghi thì chưa chắc (tùy cách Windows trên máy đó gán chủ
# sở hữu cho tệp do quản trị viên tạo), bật sớm có thể làm máy đó mất cấu hình.
IGNORE_UNTRUSTED_MACHINE_CONFIG = False                     # ◄ chỉ áp dụng cho database.json; secrets.json luôn bị bỏ qua nếu không đáng tin
# Các tệp đã ghi cảnh báo, để mỗi tệp chỉ cảnh báo một lần trong một lần chạy phần mềm
_warned_untrusted: Set[str] = set()                         # ◄ tập hợp đường dẫn, chỉ sống trong bộ nhớ của lần chạy này
```

**Vì sao mặc định là `False`.** `database.json` đã được cấp trên nhiều máy bằng bản cũ, và bản cũ không đặt riêng chủ sở hữu cho tệp sau khi ghi. Bỏ qua tệp ngay lập tức có thể làm một máy đang chạy tốt mất kết nối CSDL. Vì vậy mặc định chỉ ghi cảnh báo vào log. Đổi lại, khi còn để `False`, một tệp `database.json` do người dùng thường đặt sẵn **vẫn được dùng**.

Muốn chặn hẳn: chạy lại `--provision-db` bằng bản này trên mọi máy, rồi đổi hằng thành `True` và phát hành bản mới. Kho khóa `secrets.json` là tính năng mới, không có máy cũ nào phải giữ tương thích, nên `src/services/secret_store.py` chặn ngay từ đầu.

### Dòng 110–122 — Hai lớp lỗi và `_MachineProtector`

```python
class MachineConfigError(ValueError):              # ◄ lỗi chung của tệp này; thông báo viết sẵn để hiện cho người dùng
    """Lỗi khi đọc/ghi cấu hình chung của máy (thông báo hiển thị được cho người dùng)."""


class MachineSecretError(MachineConfigError):      # ◄ lớp con: riêng trường hợp mật khẩu không giải mã được
    """Mật khẩu trong cấu hình chung không giải mã được (tệp được tạo trên máy khác)."""


class _MachineProtector(DPAPIProtector):           # ◄ kế thừa toàn bộ cách gọi DPAPI, chỉ đổi hai thuộc tính lớp bên dưới
    """DPAPI phạm vi máy: 0x1 = không hiện hộp thoại, 0x4 = LOCAL_MACHINE (mọi tài khoản trên máy)."""
    FLAGS = 0x1 | 0x4                              # ◄ phép OR bit gộp hai cờ thành 0x5: UI_FORBIDDEN và LOCAL_MACHINE
    # Entropy tách biệt mục đích sử dụng (không phải khóa bí mật)
    ENTROPY = b"Quan.DatabaseConfig.Machine.v1"    # ◄ chuỗi byte trộn thêm lúc mã hóa; lúc giải mã phải đưa đúng chuỗi này
```

`DPAPIProtector._transform()` trong `src/utils/secure_session_store.py` truyền `self.FLAGS` và `self.ENTROPY` cho hàm `CryptProtectData`/`CryptUnprotectData` của Windows. Lớp cha đặt `FLAGS = 0x1`, tức mã hóa theo tài khoản Windows đang đăng nhập. Lớp con chỉ cần ghi đè hai thuộc tính lớp là đổi được phạm vi mã hóa sang "cả máy", không phải viết lại dòng `ctypes` nào.

`ENTROPY` khác với entropy của tệp người dùng (`Quan.DatabaseConfig.v1`, xem `_protector()` trong `src/utils/secret_box.py`). Vì vậy chuỗi `dpapi-machine:...` và chuỗi `dpapi:...` không dùng thay cho nhau được, kể cả khi sửa lại tiền tố.

### Dòng 125–149 — Vị trí tệp và mã hóa mật khẩu

```python
# ---------------------------------------------------------------------------
# Vị trí tệp và mã hóa mật khẩu
# ---------------------------------------------------------------------------

def machine_config_path() -> Path:
    """%PROGRAMDATA%\\<APP_FOLDER_DATA>\\database.json - dùng chung cho mọi tài khoản trên máy."""
    base = os.environ.get("PROGRAMDATA") or r"C:\ProgramData"   # ◄ thư mục dữ liệu chung của máy; r"..." là chuỗi thô, giữ nguyên dấu \
    return Path(base) / APP_FOLDER_DATA / FILE_PATH["DATABASE_CONFIG"]   # ◄ ví dụ C:\ProgramData\DucQuan\database.json


def protect_machine_text(value: str) -> str:
    """Mã hóa chuỗi bằng DPAPI phạm vi máy -> "dpapi-machine:<base64>"."""
    blob = _MachineProtector().protect(value.encode("utf-8"))         # ◄ đổi chuỗi thành byte UTF-8 rồi nhờ Windows mã hóa
    return MACHINE_PREFIX + base64.b64encode(blob).decode("ascii")    # ◄ byte đã mã hóa -> chữ base64, gắn tiền tố để nhận biết


def unprotect_machine_text(value: str) -> str:
    """Giải mã chuỗi do protect_machine_text() tạo. Không giải mã được -> MachineSecretError."""
    try:
        # ◄ cắt bỏ tiền tố rồi giải base64; validate=True: gặp ký tự ngoài bảng base64 thì báo lỗi thay vì lặng lẽ bỏ qua
        blob = base64.b64decode(value[len(MACHINE_PREFIX):].encode("ascii"), validate=True)
        return _MachineProtector().unprotect(blob).decode("utf-8")    # ◄ Windows giải mã, rồi đổi byte về chuỗi
    except (StoreError, OSError, ValueError) as exc:                  # ◄ StoreError: Windows từ chối giải mã; ValueError: base64 hỏng
        raise MachineSecretError(
            "Không giải mã được mật khẩu trong cấu hình chung của máy (tệp được chép từ máy khác?). "
            "Hãy nhờ quản trị viên chạy lại lệnh --provision-db trên máy này.") from exc
```

Đường dẫn tệp chung được tính từ biến môi trường `PROGRAMDATA` của chính tiến trình đang chạy. Trên máy bình thường giá trị này là `C:\ProgramData`. Một người dùng cố tình đặt lại `PROGRAMDATA` trước khi mở phần mềm sẽ làm phần mềm tìm tệp chung ở chỗ khác; điều này nằm trong giới hạn "giấu chứ không phải bí mật tuyệt đối" đã nêu ở docstring.

`protect_machine_text()` không bắt lỗi: nếu Windows không mã hóa được, `StoreError` đi thẳng lên `run_cli()` (dòng 594) và lệnh `--provision-db` báo "LỖI: ...". Khác với `protect_text()` của tệp người dùng, ở đây không có chuyện lặng lẽ lưu mật khẩu dạng thường.

### Dòng 152–186 — `owner_sid()`: hỏi Windows chủ sở hữu của tệp

```python
# ---------------------------------------------------------------------------
# Tệp có do quản trị viên tạo ra không
# ---------------------------------------------------------------------------

def owner_sid(path: Union[str, os.PathLike]) -> Optional[str]:
    """SID dạng chuỗi (ví dụ "S-1-5-32-544") của chủ sở hữu tệp/thư mục. None nếu không đọc được."""
    if os.name != "nt":                                     # ◄ SID và chủ sở hữu kiểu này chỉ có trên Windows
        return None
    from ctypes import wintypes  # pylint: disable=import-outside-toplevel    # ◄ các kiểu dữ liệu của Windows (DWORD, BOOL...); nhập muộn vì chỉ hàm này cần

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)    # ◄ DLL chứa các hàm về bảo mật và quyền
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)    # ◄ DLL chứa hàm giải phóng bộ nhớ LocalFree
    advapi32.GetNamedSecurityInfoW.restype = wintypes.DWORD # ◄ kiểu trả về: mã lỗi của Windows, 0 là thành công
    # ◄ khai báo kiểu từng tham số: thiếu bước này ctypes coi số nguyên là 32 bit và có thể cắt cụt con trỏ trên Windows 64 bit
    advapi32.GetNamedSecurityInfoW.argtypes = [
        wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL # ◄ BOOL: 0 là thất bại
    advapi32.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    kernel32.LocalFree.restype = ctypes.c_void_p            # ◄ con trỏ, không phải số nguyên 32 bit
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]

    # ◄ ba con trỏ rỗng để Windows điền: chủ sở hữu, khối mô tả bảo mật, chuỗi SID
    owner, descriptor, text = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    # 1 = SE_FILE_OBJECT (đối tượng là tệp/thư mục), 0x1 = OWNER_SECURITY_INFORMATION (chỉ hỏi chủ sở hữu)
    # ◄ byref(...) đưa địa chỉ của biến cho Windows ghi kết quả vào
    # ◄ ba None: không hỏi nhóm chính, bảng quyền và bảng kiểm toán
    if advapi32.GetNamedSecurityInfoW(str(path), 1, 0x1, ctypes.byref(owner), None, None, None,
                                      ctypes.byref(descriptor)) != 0:
        return None                                         # ◄ không có tệp, không có quyền xem...: coi như không biết chủ sở hữu
    # ◄ try/finally lồng nhau: thoát ở nhánh nào thì vùng nhớ đã được cấp cũng được trả lại
    try:
        if not advapi32.ConvertSidToStringSidW(owner, ctypes.byref(text)):
            return None                                     # ◄ không đổi được SID thành chuỗi; khối finally bên dưới vẫn dọn bộ nhớ
        try:
            return ctypes.wstring_at(text.value)            # ◄ đọc chuỗi Unicode tại địa chỉ đó thành str của Python
        finally:
            kernel32.LocalFree(text)                        # ◄ chuỗi do ConvertSidToStringSidW cấp phát, nơi gọi phải tự giải phóng
    finally:
        kernel32.LocalFree(descriptor)      # `owner` trỏ vào trong vùng nhớ này, không giải phóng riêng
```

`ctypes` là thư viện chuẩn để gọi hàm C trong các DLL. Python không có sẵn hàm đọc chủ sở hữu tệp trên Windows, nên phải gọi `GetNamedSecurityInfoW` rồi đổi kết quả nhị phân sang chuỗi bằng `ConvertSidToStringSidW`.

Hàm trả `None` thay vì ném lỗi. `None` không nằm trong `_TRUSTED_OWNERS`, nên "không đọc được chủ sở hữu" tự động thành "không đáng tin".

### Dòng 189–210 — `is_trusted()` và `is_trusted_file()`: có do quản trị viên tạo ra không

```python
def is_trusted(path: Union[str, os.PathLike]) -> bool:
    """
    Tệp/thư mục có do quản trị viên tạo ra không: chủ sở hữu là Administrators, SYSTEM hoặc TrustedInstaller,
    và nó không phải một liên kết trỏ đi nơi khác.

    Vì sao cần: mặc định Windows cho MỌI người dùng tạo tệp và thư mục mới trong C:\\ProgramData. Trước khi
    quản trị viên cấp cấu hình lần đầu, một người dùng thường có thể tự tạo sẵn tệp ở đúng vị trí này để
    cài giá trị của họ (ví dụ địa chỉ máy chủ) cho mọi người khác trên máy. Tệp do họ tạo luôn ghi tên họ ở
    mục chủ sở hữu, và người dùng thường không tự đổi được chủ sở hữu thành Administrators.
    """
    if os.name != "nt":
        return True                                         # ◄ không phải Windows: không có khái niệm này, không chặn
    path = Path(path)
    # ◄ symlink và junction là hai kiểu liên kết của Windows, trỏ tới một nơi khác; os.path.isjunction có từ Python 3.12
    if path.is_symlink() or os.path.isjunction(path):
        return False                                        # ◄ liên kết: dù ai là chủ sở hữu cũng không tin
    return owner_sid(path) in _TRUSTED_OWNERS               # ◄ None (không đọc được) cũng cho kết quả False


def is_trusted_file(path: Union[str, os.PathLike]) -> bool:
    """Tệp dùng chung của máy có đáng tin không: cả tệp LẪN thư mục chứa nó đều phải do quản trị viên tạo ra."""
    path = Path(path)
    return is_trusted(path.parent) and is_trusted(path)     # ◄ thư mục không đạt thì dừng ngay, không cần xét tệp
```

**Lỗ hổng mà hai hàm này chặn.** `C:\ProgramData` mặc định cho mọi tài khoản Windows tạo tệp và thư mục con mới. Tình huống: máy dùng chung, quản trị viên chưa cấp cấu hình. Một người dùng thường tự tạo `C:\ProgramData\DucQuan\` cùng các tệp bên trong, ghi địa chỉ máy chủ của họ. Nếu phần mềm cứ thấy tệp là dùng, nó sẽ gửi tài khoản dịch vụ hoặc mật khẩu đăng nhập của những người khác tới máy chủ đó. Mã hóa DPAPI không giúp được gì, vì giá trị dạng thường vẫn được chấp nhận.

**Vì sao xét chủ sở hữu.** Nội dung tệp thì ai cũng viết giả được. Chủ sở hữu thì không: tệp do người dùng thường tạo ghi tên họ, và họ không tự đổi được thành Administrators.

**Vì sao xét cả thư mục.** Người tạo ra thư mục sửa được quyền trên nó, nên có thể thay tệp bên trong. Một tệp tốt nằm trong thư mục của người khác vẫn không đáng tin.

Với đường dẫn không tồn tại, `is_trusted()` trả `False`. Vì vậy các nơi cần phân biệt "không có" với "không đáng tin" đều gọi `os.path.lexists()` trước. Bản dành cho người quản trị: [mục 8.4 của `HUONG_DAN_KHOA_BI_MAT.md`](../HUONG_DAN_KHOA_BI_MAT.md#84-phần-mềm-chỉ-tin-tệp-do-quản-trị-viên-tạo-ra).

### Dòng 213–227 — `check_machine_file()`: cảnh báo và quyết định dùng hay bỏ qua

```python
# ◄ dấu * buộc enforce và command phải truyền theo tên, đọc nơi gọi là hiểu ngay
def check_machine_file(path: Union[str, os.PathLike], *, enforce: bool, command: str) -> bool:
    """
    Tệp dùng chung của máy (database.json, secrets.json) có được dùng không.
    Tệp không do quản trị viên tạo ra: ghi cảnh báo vào log (một lần cho mỗi tệp), rồi trả False nếu
    `enforce` bật (bỏ qua tệp), True nếu không (vẫn dùng). `command` là lệnh cấp lại, để nhắc trong cảnh báo.
    """
    if is_trusted_file(path):
        return True                                         # ◄ trường hợp bình thường: không ghi gì vào log
    if str(path) not in _warned_untrusted:                  # ◄ tệp này chưa bị nhắc trong lần chạy hiện tại
        _warned_untrusted.add(str(path))                    # ◄ nhớ lại để lần đọc sau không nhắc nữa
        logger.warning(
            "%s không do quản trị viên tạo ra (chủ sở hữu của tệp hoặc của thư mục chứa nó không phải "
            "Administrators/SYSTEM)%s. Hãy chạy lại %s bằng quyền Administrator trên máy này.",
            path, ": BỎ QUA tệp này" if enforce else "", command)    # ◄ chỉ ghi "BỎ QUA" khi thật sự bỏ qua
    return not enforce                                      # ◄ enforce=True -> False (bỏ qua tệp); enforce=False -> True (vẫn dùng)
```

Một hàm dùng chung cho hai tệp:

| Tệp | Nơi gọi | `enforce` | Khi không đáng tin |
|---|---|---|---|
| `database.json` | `read_machine_config()`, `is_machine_config_locked()` | `IGNORE_UNTRUSTED_MACHINE_CONFIG` (mặc định `False`) | cảnh báo, vẫn dùng |
| `secrets.json` | `_machine_values()` của `src/services/secret_store.py` | luôn `True` | cảnh báo, bỏ qua cả tệp |

Phải nhớ tệp đã cảnh báo vì các hàm này chạy nhiều lần: kho khóa được đọc lại ở mỗi lần tìm khóa. Không có `_warned_untrusted` thì log sẽ đầy những dòng giống nhau.

### Dòng 230–261 — `read_machine_config()`: đọc tệp, kiểm tra nguồn gốc và giải mã

```python
# ---------------------------------------------------------------------------
# Đọc / ghi / xóa
# ---------------------------------------------------------------------------

def read_machine_config(path: Union[str, os.PathLike, None] = None) -> Dict[str, Any]:
    """
    Đọc cấu hình chung của máy. Trả về dict với mật khẩu Ở DẠNG THƯỜNG (chỉ giữ trong bộ nhớ).
    - Không có tệp -> {}.
    - Tệp hỏng -> MachineConfigError; mật khẩu không giải mã được -> MachineSecretError.
    """
    path = Path(path) if path else machine_config_path()    # ◄ không truyền path thì dùng tệp thật trong %PROGRAMDATA%
    try:
        with open(path, "r", encoding="utf-8-sig") as stream:    # ◄ utf-8-sig: chấp nhận cả tệp có BOM
            raw = json.load(stream)
    except FileNotFoundError:                               # ◄ phải đứng trước OSError vì FileNotFoundError là lớp con của OSError
        return {}                                           # ◄ máy chưa được cấp cấu hình chung: chuyện bình thường, không phải lỗi
    except (OSError, ValueError) as exc:                    # ◄ không có quyền đọc, hoặc JSON hỏng (JSONDecodeError là lớp con của ValueError)
        raise MachineConfigError(f"Không đọc được cấu hình chung của máy {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise MachineConfigError(f"Tệp {path} phải chứa một JSON object")
    # ◄ tệp không do quản trị viên tạo ra: ghi cảnh báo; hằng cấu hình quyết định dùng tiếp hay bỏ qua
    if not check_machine_file(path, enforce=IGNORE_UNTRUSTED_MACHINE_CONFIG, command="--provision-db"):
        return {}                                           # ◄ chỉ tới đây khi IGNORE_UNTRUSTED_MACHINE_CONFIG = True: coi như máy không có tệp chung

    values = {name: raw[name] for name in ALLOWED_FIELDS if name in raw}    # ◄ chỉ giữ các trường thuộc danh sách trắng
    values[LOCK_FIELD] = bool(raw.get(LOCK_FIELD, False))   # ◄ kết quả luôn có khóa "locked", mặc định False
    password = values.get("password")
    if isinstance(password, str) and password.startswith(MACHINE_PREFIX):
        values["password"] = unprotect_machine_text(password)    # ◄ giải mã; hỏng thì MachineSecretError đi thẳng ra nơi gọi
    elif password:
        # Ai đó (có quyền Admin) sửa tay và ghi mật khẩu dạng thường: vẫn dùng, nhưng nhắc chạy lại lệnh
        logger.warning("Mật khẩu trong %s đang ở dạng thường. Hãy chạy lại --provision-db để mã hóa.", path)
    return values
```

Hai nơi gọi hàm này: `_read_machine_file()` trong `src/services/db_config.py` (mỗi lần phần mềm khởi động) và lệnh `--show-machine-db` trong `run_cli()`.

- Khi tệp được dùng, kết quả luôn có khóa `locked`, nên dict không bao giờ rỗng. `{}` có hai nghĩa: máy không có tệp chung, hoặc tệp bị bỏ qua vì không do quản trị viên tạo ra (chỉ khi `IGNORE_UNTRUSTED_MACHINE_CONFIG` là `True`). `_read_machine_file()` xử lý cả hai như nhau ở câu `if not raw`: nguồn này không đóng góp gì.
- Việc kiểm tra nguồn gốc đứng sau bước đọc JSON, nên một tệp hỏng luôn báo `MachineConfigError`, dù ai tạo ra nó.
- Khác với tệp của người dùng, mật khẩu dạng thường trong tệp chung **không** được tự mã hóa lại. Phần mềm chạy bằng quyền người dùng thường, mà người dùng thường chỉ có quyền đọc thư mục này. Hàm chỉ ghi cảnh báo vào log.
- `bool(raw.get(LOCK_FIELD, False))` coi mọi giá trị "khác rỗng" là khóa. Nếu ai đó sửa tay và viết `"locked": "false"` (chuỗi, có dấu nháy) thì kết quả là **khóa**. Trong tệp phải viết `true` hoặc `false` kiểu JSON, không có dấu nháy.

### Dòng 264–274 — `is_machine_config_locked()`: đọc riêng cờ khóa

```python
def is_machine_config_locked(path: Union[str, os.PathLike, None] = None) -> bool:
    """Cấu hình chung có bật "locked" không (không cần giải mã mật khẩu)."""
    path = Path(path) if path else machine_config_path()
    try:
        with open(path, "r", encoding="utf-8-sig") as stream:
            raw = json.load(stream)
    except (OSError, ValueError):
        return False                                        # ◄ không có tệp, không đọc được hoặc JSON hỏng: coi như không khóa
    if not isinstance(raw, dict) or not raw.get(LOCK_FIELD, False):
        return False                                        # ◄ không phải JSON object, hoặc không bật locked: khỏi cần xét ai tạo tệp
    # ◄ có locked: tệp đáng tin -> True; không đáng tin -> chỉ True khi đang chọn vẫn dùng tệp đó
    return check_machine_file(path, enforce=IGNORE_UNTRUSTED_MACHINE_CONFIG, command="--provision-db")
```

Hàm này tồn tại riêng vì có lúc cần biết cờ khóa mà không giải mã được mật khẩu (tệp chép từ máy khác). `configuration_locked()` của `db_config.py` gọi nó mỗi lần màn hình đăng nhập được tạo, và `_read_machine_file()` gọi nó trong nhánh `MachineSecretError`. Khi tệp hỏng, hàm trả `False`: tệp hỏng không được phép chặn người dùng tự cấu hình lại.

Hàm dùng cùng phép kiểm với `read_machine_config()`. Nếu chỉ một bên kiểm tra, một tệp bị bỏ qua phần thông số vẫn có thể khóa màn hình cấu hình, và người dùng không còn cách nào kết nối.

### Dòng 277–304 — `write_machine_config()`: mã hóa, chuẩn bị thư mục, ghi tệp

```python
# ◄ dấu * trong danh sách tham số buộc locked và restrict_access phải truyền theo tên
def write_machine_config(values: Dict[str, Any], path: Union[str, os.PathLike, None] = None, *,
                         locked: bool = False, restrict_access: bool = True) -> Path:
    """
    Ghi cấu hình chung (mật khẩu được mã hóa phạm vi máy) rồi đặt quyền truy cập cho thư mục/tệp.
    `values` phải là thông số ĐÃ KIỂM TRA (xem provision_from_file). Cần quyền Administrator.
    """
    path = Path(path) if path else machine_config_path()
    # ◄ chỉ lấy các trường thuộc danh sách trắng và có giá trị; trường None không được ghi vào tệp
    payload: Dict[str, Any] = {name: values[name] for name in ALLOWED_FIELDS
                               if values.get(name) is not None}
    if payload.get("auth_mode") == "windows":
        # Đăng nhập bằng tài khoản Windows: không có gì bí mật để lưu
        payload.pop("username", None)
        payload.pop("password", None)
    if payload.get("password"):
        payload["password"] = protect_machine_text(payload["password"])    # ◄ thay mật khẩu thường bằng "dpapi-machine:<base64>"
    payload[LOCK_FIELD] = bool(locked)                      # ◄ luôn ghi rõ true hoặc false

    if restrict_access:                                     # ◄ bài kiểm thử truyền False để không chạy icacls, không đổi tên thư mục nào
        # Khóa thư mục TRƯỚC khi ghi để tệp tạm và tệp chính sinh ra đã kế thừa quyền đúng
        prepare_machine_folder(path.parent)                 # ◄ tạo thư mục nếu chưa có, thay thư mục không đáng tin, rồi khóa quyền
    else:
        path.parent.mkdir(parents=True, exist_ok=True)      # ◄ kiểm thử: chỉ cần có thư mục
    # ◄ ensure_ascii=False giữ nguyên chữ có dấu; indent=2 cho dễ đọc; atomic_write ghi qua tệp tạm rồi đổi tên
    atomic_write(path, json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"))
    if restrict_access:
        # Tệp vừa ghi mang chủ sở hữu mặc định của tiến trình đang chạy; đặt hẳn thành nhóm Administrators
        # để không phụ thuộc vào cách Windows trên máy này chọn mặc định (is_trusted dựa vào chủ sở hữu)
        set_admin_owner(path)                               # ◄ từ đây is_trusted_file() mới chắc chắn nhận ra tệp này
    return path
```

**Vì sao khóa thư mục trước khi ghi.** `atomic_write()` tạo tệp tạm ngay trong thư mục đích rồi đổi tên thành `database.json`. Trên NTFS, tệp mới nhận quyền từ thư mục chứa nó vào lúc được tạo. Đặt quyền cho thư mục trước thì cả tệp tạm lẫn tệp chính sinh ra đã ở trạng thái "Users chỉ đọc"; không có khoảng thời gian nào tệp nằm trên đĩa với quyền mặc định rộng rãi của `C:\ProgramData`.

**Vì sao còn đặt chủ sở hữu sau khi ghi.** Quyền thì kế thừa từ thư mục, chủ sở hữu thì không: nó do tiến trình tạo tệp quyết định. `atomic_write()` lại luôn tạo tệp mới, nên mỗi lần ghi phải đặt lại. Đặt thẳng thành Administrators thì không phải phụ thuộc vào giá trị mặc định của từng máy.

Nếu `prepare_machine_folder()` thất bại, nó ném `MachineConfigError` và tệp không được ghi. Nếu `set_admin_owner()` ở bước cuối thất bại thì tệp đã nằm trên đĩa nhưng lệnh vẫn báo lỗi, để quản trị viên xử lý rồi chạy lại.

### Dòng 307–314 — `remove_machine_config()`: xóa tệp

```python
def remove_machine_config(path: Union[str, os.PathLike, None] = None) -> bool:
    """Xóa cấu hình chung của máy. Trả về True nếu có tệp để xóa."""
    path = Path(path) if path else machine_config_path()
    try:
        path.unlink()                                           # ◄ chỉ xóa tệp; thư mục C:\ProgramData\DucQuan và quyền của nó được giữ lại
        return True
    except FileNotFoundError:
        return False                                            # ◄ không có tệp để xóa: không coi là lỗi
```

Hàm chỉ bắt `FileNotFoundError`. Các lỗi khác của hệ điều hành (tệp đang bị chương trình khác giữ, đĩa lỗi) đi thẳng ra ngoài. `run_cli()` bắt chúng (dòng 586), in một dòng "LỖI: không xóa được ..." và trả mã thoát 1.

### Dòng 317–334 — `_icacls()` và `set_admin_owner()`: chạy `icacls` có kiểm tra lỗi

```python
# ◄ *options gom các tham số còn lại thành một bộ, nối thẳng vào dòng lệnh icacls
def _icacls(target: Path, *options: str) -> None:
    """
    Chạy `icacls <target> <options> /L /Q`; lỗi thì ném MachineConfigError kèm lời báo của icacls.
      /L  `target` là liên kết tượng trưng thì làm trên chính liên kết, không phải trên nơi nó trỏ tới.
    KHÔNG thêm /C ("gặp lỗi vẫn làm tiếp"): có /C thì icacls trả mã thoát 0 cả khi không đổi được quyền, lệnh
    cấp sẽ báo thành công trong khi thư mục chưa hề được khóa.
    """
    # ◄ danh sách tham số, không đi qua shell; /L: không đi theo liên kết tượng trưng; /Q: không in các dòng thành công
    # ◄ capture_output: giữ lại stdout/stderr để báo lỗi; text=True: nhận chuỗi thay vì byte
    result = subprocess.run(["icacls", str(target), *options, "/L", "/Q"], capture_output=True, text=True,
                            check=False, creationflags=_CREATE_NO_WINDOW)  # ◄ check=False: tự xét returncode bên dưới; cờ NO_WINDOW: không nháy cửa sổ đen
    if result.returncode != 0:                              # ◄ khác 0 là icacls không làm được trọn việc
        detail = (result.stderr or result.stdout or "").strip()  # ◄ lấy lời báo lỗi của icacls, ưu tiên stderr
        raise MachineConfigError(f"Không đặt được quyền truy cập cho {target}: {detail}")


def set_admin_owner(path: Path) -> None:
    """Đặt chủ sở hữu của MỘT tệp/thư mục là nhóm Administrators: dấu hiệu "do quản trị viên tạo ra" (xem is_trusted)."""
    if os.name == "nt":                                     # ◄ hệ điều hành khác không có icacls: bỏ qua
        _icacls(path, "/setowner", _SID_ADMINISTRATORS)     # ◄ chỉ đúng một tệp/thư mục, không đi vào bên trong
```

**Vì sao không có `/C`.** `/C` nghĩa là "gặp lỗi vẫn làm tiếp". Đã chạy thử trên Windows 11: khi không đổi được chủ sở hữu, `icacls ... /C` in `Failed processing 1 files` nhưng vẫn trả mã thoát 0; bỏ `/C` thì mã thoát là 1307 hoặc 2. Phép kiểm `returncode != 0` chỉ có ý nghĩa khi không dùng `/C`. Có `/C`, lệnh cấp sẽ báo thành công trong khi thư mục chưa hề được khóa.

**Vì sao có `/L`.** Theo tài liệu của `icacls`, `/L` làm lệnh tác động lên chính liên kết tượng trưng (symlink) thay vì nơi nó trỏ tới. Trường hợp symlink chưa được chạy thử, vì tài khoản dùng để thử không có quyền tạo symlink. Với junction thì đã thử: `icacls <junction>` không kèm `/T` đổi quyền của chính junction, nơi nó trỏ tới không đổi.

`secret_store.py` cũng gọi `set_admin_owner()` sau mỗi lần ghi `secrets.json`.

### Dòng 337–365 — `_restrict_access()`: đặt quyền NTFS cho thư mục

```python
def _restrict_access(folder: Path) -> None:
    """
    Đặt quyền NTFS cho thư mục cấu hình chung:
      - chủ sở hữu: nhóm Administrators (người dùng thường không thể tự cấp lại quyền cho mình);
      - SYSTEM, Administrators: toàn quyền; Users: chỉ đọc. (OI)(CI) = tệp và thư mục con tạo ra SAU ĐÓ
        tự mang đúng các quyền này;
      - bỏ quyền kế thừa từ C:\\ProgramData (mặc định cho Users quyền TẠO tệp trong đó);
      - gỡ mọi quyền từng được cấp RIÊNG trên thư mục (/reset). /grant:r chỉ thay quyền của ba nhóm nêu tên:
        không có /reset thì quyền của một tài khoản khác (ví dụ người đã tạo sẵn thư mục trước lần cấp đầu
        tiên bằng bản cũ) vẫn còn nguyên, kể cả trên các tệp ghi vào sau này.

    Chỉ đổi quyền của CHÍNH thư mục, không dùng /T (áp dụng cho mọi thứ bên trong):
      - icacls /T đi xuyên qua liên kết thư mục (junction). Một liên kết đặt sẵn bên trong sẽ khiến lệnh chạy
        bằng quyền Administrator đổi quyền của cả một cây thư mục ở nơi khác;
      - đổi chủ sở hữu hàng loạt sẽ biến tệp do người dùng thường đặt sẵn thành "của Administrators", làm
        is_trusted() không còn nhận ra.
    Tệp do lệnh cấp ghi ra được đặt chủ sở hữu riêng sau khi ghi (set_admin_owner).
    """
    if os.name != "nt":
        return                                              # ◄ không phải Windows thì không có icacls: bỏ qua
    set_admin_owner(folder)                                 # ◄ bước 1: chủ sở hữu thành nhóm Administrators
    # Sau /reset và trước lệnh kế tiếp, thư mục tạm mang quyền kế thừa của C:\ProgramData (Users tạo được tệp
    # mới). Tệp tạo chen vào lúc đó thuộc về người tạo ra nó nên is_trusted() không nhận; tệp đang có thì họ
    # không sửa, không xóa được.
    _icacls(folder, "/reset")                               # ◄ bước 2: xóa mọi quyền cấp riêng trên thư mục, chỉ còn quyền kế thừa từ thư mục cha
    # ◄ bước 3: /inheritance:r gỡ nốt mọi quyền kế thừa từ thư mục cha
    # ◄ /grant:r cấp quyền và THAY quyền đã cấp riêng trước đó của đúng tài khoản được nêu
    _icacls(folder, "/inheritance:r",
            "/grant:r", f"{_SID_SYSTEM}:(OI)(CI)F",         # ◄ SYSTEM: F = toàn quyền
            "/grant:r", f"{_SID_ADMINISTRATORS}:(OI)(CI)F",  # ◄ nhóm Administrators: toàn quyền
            "/grant:r", f"{_SID_USERS}:(OI)(CI)RX")         # ◄ RX = đọc và thực thi: đọc được nhưng không sửa, không xóa, không tạo tệp
```

**Vì sao phải đổi chủ sở hữu.** Trên NTFS, chủ sở hữu của một thư mục luôn sửa được bảng quyền của nó, dù bảng quyền không cho họ gì. Đặt chủ sở hữu là Administrators thì không người dùng thường nào tự mở lại quyền được.

**Vì sao cần `/reset`.** Lệnh ở bước 3 chỉ gỡ quyền kế thừa và thay quyền của ba tài khoản được nêu tên. Đã chạy thử trên Windows 11 với một thư mục từng được cấp riêng `Everyone:(OI)(CI)F`:

| Cách làm | Kết quả |
|---|---|
| Không có `/reset` | Dòng `Everyone` toàn quyền vẫn còn nguyên, kể cả trên tệp bên trong |
| Có `/reset` trước bước 3 | Còn đúng ba dòng: SYSTEM, Administrators, Users |

Tình huống thật cần tới nó: thư mục từng do người dùng thường tạo, rồi một lệnh cấp bản cũ đã đổi chủ sở hữu thành Administrators. `is_trusted()` tin thư mục đó và dùng lại, nên quyền cài sẵn phải được gỡ ở đây.

**Khoảng hở giữa hai lệnh.** Sau `/reset` và trước bước 3, thư mục tạm mang quyền kế thừa của `C:\ProgramData`, tức Users tạo được tệp mới trong đó. Khoảng này rất ngắn và không gây hại lâu dài: tệp tạo chen vào mang tên người tạo ở mục chủ sở hữu nên `is_trusted()` không nhận, còn tệp đang có thì họ không sửa, không xóa được.

**Vì sao không dùng `/T`.** `/T` áp dụng lệnh cho mọi thứ bên trong thư mục. Đã chạy thử trên Windows 11: `icacls ... /T` đi xuyên qua junction, các tệp ở nơi junction trỏ tới cũng bị đổi quyền. Một người dùng thường chỉ cần đặt sẵn một junction trong thư mục là khiến quản trị viên đổi quyền của cả một cây thư mục ở nơi khác. Ngoài ra, đổi chủ sở hữu hàng loạt sẽ "hợp thức hóa" các tệp họ đặt sẵn.

**Bỏ `/T` thì tệp có sẵn ra sao.** Cũng đã thử: sau lệnh đặt quyền chỉ trên thư mục, tệp có sẵn bên trong vẫn nhận đúng ba quyền mới (dạng kế thừa, `icacls` hiện chữ `(I)`). Tiến trình thường đọc được nhưng không tạo và không sửa được tệp.

**Tự kiểm tra trên một máy.** Chạy `icacls C:\ProgramData\DucQuan` sau khi cấp: kết quả chỉ được có ba dòng cho SYSTEM, Administrators và Users.

### Dòng 368–407 — `prepare_machine_folder()`: có một thư mục đáng tin trước khi ghi

```python
def prepare_machine_folder(folder: Union[str, os.PathLike]) -> Optional[Path]:
    """
    Chuẩn bị thư mục cấu hình chung trước khi ghi: tạo nếu chưa có rồi đặt quyền (xem _restrict_access).

    Thư mục ĐÃ CÓ mà không do quản trị viên tạo ra (người dùng thường tạo sẵn, hoặc là một liên kết trỏ đi
    nơi khác) thì bị đổi tên sang một bên và thay bằng thư mục mới. Không dùng lại được thư mục đó: người tạo
    ra nó có thể đang giữ sẵn quyền trên nó (một chương trình đã mở thư mục từ trước vẫn giữ quyền cũ sau khi
    quyền bị đổi); còn nếu nó là liên kết thì tệp ghi "vào thư mục" thật ra nằm ở nơi liên kết trỏ tới, nơi
    người tạo liên kết có toàn quyền. Trả về đường dẫn mới của thư mục bị gạt đi, hoặc None.
    """
    folder = Path(folder)
    if os.name != "nt":
        folder.mkdir(parents=True, exist_ok=True)           # ◄ hệ điều hành khác: chỉ cần thư mục tồn tại
        return None
    set_aside = None                                        # ◄ đường dẫn mới của thư mục bị gạt đi; None = không phải gạt gì
    folder.parent.mkdir(parents=True, exist_ok=True)        # ◄ bảo đảm có thư mục cha (C:\ProgramData)
    for _ in range(3):                                      # ◄ tối đa ba vòng, tránh chạy mãi nếu có kẻ liên tục chen vào
        # ◄ lexists: True cả với liên kết hỏng (trỏ tới nơi không còn), exists() thì bỏ sót trường hợp này
        if os.path.lexists(folder):
            if is_trusted(folder):
                break                                       # ◄ của quản trị viên: dùng lại, các tệp đang có bên trong được giữ
            set_aside = _set_aside(folder)                  # ◄ đổi tên nó đi; sau đó tên cũ còn trống
        try:
            # KHÔNG dùng exist_ok: nếu ai đó vừa tạo chen một thư mục (hoặc liên kết) cùng tên thì phải kiểm
            # tra lại từ đầu, không được đặt quyền lên thứ họ vừa tạo
            os.mkdir(folder)                                # ◄ chỉ thành công khi chính lệnh này tạo ra thư mục
            break                                           # ◄ thư mục mới tinh, ra khỏi vòng lặp
        except FileExistsError:
            continue                                        # ◄ có ai vừa tạo chen: quay lại kiểm tra từ đầu
    # ◄ else của for: chỉ chạy khi hết ba vòng mà không gặp break
    else:
        raise MachineConfigError(
            f"Không chuẩn bị được thư mục {folder}: liên tục có chương trình khác tạo lại nó. "
            "Hãy kiểm tra máy này rồi chạy lại.")
    _restrict_access(folder)                                # ◄ chủ sở hữu, gỡ quyền cũ, đặt quyền mới
    if not is_trusted(folder):                              # ◄ kiểm tra LẦN HAI, ngay trước khi nơi gọi ghi tệp vào
        # Giữa lúc kiểm tra ở trên và lúc đặt quyền, thư mục đã bị thay bằng thứ khác (chỉ làm được khi một tài
        # khoản thường còn quyền riêng trên thư mục cũ). Không ghi gì vào đó.
        raise MachineConfigError(                           # ◄ dừng cả lệnh cấp: chưa có mật khẩu nào được ghi ra
            f"{folder} đã bị thay đổi trong lúc đặt quyền (nay là một liên kết, hoặc không đọc được chủ sở hữu). "
            "Hãy kiểm tra máy này rồi chạy lại.")
    return set_aside                                        # ◄ cho nơi gọi biết có thư mục nào bị gạt đi không
```

**Ba tình huống khi chạy lệnh cấp**

1. Chưa có `C:\ProgramData\DucQuan`: tạo mới rồi khóa quyền.
2. Đã có, do quản trị viên tạo: dùng lại, chỉ đặt lại quyền.
3. Đã có, do người dùng thường tạo hoặc là một liên kết: đổi tên thành `DucQuan.khong-tin-cay`, in cảnh báo, tạo thư mục mới rồi khóa quyền.

**Vì sao không sửa quyền rồi dùng lại ở trường hợp 3.** Người tạo ra thư mục có thể đang giữ sẵn quyền trên nó. Quyền cấp riêng thì `/reset` gỡ được, nhưng một chương trình đã mở thư mục từ trước vẫn giữ quyền cũ sau khi bảng quyền đổi. Còn nếu nó là liên kết, tệp ghi "vào thư mục" thật ra nằm ở nơi liên kết trỏ tới, nơi người tạo liên kết có toàn quyền.

**Vì sao `os.mkdir` không có `exist_ok`.** Giữa lúc đổi tên và lúc tạo mới có một khoảng rất ngắn để người khác tạo chen thư mục cùng tên. `mkdir(exist_ok=True)` sẽ im lặng nhận thư mục đó; `os.mkdir` thì báo `FileExistsError` và vòng lặp kiểm tra lại từ đầu.

**Vì sao kiểm tra lại sau khi đặt quyền.** Giữa phép kiểm ở dòng 386 và lúc đặt quyền xong, một tài khoản thường còn quyền riêng trên thư mục cũ có thể thay nó bằng một liên kết. `is_trusted()` luôn từ chối liên kết, nên hàm ném `MachineConfigError` và không tệp nào được ghi vào nơi liên kết trỏ tới. Ca `test_a_folder_swapped_while_being_locked_down_is_refused` chốt hành vi này.

**Lưu ý cho người quản trị.** Cả thư mục bị đổi tên, nên mọi tệp trong đó đi theo. `database.json` và `secrets.json` nằm chung thư mục: nếu `--provision-secrets` gạt thư mục sang một bên thì `database.json` cũ cũng không còn ở vị trí phần mềm đọc, và phải chạy lại `--provision-db` (chiều ngược lại cũng vậy). Lệnh cấp in tên các tệp bị bỏ lại để bạn biết phải cấp lại loại nào (xem `_set_aside()` ngay dưới).

### Dòng 410–430 — `_set_aside()`: đổi tên sang một bên

```python
def _set_aside(path: Path) -> Path:
    """Đổi tên `path` thành `path` + UNTRUSTED_SUFFIX (thêm số nếu tên đó đã có). Trả về đường dẫn mới."""
    for index in range(100):
        # ◄ index or '': lần đầu không thêm số -> DucQuan.khong-tin-cay, rồi ...cay1, ...cay2
        target = path.with_name(f"{path.name}{UNTRUSTED_SUFFIX}{index or ''}")
        if os.path.lexists(target):                         # ◄ tên này đã có từ lần trước: thử số kế tiếp
            continue
        try:
            path.rename(target)                             # ◄ đổi tên chính thư mục hoặc chính liên kết, không đụng tới nơi liên kết trỏ tới
        # ◄ ví dụ có chương trình đang mở tệp bên trong: dừng lệnh cấp, không ghi gì
        except OSError as exc:
            raise MachineConfigError(
                f"{path} không do quản trị viên tạo ra và không đổi tên được ({exc}). "
                "Hãy xóa thủ công rồi chạy lại.") from exc
        # ◄ in ra màn hình lẫn log: đây là dấu hiệu bất thường, quản trị viên cần xem
        _print(f"CẢNH BÁO: {path} không do quản trị viên tạo ra (có thể do một người dùng thường tạo sẵn). "
               f"Đã đổi tên thành {target.name} và tạo thư mục mới; hãy kiểm tra rồi xóa thư mục cũ.")
        # database.json và secrets.json nằm chung một thư mục: cấp một loại sẽ mang cả tệp của loại kia đi theo
        left_behind = _config_files_in(target)              # ◄ hàm ngay bên dưới: tên các tệp cấu hình nằm trong thư mục vừa đổi tên
        if left_behind:                                     # ◄ không có tệp nào bị bỏ lại thì không in thêm
            # ◄ nêu tên từng tệp: cấp database.json mà secrets.json đi theo thư mục cũ thì phải cấp lại cả secrets.json
            _print(f"  Thư mục cũ đang có {', '.join(left_behind)}: phần mềm KHÔNG còn dùng các tệp đó. Tệp nào máy "
                   "này vẫn cần thì cấp lại bằng lệnh tương ứng (--provision-db, --provision-secrets).")
        return target                                       # ◄ đường dẫn mới, để prepare_machine_folder() trả lại cho nơi gọi
    # ◄ đã thử đủ 100 tên
    raise MachineConfigError(f"Không đổi tên được {path}: đã có quá nhiều bản {UNTRUSTED_SUFFIX}. Hãy xóa bớt.")
```

Hàm đổi tên chứ không xóa: thư mục có thể chỉ là do ai đó tạo nhầm, và nội dung bên trong là bằng chứng để quản trị viên tìm hiểu. Xem xong thì tự xóa.

Ví dụ: máy đang có cả hai tệp trong một thư mục không đáng tin, quản trị viên chạy `--provision-db`. Lệnh ghi `database.json` mới, đồng thời in "Thư mục cũ đang có database.json, secrets.json: phần mềm KHÔNG còn dùng các tệp đó...". Quản trị viên biết phải chạy thêm `--provision-secrets` nếu máy này cần kho khóa.

### Dòng 433–445 — `_config_files_in()`: hai tệp cấu hình có nằm trong thư mục đó không

```python
def _config_files_in(folder: Path) -> List[str]:
    """Tên các tệp cấu hình chung đang nằm trong `folder`; chỉ dùng để báo cho quản trị viên biết.

    Thư mục do người khác tạo có thể chặn cả quản trị viên đọc bên trong, hoặc là một liên kết. Khi đó trả về danh
    sách rỗng: việc báo tin này không được làm lệnh cấp cấu hình dừng giữa chừng, lúc thư mục cũ đã bị đổi tên.
    """
    try:
        # ◄ là liên kết (symlink hoặc junction) thì không nhìn vào trong: tệp ở đó thuộc về nơi liên kết trỏ tới
        if folder.is_symlink() or os.path.isjunction(folder):
            return []
        # ◄ FILE_PATH["DATABASE_CONFIG"] là "database.json", FILE_PATH["SECRETS"] là "secrets.json"
        # ◄ sorted(): thứ tự tên trong lời báo luôn như nhau
        return sorted(name for name in (FILE_PATH["DATABASE_CONFIG"], FILE_PATH["SECRETS"])
                      if (folder / name).is_file())
    except OSError:                                         # ◄ PermissionError là một OSError: Windows từ chối cho đọc bên trong
        return []                                           # ◄ coi như không biết: không in dòng báo tệp, lệnh cấp chạy tiếp
```

Hàm này chỉ phục vụ dòng "Thư mục cũ đang có ..." của `_set_aside()`. Nó tách riêng vì một lý do: việc nhìn vào trong thư mục lạ có thể thất bại, và thất bại đó không được làm hỏng lệnh cấp cấu hình.

**Vì sao phải bắt `OSError`.** `Path.is_file()` chỉ tự nuốt các lỗi kiểu "không có tệp". Khi tệp có thật nhưng Windows không cho đọc, nó ném `PermissionError`. Đã chạy thử trên Windows 11 với Python 3.12, trong một thư mục tạm:

| Quyền của tài khoản đang chạy trên thư mục lạ | Đổi tên thư mục | `is_file()` với tệp có thật bên trong |
|---|---|---|
| Không có quyền gì (chỉ SYSTEM có quyền) | Bị từ chối (`PermissionError`), dù có toàn quyền ở thư mục cha | Ném `PermissionError` |
| Chỉ có quyền xóa và đồng bộ (`DE,S`) | Được | Ném `PermissionError` |

Dòng thứ nhất kết thúc ở `_set_aside()`: không đổi tên được nên lệnh dừng với lời báo "không do quản trị viên tạo ra và không đổi tên được ... Hãy xóa thủ công rồi chạy lại", chưa có gì thay đổi trên đĩa. Dòng thứ hai là trường hợp hàm này xử lý: thư mục đã đổi tên xong, nhưng không đọc được bên trong. Nếu để lỗi đó đi ra ngoài thì lệnh cấp dừng đúng lúc thư mục cũ đã bị gạt đi mà thư mục mới chưa được tạo; quản trị viên phải chạy lại lần hai. Nay lệnh chạy tiếp và ghi tệp mới, chỉ thiếu dòng nêu tên tệp bị bỏ lại. Dòng CẢNH BÁO phía trên vẫn nhắc quản trị viên kiểm tra thư mục cũ.

Với tệp không tồn tại, `is_file()` trả `False` ở cả hai dòng của bảng, nên thư mục lạ không chứa tệp cấu hình nào thì không gặp lỗi này.

### Dòng 448–453 — `masked()`: che mật khẩu trước khi in

```python
def masked(values: Dict[str, Any]) -> Dict[str, Any]:
    """Bản sao để hiển thị/ghi log: mật khẩu bị che."""
    shown = dict(values)                                        # ◄ sao chép để không sửa vào dict gốc
    if shown.get("password"):
        shown["password"] = "********"                          # ◄ luôn tám dấu sao: không lộ cả độ dài mật khẩu
    return shown
```

### Dòng 456–490 — `provision_from_file()`: cấp cấu hình từ tệp nguồn

```python
# ---------------------------------------------------------------------------
# Cấp cấu hình từ tệp nguồn (dùng bởi dòng lệnh --provision-db)
# ---------------------------------------------------------------------------

# ◄ source là tệp nguồn dạng thường; environ, target, restrict_access tồn tại chủ yếu để bài kiểm thử thay thế
def provision_from_file(source: Union[str, os.PathLike], *, locked: bool = False,
                        environ: Optional[Dict[str, str]] = None,
                        target: Union[str, os.PathLike, None] = None,
                        restrict_access: bool = True) -> Path:
    """
    Đọc tệp nguồn, kiểm tra thông số (giống hệt khi phần mềm khởi động) rồi ghi cấu hình chung.
    Ném MachineConfigError nếu tệp nguồn sai/thiếu thông số.
    """
    # Nhập muộn để tránh vòng lặp import (db_config cũng nhập module này)
    from services.db_config import DatabaseConfigError, settings_from_mapping  # pylint: disable=import-outside-toplevel

    environ = os.environ if environ is None else environ       # ◄ lúc chạy thật dùng biến môi trường của tiến trình
    try:
        with open(source, "r", encoding="utf-8-sig") as stream:
            raw = json.load(stream)
    except (OSError, ValueError) as exc:                        # ◄ không thấy tệp, không có quyền đọc, hoặc JSON sai cú pháp
        raise MachineConfigError(f"Không đọc được tệp nguồn {source}: {exc}") from exc
    if not isinstance(raw, dict):
        raise MachineConfigError(f"Tệp nguồn {source} phải chứa một JSON object")

    values = {name: raw[name] for name in ALLOWED_FIELDS if raw.get(name) is not None}   # ◄ lọc theo danh sách trắng, bỏ trường null
    # ◄ tệp nguồn không ghi mật khẩu thì lấy từ biến môi trường DB_PROVISION_PASSWORD (nếu có)
    if not values.get("password") and environ.get(PROVISION_PASSWORD_VARIABLE):
        values["password"] = environ[PROVISION_PASSWORD_VARIABLE]

    try:
        # Kiểm tra đủ & đúng kiểu (server, database, auth_mode, username/password khi auth_mode=sql...)
        settings = settings_from_mapping(values)                # ◄ dùng đúng bộ kiểm tra của db_config.py
    except DatabaseConfigError as exc:
        raise MachineConfigError(f"Tệp nguồn chưa hợp lệ: {exc}") from exc
    checked = {name: getattr(settings, name) for name in ALLOWED_FIELDS}   # ◄ lấy lại 12 trường đã ép kiểu và đã điền giá trị mặc định
    return write_machine_config(checked, target, locked=locked, restrict_access=restrict_access)
```

Điểm chính của hàm là kiểm tra **trước** khi ghi, bằng chính `settings_from_mapping()` mà phần mềm dùng lúc khởi động. Tệp nguồn thiếu `server`, sai `auth_mode` hay thiếu mật khẩu ở chế độ `sql` bị từ chối ngay trên dòng lệnh của quản trị viên, thay vì để lỗi xuất hiện trên máy người dùng.

Vì `checked` lấy từ đối tượng `DatabaseSettings` đã tạo xong, tệp chung luôn chứa đủ mọi thông số (trừ các trường `None`), kể cả những thông số tệp nguồn không nhắc tới. Ví dụ tệp nguồn chỉ có năm trường `server`, `database`, `auth_mode`, `username`, `password` và lệnh có `--lock` thì tệp chung ghi ra là:

```json
{
  "server": "MAYCHU\\SQL2022",
  "database": "DucQuanApp",
  "auth_mode": "sql",
  "username": "<tên đăng nhập SQL>",
  "password": "dpapi-machine:<chuỗi base64>",
  "trust_server_certificate": true,
  "connect_timeout": 5,
  "query_timeout": 15,
  "max_concurrent_connections": 4,
  "acquire_timeout": 10,
  "application_name": "DucQuanApp",
  "locked": true
}
```

Hệ quả: các thông số như `connect_timeout` trong tệp chung ghi đè giá trị tương ứng của cấu hình nhúng trong exe, dù quản trị viên không hề viết chúng trong tệp nguồn.

### Dòng 493–511 — `CLI_FLAGS`, `wants_cli()`, `_is_admin()`

```python
# ---------------------------------------------------------------------------
# Dòng lệnh
# ---------------------------------------------------------------------------

CLI_FLAGS = ("--provision-db", "--remove-machine-db", "--show-machine-db")   # ◄ ba cờ đưa phần mềm sang chế độ dòng lệnh


def wants_cli(argv: Sequence[str]) -> bool:
    """main.py gọi hàm này để biết có phải đang chạy lệnh quản trị cấu hình (không mở giao diện)."""
    # ◄ split("=", 1)[0] lấy phần trước dấu = để nhận cả cách viết --provision-db=D:\tep.json
    # ◄ any(...) trả True khi có ít nhất một tham số khớp
    return any(argument.split("=", 1)[0] in CLI_FLAGS for argument in argv)


def _is_admin() -> bool:
    if os.name != "nt":
        return os.geteuid() == 0 if hasattr(os, "geteuid") else False   # ◄ hệ điều hành khác: tài khoản root có euid bằng 0
    try:
        # ◄ ctypes.windll.shell32 nạp shell32.dll; IsUserAnAdmin() trả khác 0 khi tiến trình đang chạy với quyền Administrator
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False                                            # ◄ không gọi được thì coi như không phải quản trị viên
```

Trong `src/main.py`, câu `if db_machine_config.wants_cli(sys.argv[1:])` đứng trước `run_app()`. Khi có một trong ba cờ, phần mềm không tạo cửa sổ, không kiểm tra "đã có phiên đang chạy" và không chạm tới CSDL; nó chỉ chạy `run_cli()` rồi thoát bằng `sys.exit()` với mã mà `run_cli()` trả về.

`IsUserAnAdmin()` xét tiến trình hiện tại chứ không xét tài khoản. Một tài khoản thuộc nhóm Administrators nhưng mở cmd theo cách thường (không chọn "Run as administrator") vẫn nhận kết quả `False`.

### Dòng 514–539 — `_attach_console()` và `_print()`: in kết quả ra dòng lệnh

```python
def _attach_console() -> None:
    """
    Bản exe đóng gói dạng "windowed" không có cửa sổ dòng lệnh -> print() không hiện gì.
    Gắn vào cửa sổ cmd/PowerShell đã chạy lệnh để quản trị viên đọc được kết quả.
    """
    if sys.stdout is not None:                                  # ◄ đã có stdout: đang chạy bằng python.exe hoặc exe dạng console
        # Cửa sổ dòng lệnh dùng bảng mã cũ thì thay ký tự không in được thay vì báo lỗi
        try:
            sys.stdout.reconfigure(errors="replace")            # ◄ chữ không có trong bảng mã của console thành dấu ? thay vì ném UnicodeEncodeError
        except (AttributeError, ValueError):                    # ◄ stdout đã bị thay bằng đối tượng không có reconfigure
            pass
        return
    if os.name != "nt":
        return
    try:
        # ◄ AttachConsole(-1) gắn tiến trình này vào console của tiến trình cha (cmd/PowerShell đã gõ lệnh); trả 0 nếu không có
        if ctypes.windll.kernel32.AttachConsole(-1):        # -1 = ATTACH_PARENT_PROCESS
            # ◄ CONOUT$ là tên đặc biệt của Windows chỉ màn hình của console vừa gắn; mở nó làm stdout mới
            sys.stdout = open("CONOUT$", "w", encoding="utf-8", errors="replace")  # pylint: disable=consider-using-with
            sys.stderr = sys.stdout                             # ◄ lỗi cũng in ra cùng cửa sổ đó
    except (AttributeError, OSError):
        pass                                                    # ◄ không gắn được (ví dụ chạy từ Explorer): kết quả vẫn nằm trong tệp log


def _print(text: str = "") -> None:
    logger.info("%s", text)                                     # ◄ luôn ghi vào tệp log, kể cả khi không có console
    if sys.stdout is not None:
        print(text, flush=True)                                 # ◄ flush=True: đẩy ra màn hình ngay, không chờ bộ đệm
```

Bản exe đóng gói bằng PyInstaller ở chế độ không có console (windowed) khởi động với `sys.stdout` là `None`, nên `print()` không in được gì. `_attach_console()` xử lý hai trường hợp:

- Đã có `stdout` (chạy `python src\main.py ...`): chỉ đổi cách xử lý lỗi mã hóa để chữ tiếng Việt không làm sập lệnh trên console dùng bảng mã cũ.
- Chưa có `stdout` (exe windowed): gắn vào console của cmd/PowerShell đã gõ lệnh và mở `CONOUT$` làm `stdout`.

`src/main.py` gọi `setup_logging(logging.INFO, redirect_std=False)` trước `run_cli()`. `redirect_std=False` giữ nguyên `stdout` để kết quả hiện trên cửa sổ dòng lệnh; đồng thời `_print()` vẫn ghi mọi dòng vào tệp log, nên chạy từ script triển khai không có console vẫn tra lại được kết quả.

### Dòng 542–559 — `run_cli()`: khai báo và phân tích tham số

```python
def run_cli(argv: Sequence[str]) -> int:
    """Xử lý các lệnh --provision-db / --show-machine-db / --remove-machine-db. Trả về mã thoát."""
    _attach_console()                                           # ◄ lo chỗ in kết quả trước tiên
    parser = argparse.ArgumentParser(
        prog="DucQuan", description="Cấu hình kết nối CSDL dùng chung cho mọi người dùng trên máy")
    group = parser.add_mutually_exclusive_group(required=True)  # ◄ nhóm loại trừ: phải có ĐÚNG MỘT trong ba lệnh bên dưới
    # ◄ --provision-db nhận một giá trị (đường dẫn tệp nguồn); metavar là tên hiện trong phần trợ giúp
    group.add_argument("--provision-db", metavar="TEP_NGUON",
                       help="tệp JSON chứa thông số kết nối (server, database, auth_mode, username, password)")
    # ◄ action="store_true": cờ không kèm giá trị, có mặt trên dòng lệnh thì thành True
    group.add_argument("--show-machine-db", action="store_true", help="xem cấu hình chung (che mật khẩu)")
    group.add_argument("--remove-machine-db", action="store_true", help="xóa cấu hình chung của máy")
    parser.add_argument("--lock", action="store_true",
                        help="bỏ qua cấu hình riêng của từng người dùng, ẩn liên kết cấu hình ở màn hình đăng nhập")
    parser.add_argument("--delete-source", action="store_true",
                        help="xóa tệp nguồn sau khi cấp cấu hình thành công")
    try:
        args = parser.parse_args(list(argv))                    # ◄ argparse đổi --provision-db thành args.provision_db, --lock thành args.lock
    # ◄ tham số sai hoặc --help: argparse in thông báo rồi gọi sys.exit(); bắt SystemExit để trả mã cho nơi gọi (2 = sai tham số, 0 = --help)
    except SystemExit as exc:
        return int(exc.code or 0)
```

`--lock` và `--delete-source` chỉ có tác dụng cùng `--provision-db`. Đi kèm `--show-machine-db` hay `--remove-machine-db` thì chúng được chấp nhận nhưng không làm gì.

### Dòng 561–590 — `run_cli()`: lệnh xem, kiểm tra quyền, lệnh xóa

```python
    target = machine_config_path()
    if args.show_machine_db:                                # ◄ lệnh xem không cần quyền Administrator vì nhóm Users có quyền đọc
        # Cảnh báo in TRƯỚC khi đọc: tệp hỏng hoặc không giải mã được vẫn phải cho biết nó do ai tạo ra
        if os.path.lexists(target) and not is_trusted_file(target):  # ◄ có tệp nhưng không do quản trị viên tạo ra
            # ◄ chỉ cảnh báo rồi chạy tiếp; mã thoát không đổi vì cảnh báo này
            _print(f"CẢNH BÁO: {target} không do quản trị viên tạo ra (chủ sở hữu của tệp hoặc của thư mục "
                   "chứa nó không phải Administrators/SYSTEM). Hãy chạy lại --provision-db bằng quyền Administrator.")
        try:
            values = read_machine_config(target)            # ◄ mật khẩu được giải mã trong bộ nhớ nhưng sẽ bị che trước khi in
        except MachineConfigError as exc:                   # ◄ bắt được cả MachineSecretError vì nó là lớp con
            _print(f"LỖI: {exc}")
            return 1
        if not values:
            _print(f"Máy này chưa có cấu hình chung ({target}).")
            return 0
        _print(f"Cấu hình chung: {target}")
        _print(json.dumps(masked(values), ensure_ascii=False, indent=2))  # ◄ in JSON với mật khẩu đã thay bằng ********
        return 0

    if not _is_admin():                                     # ◄ hai lệnh còn lại ghi vào %PROGRAMDATA% nên bắt buộc quyền Administrator
        _print("LỖI: lệnh này cần quyền Administrator. Hãy mở cmd/PowerShell bằng 'Run as administrator'.")
        return 5                                            # ◄ mã thoát 5 (trùng mã lỗi ERROR_ACCESS_DENIED của Windows)

    if args.remove_machine_db:
        try:                                                # ◄ xóa tệp có thể thất bại dù đã có quyền Administrator
            removed = remove_machine_config(target)         # ◄ True = vừa xóa, False = vốn không có tệp
        # ◄ `remove_machine_config()` chỉ tự xử lý trường hợp không có tệp
        except OSError as exc:      # tệp đang bị chương trình khác giữ, ổ đĩa lỗi...
            _print(f"LỖI: không xóa được {target}: {exc}")  # ◄ một dòng dễ hiểu, kèm lý do của Windows
            return 1                                        # ◄ mã 1: script triển khai biết là chưa xóa được
        # ◄ biểu thức điều kiện chọn một trong hai câu thông báo
        _print(f"Đã xóa {target}." if removed else f"Không có cấu hình chung để xóa ({target}).")
        return 0
```

Lệnh `--show-machine-db` cũng là cách kiểm tra nhanh một máy:

- In "LỖI: Không giải mã được mật khẩu trong cấu hình chung của máy...": tệp đã bị chép từ máy khác sang, cần chạy lại `--provision-db` trên máy này.
- In "CẢNH BÁO: ... không do quản trị viên tạo ra": tệp hoặc thư mục do một tài khoản thường tạo, hoặc tệp do bản cũ ghi mà chủ sở hữu không phải Administrators/SYSTEM. Hãy xem địa chỉ máy chủ được in ra có đúng không, rồi chạy lại `--provision-db`.

Cảnh báo được in **trước** khi đọc tệp. Nhờ vậy một tệp hỏng hoặc không giải mã được vẫn có đủ hai dòng: CẢNH BÁO về nguồn gốc rồi tới LỖI, và quản trị viên biết tệp hỏng đó do ai đặt vào.

Nếu `IGNORE_UNTRUSTED_MACHINE_CONFIG` là `True`, `values` rỗng nên lệnh in cảnh báo rồi in tiếp "Máy này chưa có cấu hình chung": với phần mềm thì tệp đó coi như không có.

### Dòng 592–610 — `run_cli()`: lệnh cấp cấu hình

```python
    try:
        path = provision_from_file(args.provision_db, locked=args.lock)   # ◄ đọc tệp nguồn, kiểm tra, mã hóa, đặt quyền, ghi tệp chung
    # ◄ tệp nguồn sai, icacls thất bại, DPAPI không mã hóa được, hoặc không ghi được tệp
    except (MachineConfigError, StoreError, OSError) as exc:
        # OSError: không tạo/ghi được tệp (ổ đĩa đầy, tệp bị khóa...) - báo gọn thay vì in cả traceback
        _print(f"LỖI: {exc}")
        return 1
    _print(f"Đã ghi cấu hình chung cho mọi người dùng trên máy: {path}")
    _print("Mật khẩu đã được mã hóa (DPAPI phạm vi máy); người dùng thường chỉ có quyền đọc tệp.")
    if args.lock:
        _print("Đã KHÓA: phần mềm bỏ qua cấu hình riêng của từng người dùng.")
    if args.delete_source:
        try:
            Path(args.provision_db).unlink()                    # ◄ xóa tệp nguồn chứa mật khẩu dạng thường
            _print(f"Đã xóa tệp nguồn {args.provision_db}.")
        except OSError as exc:
            _print(f"CẢNH BÁO: không xóa được tệp nguồn ({exc}). Hãy tự xóa vì nó chứa mật khẩu dạng thường.")
    else:
        _print("Nhớ xóa hoặc cất kỹ tệp nguồn: nó chứa mật khẩu dạng thường.")
    return 0
```

Mã thoát của `run_cli()` (script triển khai dựa vào các mã này):

| Mã | Ý nghĩa |
|---|---|
| 0 | Thành công; cũng là kết quả khi không có cấu hình để xem/xóa và khi gọi `--help` |
| 1 | Lỗi: tệp nguồn sai, tệp chung hỏng, không đặt được quyền, không mã hóa được, không ghi hoặc không xóa được tệp (ổ đĩa đầy, tệp bị khóa) |
| 2 | Sai tham số dòng lệnh (do `argparse` trả về) |
| 5 | Thiếu quyền Administrator |

**Vì sao bắt cả `OSError`.** Khi đang chạy lệnh, tệp `database.json` có thể bị chương trình khác giữ hoặc ổ đĩa đầy. Quản trị viên cần một câu báo và mã thoát 1 để script triển khai dừng lại, không phải một trang traceback.

Không xóa được tệp nguồn chỉ là cảnh báo, mã thoát vẫn là 0: cấu hình đã được ghi xong.

**Tóm tắt luồng chạy**

- Quản trị viên mở cmd bằng "Run as administrator" và chạy `DucQuan.exe --provision-db <tệp nguồn> --lock`.
- Khối `if __name__ == "__main__"` của `src/main.py` thấy `wants_cli(sys.argv[1:])` trả True, gọi `setup_logging(..., redirect_std=False)` rồi `sys.exit(run_cli(sys.argv[1:]))`. Giao diện không được mở.
- `run_cli()` gắn console, phân tích tham số và kiểm tra quyền Administrator.
- `provision_from_file()` đọc tệp nguồn, lọc theo `ALLOWED_FIELDS`, lấy mật khẩu từ `DB_PROVISION_PASSWORD` nếu tệp nguồn không có, rồi kiểm tra bằng `settings_from_mapping()`.
- `write_machine_config()` mã hóa mật khẩu thành `dpapi-machine:...`, gọi `prepare_machine_folder()` để có một thư mục đáng tin đã khóa quyền và đã được kiểm tra lại (thư mục do người dùng thường tạo sẵn bị đổi tên sang một bên), ghi tệp bằng `atomic_write()`, cuối cùng gọi `set_admin_owner()` để đánh dấu tệp là của Administrators.
- Từ đó, mỗi lần phần mềm khởi động dưới bất kỳ tài khoản Windows nào, `load_draft()` của `db_config.py` gọi `read_machine_config()` để đọc tệp, kiểm tra chủ sở hữu (mặc định chỉ cảnh báo) và giải mã. Nếu tệp có `"locked": true`, tệp của người dùng và biến môi trường bị bỏ qua.

**Lưu ý khi sửa tệp này**

- `ALLOWED_FIELDS` phải khớp tên trường của `DatabaseSettings`. Dòng 475 dùng `getattr(settings, name)`, nên một tên không có trong `DatabaseSettings` làm `--provision-db` dừng với `AttributeError`.
- Không đổi `MACHINE_PREFIX`, `FLAGS`, `ENTROPY` sau khi đã triển khai. Mọi tệp chung đã cấp trên các máy sẽ không giải mã được nữa và phải chạy lại `--provision-db` trên từng máy.
- Không thêm lại `/T` hay `/C` vào lệnh `icacls`: `/T` đi xuyên qua junction, `/C` làm mã thoát là 0 cả khi thất bại. Cũng không bỏ bước `/reset`: thiếu nó, quyền từng cấp riêng cho một tài khoản khác vẫn còn (xem phần giải thích dòng 317–365).
- Giữ bước kiểm tra lại `is_trusted(folder)` ngay sau `_restrict_access(folder)`: đó là chốt cuối trước khi ghi mật khẩu vào thư mục.
- Hàm mới có ghi tệp vào thư mục chung phải theo đúng thứ tự `prepare_machine_folder()` → ghi → `set_admin_owner()`. Thiếu bước cuối thì phần mềm có thể coi chính tệp vừa cấp là không đáng tin.
- Chỉ đổi `IGNORE_UNTRUSTED_MACHINE_CONFIG` thành `True` sau khi đã chạy lại `--provision-db` bằng bản này trên mọi máy; bật sớm có thể làm máy cấp bằng bản cũ mất cấu hình.
- Các mã thoát 0/1/2/5 là giao kèo với script triển khai. Thêm lệnh mới thì thêm cờ vào cả `CLI_FLAGS` (để `src/main.py` nhận ra) lẫn `run_cli()`.
