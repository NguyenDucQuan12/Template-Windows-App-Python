# Hạ tầng lõi (src/core) và ghi nhật ký

Nhóm tệp này là phần móng của phần mềm, không chứa nghiệp vụ và không chứa màn hình cụ thể nào. Nó trả lời bốn câu hỏi mà mọi trang đều cần: tệp nằm ở đâu (`paths`), cấu hình theo máy đọc từ đâu (`env`), làm sao để luồng nền và giao diện Tk nói chuyện an toàn (`ui_dispatcher`, `background`, `tk_finalizers`), và các trang lấy dịch vụ dùng chung bằng cách nào (`context`). Tệp `logger.py` nằm ở `src/logger` nhưng được xếp chung vì nó cũng là hạ tầng: mọi tệp khác chỉ cần `logging.getLogger(__name__)` là nhật ký tự vào đúng thư mục theo ngày.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/core/__init__.py`](../../src/core/__init__.py) | 8 | Docstring giới thiệu gói `core` |
| [`src/core/paths.py`](../../src/core/paths.py) | 173 | Xác định thư mục tài nguyên, thư mục cài đặt, thư mục dữ liệu ghi được |
| [`src/core/env.py`](../../src/core/env.py) | 127 | Nạp tệp `.env`, đọc biến môi trường và giá trị bí mật dạng `dpapi:` |
| [`src/core/context.py`](../../src/core/context.py) | 55 | `AppContext`: gói dịch vụ dùng chung truyền cho các trang |
| [`src/core/ui_dispatcher.py`](../../src/core/ui_dispatcher.py) | 165 | Hàng đợi đưa lời gọi từ luồng nền về luồng giao diện Tk |
| [`src/core/background.py`](../../src/core/background.py) | 134 | Chạy tác vụ trong luồng nền rồi trả kết quả về luồng giao diện |
| [`src/core/tk_finalizers.py`](../../src/core/tk_finalizers.py) | 114 | Dọn đối tượng Tk đúng luồng khi bộ thu gom rác chạy ở luồng nền |
| [`src/logger/logger.py`](../../src/logger/logger.py) | 227 | Ghi nhật ký theo thư mục ngày, chuyển `print` và lỗi chưa bắt vào tệp |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

Quy ước đọc: trong các khối mã, phần sau dấu `# ◄` là lời giải thích của tài liệu, không có trong tệp nguồn. Chú thích bắt đầu bằng `#` thường (không có `◄`) là chú thích gốc của tác giả. Số dòng của các tệp khác được nhắc tới (ví dụ `src/services/db_config.py` dòng 207) cũng tính theo mã nguồn ngày 2026-12-25. Riêng `src/main.py` được nhắc bằng tên hàm chứ không kèm số dòng, vì tệp đó đang được sửa trong lúc viết tài liệu.

---

## `src/core/__init__.py`

**Vai trò.** Tệp đánh dấu thư mục `src/core` là một gói (package) Python và chỉ chứa một chuỗi tài liệu. Python chạy tệp này đúng một lần, khi gặp lệnh nhập đầu tiên có chữ `core.` (trong chương trình thật là `from core.context import AppContext` ở phần import đầu `src/main.py`). Tệp không định nghĩa hàm hay biến nào.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring của gói | 1–8 | Liệt kê các mô-đun chính của `core` |

### Dòng 1–8 — Docstring giới thiệu gói

```python
# ◄ Chuỗi tài liệu của gói: Python gán nó vào core.__doc__. Tệp không còn lệnh nào khác.
"""
Hạ tầng dùng chung của ứng dụng (không chứa nghiệp vụ, không chứa giao diện cụ thể).

- core.paths         : xác định thư mục tài nguyên / cài đặt / dữ liệu, không phụ thuộc CWD.
- core.ui_dispatcher : đưa lời gọi từ luồng nền về luồng giao diện một cách an toàn.
- core.background    : chạy tác vụ nền và trả kết quả về luồng giao diện.
- core.context       : gói các dịch vụ dùng chung để truyền cho các trang giao diện.
"""
```

Danh sách này chưa nhắc ba tệp khác cùng thư mục: `core/env.py` và `core/tk_finalizers.py` (đều được giải thích bên dưới), và `core/_embedded_db.py`. Tệp cuối do `services/db_embedded_config.py` sinh ra lúc đóng gói, nằm trong `.gitignore` và không thuộc tài liệu này.

**Tóm tắt luồng chạy**
- Lệnh `from core.xxx import ...` đầu tiên làm Python chạy tệp này một lần, rồi mới nạp mô-đun con được yêu cầu.
- Vì tệp không nhập mô-đun con nào, việc nạp `core.paths` không kéo theo `core.ui_dispatcher` hay Tk; mỗi mô-đun chỉ được nạp khi có nơi cần.

---

## `src/core/paths.py`

**Vai trò.** Tệp gom mọi câu hỏi "thư mục nào?" về một chỗ, để chương trình chạy đúng dù được mở từ thư mục nào và dù đang chạy mã nguồn hay bản `.exe` do PyInstaller đóng gói. Nó phân biệt ba nơi: gói tài nguyên chỉ đọc đi kèm (`bundle_dir`), thư mục cài đặt cạnh tệp exe (`app_dir`) và thư mục dữ liệu ghi được trong `%APPDATA%` (`user_data_dir`). Tệp chỉ dựa vào thư viện chuẩn và hằng `APP_FOLDER_DATA` trong `src/utils/constants.py`.

Nơi gọi (tìm bằng Grep; không tính `src/services/email_service.py` vì tệp đó không được mở trong đợt viết tài liệu này):

| Hàm | Nơi gọi |
|---|---|
| `find_resource()` | `src/utils/resource.py` (dòng 27, 37), `src/services/update_service.py` (dòng 86, 267), `src/gui/backup_page/dashboard_frame.py` (dòng 610) |
| `bundle_dir()` | `src/utils/resource.py` (dòng 40) |
| `app_dir()` | `src/core/env.py` (dòng 48), `src/services/update_service.py` (dòng 127, 149, 173, 198) |
| `app_file()` | `src/gui/login_gui.py` (dòng 85), `src/services/update_service.py` (dòng 84) |
| `is_frozen()` | `src/services/update_service.py` (dòng 135, 212) |
| `user_data_dir()` | `src/core/env.py` (dòng 48), `App.__init__` trong `src/main.py` (đường dẫn tệp trạng thái của bộ lập lịch) |
| `data_path()` | `App.__init__` trong `src/main.py` (tệp lịch tác vụ), `src/gui/database_window.py` (dòng 80, 274), `src/services/db_config.py` (dòng 135) |
| `shipped_data_path()` | `src/services/db_config.py` (dòng 172) |
| `source_root()`, `writable_data_dir()` | chỉ dùng bên trong tệp này |

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–26 | Ba loại thư mục, quy ước đọc/ghi, nguyên tắc bảo mật |
| Import, `PathLike` | 27–37 | Thư viện cần dùng và bí danh kiểu |
| `is_frozen()` | 40–42 | Có đang chạy bản đóng gói không |
| `source_root()` | 45–48 | Thư mục `src` |
| `bundle_dir()` | 51–57 | Gói tài nguyên chỉ đọc |
| `app_dir()` | 60–65 | Thư mục cài đặt |
| `user_data_dir()` | 68–81 | `%APPDATA%/<APP_FOLDER_DATA>` |
| `_normalize()`, `_search_bases()` | 84–96 | Chuẩn hóa đường dẫn, thứ tự nơi tìm tài nguyên |
| `find_resource()`, `app_file()` | 99–118 | Tìm tệp tài nguyên, ghép đường dẫn trong thư mục cài đặt |
| `writable_data_dir()` | 121–134 | Thư mục `data` ghi được |
| `shipped_data_path()` | 137–155 | Bản mặc định đi kèm của một tệp `data` |
| `data_path()` | 158–173 | Đường dẫn tệp `data` để đọc hoặc để ghi |

### Dòng 1–26 — Docstring: ba loại thư mục và nguyên tắc bảo mật

```python
# ◄ Docstring đầu tệp: nêu ba thư mục gốc, quy ước "đọc ở đâu, ghi ở đâu" và lý do bảo mật.
"""
Quản lý đường dẫn của ứng dụng — KHÔNG phụ thuộc thư mục làm việc hiện tại (CWD).

Trước đây mọi đường dẫn đều tính từ CWD nên chương trình chỉ chạy đúng khi được mở từ
thư mục gốc dự án. Tệp này gom việc xác định thư mục về một chỗ:

- bundle_dir()   : tài nguyên CHỈ ĐỌC đi kèm chương trình (assets, data mặc định).
                     + chạy mã nguồn : thư mục gốc dự án
                     + PyInstaller   : sys._MEIPASS (thư mục giải nén tạm / _internal)
- app_dir()      : thư mục cài đặt (cạnh tệp .exe khi đóng gói, thư mục gốc dự án khi chạy mã nguồn).
- user_data_dir(): %APPDATA%/<APP_FOLDER_DATA> — nơi luôn ghi được, dùng cho trạng thái theo máy.

Quy ước dùng:
- Đọc tài nguyên (ảnh, gif...)        -> find_resource() / utils.resource.resource_path()
- Đọc tệp dữ liệu/cấu hình trong data -> data_path("backup/scheduler.json")
- Ghi tệp dữ liệu/cấu hình            -> data_path("backup/scheduler.json", for_write=True)

NGUYÊN TẮC BẢO MẬT: mọi thứ chương trình GHI ra (thông số kết nối CSDL, cấu hình email, lịch tác vụ,
cấu hình backup...) là dữ liệu riêng của từng máy và có thể chứa thông tin nhạy cảm, nên luôn nằm ở
%APPDATA%/<APP_FOLDER_DATA>/data — KHÔNG nằm trong thư mục dự án hay thư mục cài đặt. Nhờ vậy:
- `git add .` không thể vô tình đưa chúng lên kho mã;
- đóng gói exe (kể cả khi đưa cả thư mục `data` của dự án vào bản đóng gói) không mang cấu hình của máy lập trình
  sang máy người dùng;
- cập nhật/cài lại phần mềm không làm mất cấu hình.
Thư mục `data` của dự án chỉ còn chứa các giá trị MẶC ĐỊNH đi kèm chương trình (chỉ đọc).
"""
```

CWD (current working directory) là thư mục mà cửa sổ lệnh hoặc lối tắt đang đứng lúc mở chương trình. Đường dẫn tương đối như `assets\images\ico\ico.ico` được Windows hiểu là tính từ CWD, nên nếu mở chương trình bằng lối tắt có ô "Start in" khác, mọi ảnh sẽ không tìm thấy. Tệp này bỏ sự phụ thuộc đó bằng cách tính mọi thứ từ vị trí của chính tệp mã (`__file__`) hoặc của tệp exe.

Bảng dưới cho thấy mỗi hàm trả về đâu trong hai cách chạy. Dự án đóng gói kiểu một tệp (`onefile = True` trong `assets/pyinstaller/exe_config.json`), nên `sys._MEIPASS` là một thư mục tạm tên `_MEIxxxxxx` trong `%TEMP%`, được giải nén mỗi lần mở và bị xóa khi thoát.

| Hàm | Chạy mã nguồn (`python src/main.py`) | Bản đóng gói `.exe` |
|---|---|---|
| `source_root()` | `<gốc dự án>\src` | thư mục giải nén (`sys._MEIPASS`) |
| `bundle_dir()` | `<gốc dự án>` | `sys._MEIPASS` |
| `app_dir()` | `<gốc dự án>` | thư mục chứa tệp `.exe` |
| `user_data_dir()` | `%APPDATA%\<APP_FOLDER_DATA>` | như bên trái |
| `writable_data_dir()` | `%APPDATA%\<APP_FOLDER_DATA>\data` | như bên trái |

### Dòng 27–37 — Import và bí danh kiểu

```python
from __future__ import annotations    # ◄ chú thích kiểu chỉ được lưu dạng chuỗi, không bị tính lúc nạp tệp

import os    # ◄ đọc biến môi trường APPDATA, so đường dẫn không phân biệt hoa/thường
import sys    # ◄ hỏi trạng thái đóng gói: sys.frozen, sys._MEIPASS, sys.executable
from functools import lru_cache    # ◄ decorator ghi nhớ kết quả của hàm
from pathlib import Path    # ◄ kiểu đường dẫn hướng đối tượng, nối bằng toán tử `/`
from typing import Iterator, Optional, Union    # ◄ chỉ phục vụ chú thích kiểu

from utils.constants import APP_FOLDER_DATA    # ◄ tên thư mục dữ liệu của app trong %APPDATA% (src/utils/constants.py dòng 10)

PathLike = Union[str, os.PathLike]    # ◄ bí danh kiểu: các hàm bên dưới nhận cả chuỗi lẫn đối tượng Path
```

Lệnh `from utils.constants import ...` chạy được vì thư mục `src` nằm trong `sys.path`: khi chạy `python src/main.py`, Python tự thêm thư mục chứa tệp được chạy vào đầu `sys.path`.

### Dòng 40–48 — `is_frozen()` và `source_root()`

```python
def is_frozen() -> bool:    # ◄ đang chạy tệp .exe đã đóng gói hay đang chạy mã nguồn?
    """True khi đang chạy từ bản đóng gói (PyInstaller)."""
    return bool(getattr(sys, "frozen", False))    # ◄ PyInstaller gắn sys.frozen = True; Python thường không có thuộc tính này


@lru_cache(maxsize=1)    # ◄ decorator: tính một lần, các lần gọi sau trả lại kết quả đã nhớ
def source_root() -> Path:
    """Thư mục `src` chứa mã nguồn (khi đóng gói: thư mục chứa các module đã giải nén)."""
    return Path(__file__).resolve().parent.parent    # ◄ tệp này là src/core/paths.py: lùi hai cấp là ra thư mục src
```

Decorator là một hàm bọc lấy hàm khác, viết bằng dấu `@` ngay trên dòng `def`. `lru_cache(maxsize=1)` nhớ kết quả của lần gọi gần nhất; vì các hàm ở đây không có tham số nên thực chất là "tính một lần cho cả đời tiến trình". Điều này hợp lý vì vị trí của chương trình không đổi trong lúc chạy.

### Dòng 51–65 — `bundle_dir()` và `app_dir()`

```python
@lru_cache(maxsize=1)
def bundle_dir() -> Path:    # ◄ nơi chứa tài nguyên CHỈ ĐỌC đi kèm chương trình (assets, data mặc định)
    """Thư mục chứa tài nguyên chỉ đọc đi kèm chương trình."""
    meipass = getattr(sys, "_MEIPASS", None)    # ◄ PyInstaller đặt sys._MEIPASS = thư mục nó giải nén tài nguyên lúc exe khởi động
    if meipass:
        return Path(meipass)    # ◄ bản đóng gói: tài nguyên nằm trong thư mục giải nén
    return source_root().parent    # ◄ chạy mã nguồn: cha của src là thư mục gốc dự án, nơi có assets/ và data/


@lru_cache(maxsize=1)
def app_dir() -> Path:    # ◄ thư mục cài đặt: nơi đặt tệp .exe
    """Thư mục cài đặt: cạnh tệp exe khi đóng gói, thư mục gốc dự án khi chạy mã nguồn."""
    if is_frozen():
        return Path(sys.executable).resolve().parent    # ◄ khi đóng gói, sys.executable là đường dẫn của chính tệp .exe
    return source_root().parent    # ◄ chạy mã nguồn: coi thư mục gốc dự án là thư mục cài đặt
```

**Vì sao phải tách hai hàm.** Khi chạy mã nguồn, cả hai trả về cùng thư mục gốc dự án. Khi đóng gói một tệp thì khác hẳn: `bundle_dir()` là thư mục tạm sẽ biến mất khi thoát, chỉ chứa những gì được khai báo trong danh sách `datas` lúc đóng gói (thư mục `assets/images` và tệp `data/update_information.json`). Còn `app_dir()` là thư mục bền vững cạnh tệp exe, nơi có `.env`, `Updater.exe` và những tệp người cài đặt đặt thêm. Ghi dữ liệu vào `bundle_dir()` sẽ mất sau mỗi lần chạy, ghi vào `app_dir()` có thể bị từ chối nếu phần mềm cài trong `Program Files`. Vì thế dữ liệu ghi luôn đi về `%APPDATA%` (xem `user_data_dir()` ngay dưới).

### Dòng 68–81 — `user_data_dir()`: thư mục dữ liệu trong %APPDATA%

```python
@lru_cache(maxsize=1)    # ◄ nhớ kết quả: việc tạo thư mục bên dưới cũng chỉ được thử một lần
def user_data_dir() -> Path:
    """
    Thư mục dữ liệu theo người dùng Windows: %APPDATA%/<APP_FOLDER_DATA>.
    Luôn ghi được, không nằm trong thư mục cài đặt nên không mất khi cập nhật phần mềm.
    """
    base = os.environ.get("APPDATA") or os.path.expanduser("~")    # ◄ %APPDATA% thường là C:\Users\<tên>\AppData\Roaming; thiếu biến thì dùng thư mục nhà
    path = Path(base) / APP_FOLDER_DATA    # ◄ mỗi app một thư mục riêng, theo tên khai báo trong constants
    try:
        path.mkdir(parents=True, exist_ok=True)    # ◄ tạo cả thư mục cha nếu thiếu; có sẵn rồi thì không báo lỗi
    except OSError:
        # Không tạo được ở đây thì nơi ghi tệp sẽ tự báo lỗi và xử lý; không làm sập lúc khởi động.
        pass
    return path
```

`%APPDATA%` là thư mục riêng của từng tài khoản Windows, tài khoản thường luôn có quyền ghi. Hàm cố ý nuốt `OSError` khi không tạo được thư mục: nó được gọi rất sớm lúc khởi động (ngay khi `run_app()` trong `src/main.py` đọc cấu hình kết nối CSDL, trước cả lúc tạo cửa sổ), và một lỗi ở đây sẽ làm phần mềm không mở được. Lỗi thật sẽ lộ ra ở nơi ghi tệp, nơi có ngữ cảnh để báo cho người dùng.

### Dòng 84–96 — `_normalize()` và `_search_bases()`

```python
def _normalize(relative: PathLike) -> Path:    # ◄ đưa mọi kiểu viết đường dẫn về một dạng trước khi ghép với thư mục gốc
    """Chấp nhận cả `assets\\images\\a.png` lẫn `assets/images/a.png`."""
    return Path(str(relative).replace("\\", "/"))    # ◄ đổi dấu \ thành /; Path trên Windows hiểu cả hai nên kết quả như nhau


def _search_bases() -> Iterator[Path]:    # ◄ generator: hàm có `yield`, trả từng thư mục một mỗi khi vòng for hỏi tới
    """Thứ tự tìm tài nguyên: gói đi kèm -> thư mục cài đặt -> CWD (tương thích cách chạy cũ)."""
    seen = set()    # ◄ các thư mục đã trả, để không tìm một nơi hai lần
    for base in (bundle_dir(), app_dir(), Path.cwd()):    # ◄ thứ tự ưu tiên; Path.cwd() là thư mục đang đứng lúc mở chương trình
        key = os.path.normcase(str(base))    # ◄ Windows không phân biệt hoa/thường: đưa về chữ thường để so trùng
        if key not in seen:
            seen.add(key)
            yield base    # ◄ trả thư mục này cho nơi gọi rồi tạm dừng ở đây tới lượt hỏi kế tiếp
```

Các hằng trong `src/utils/constants.py` viết đường dẫn bằng dấu `\` (ví dụ `"assets\\images\\ico\\ico.ico"`), còn mã mới hay viết `/`; `_normalize()` cho phép dùng lẫn cả hai. Khi chạy mã nguồn, `bundle_dir()` và `app_dir()` trùng nhau nên `seen` loại bớt một, còn lại tối đa hai nơi tìm. Thư mục cài đặt nằm trong danh sách để tìm được những tệp không được đóng vào exe mà do người cài đặt đặt cạnh exe, ví dụ `assets\config\google_client_secret.json`.

### Dòng 99–118 — `find_resource()` và `app_file()`

```python
def find_resource(relative: Optional[PathLike]) -> Optional[Path]:
    """
    Tìm tệp tài nguyên theo đường dẫn tương đối. Trả về Path tuyệt đối nếu tồn tại, ngược lại None.
    Đường dẫn tuyệt đối được giữ nguyên (chỉ kiểm tra tồn tại).
    """
    if relative is None or str(relative) == "":    # ◄ không có gì để tìm
        return None
    rel = _normalize(relative)
    if rel.is_absolute():    # ◄ đã là đường dẫn đầy đủ (C:\...): không ghép với thư mục gốc nào
        return rel if rel.exists() else None
    for base in _search_bases():    # ◄ thử lần lượt: gói đi kèm, thư mục cài đặt, CWD
        candidate = base / rel
        if candidate.exists():
            return candidate    # ◄ gặp nơi đầu tiên có tệp thì dừng tìm
    return None    # ◄ không nơi nào có: nơi gọi tự quyết định (xem src/utils/resource.py)


def app_file(relative: PathLike) -> Path:    # ◄ chỉ ghép đường dẫn với thư mục cài đặt, KHÔNG kiểm tra tệp có tồn tại
    """Đường dẫn tới tệp nằm trong thư mục cài đặt (ví dụ Updater.exe, tệp cấu hình cũ)."""
    return app_dir() / _normalize(relative)
```

Ví dụ: `find_resource("assets\\images\\ico\\ico.ico")` khi chạy mã nguồn trả `<gốc dự án>\assets\images\ico\ico.ico`; khi đóng gói trả `<thư mục _MEI…>\assets\images\ico\ico.ico`. Hàm trả `None` chứ không ném lỗi khi thiếu tệp, vì thiếu một ảnh không đáng làm sập phần mềm.

### Dòng 121–134 — `writable_data_dir()`: thư mục `data` ghi được

```python
def writable_data_dir() -> Path:
    """
    Thư mục `data` có thể GHI: %APPDATA%/<APP_FOLDER_DATA>/data (riêng từng tài khoản Windows).

    Luôn nằm NGOÀI thư mục dự án/thư mục cài đặt (xem "NGUYÊN TẮC BẢO MẬT" ở đầu tệp). Vị trí này
    cũng khớp với cách mã hóa mật khẩu bằng Windows DPAPI: chỉ đúng tài khoản Windows đó mới
    giải mã được.
    """
    path = user_data_dir() / "data"    # ◄ %APPDATA%\<APP_FOLDER_DATA>\data
    try:
        path.mkdir(parents=True, exist_ok=True)    # ◄ bảo đảm thư mục có sẵn trước khi nơi gọi ghi tệp
    except OSError:
        pass    # Nơi ghi tệp sẽ tự báo lỗi rõ ràng; không làm sập lúc khởi động
    return path
```

Hàm này không có `lru_cache`, nên mỗi lần gọi đều thử tạo thư mục lại. Nhờ vậy nếu người dùng lỡ xóa thư mục `data` khi phần mềm đang chạy thì lần ghi sau vẫn thành công.

### Dòng 137–155 — `shipped_data_path()`: bản mặc định đi kèm chương trình

```python
def shipped_data_path(relative: PathLike) -> Optional[Path]:
    """
    Bản ĐI KÈM chương trình của một tệp trong thư mục `data` (None nếu không có).

    Tìm ở `<thư mục cài đặt>/data` trước (tệp do người cài đặt đặt cạnh exe, hoặc tệp do bản cũ
    của phần mềm từng ghi ở đó), rồi tới gói tài nguyên chỉ đọc. Đây là các giá trị mặc định dùng
    chung cho mọi máy -> KHÔNG được chứa mật khẩu.
    """
    rel = _normalize(relative)
    seen = set()    # ◄ khi chạy mã nguồn hai thư mục dưới đây là một: chỉ tìm một lần
    for base in (app_dir(), bundle_dir()):    # ◄ cạnh exe trước, gói tài nguyên chỉ đọc sau
        key = os.path.normcase(str(base))
        if key in seen:
            continue
        seen.add(key)
        candidate = base / "data" / rel    # ◄ ví dụ <thư mục cài đặt>\data\update_information.json
        if candidate.exists():
            return candidate
    return None    # ◄ chương trình không kèm bản mặc định của tệp này
```

Thứ tự ở đây ngược với `_search_bases()`: tệp cạnh exe thắng tệp trong gói. Lý do là người cài đặt có thể đặt một tệp `data\...` cạnh exe để thay giá trị mặc định cho cả máy mà không phải đóng gói lại.

### Dòng 158–173 — `data_path()`: đường dẫn để đọc hoặc để ghi

```python
def data_path(relative: PathLike, *, for_write: bool = False) -> Path:    # ◄ dấu * buộc nơi gọi viết rõ tên: for_write=True
    """
    Đường dẫn tới tệp trong thư mục `data`.

    - for_write=True : luôn trả về vị trí ghi được trong %APPDATA% (đã tạo sẵn thư mục cha).
    - for_write=False: trả về bản người dùng đã lưu nếu có; nếu chưa có thì trả bản mặc định
      đi kèm chương trình; nếu cũng không có thì trả vị trí ghi (tệp chưa tồn tại).
    """
    rel = _normalize(relative)
    writable = writable_data_dir() / rel    # ◄ vị trí của bản do người dùng lưu, trong %APPDATA%
    if for_write:
        writable.parent.mkdir(parents=True, exist_ok=True)    # ◄ tạo thư mục con (ví dụ data\backup) để lệnh ghi không lỗi vì thiếu thư mục
        return writable
    if writable.exists():    # ◄ đọc: ưu tiên bản người dùng đã lưu trên máy này
        return writable
    return shipped_data_path(rel) or writable    # ◄ chưa lưu lần nào: dùng bản đi kèm; cũng không có thì trả vị trí ghi
```

Đây là cơ chế "mặc định đi kèm, người dùng ghi đè". Ví dụ lấy từ `tests/test_core.py` (dòng 112–119): lúc đầu `data_path("update_information.json")` trả tệp đi kèm trong thư mục `data` của chương trình; sau khi có tệp cùng tên trong `%APPDATA%\<APP_FOLDER_DATA>\data` thì chính lời gọi đó trả tệp trong `%APPDATA%`. Khi cả hai nơi đều không có, hàm vẫn trả một đường dẫn (tệp chưa tồn tại), nên nơi gọi phải tự xử lý trường hợp mở tệp không thấy.

**Tóm tắt luồng chạy**
- Nhập `core.paths` chỉ định nghĩa các hàm, chưa chạm vào đĩa.
- Lần đầu có nơi cần thư mục dữ liệu (khi `run_app()` trong `src/main.py` đọc cấu hình CSDL qua `DatabaseSettings.load_draft()`), `user_data_dir()` tạo `%APPDATA%\<APP_FOLDER_DATA>` và nhớ lại kết quả.
- Trong `App.__init__` của `src/main.py`, `data_path(FILE_PATH["SCHEDULED_TASKS"], for_write=True)` cho ra nơi lưu lịch tác vụ trong `%APPDATA%\<APP_FOLDER_DATA>\data`, còn `user_data_dir() / FILE_PATH["SCHEDULER_STATE"]` là tệp trạng thái của bộ lập lịch.
- Mỗi lần cần ảnh, `utils.resource.resource_path()` gọi `find_resource()`, hàm này duyệt `_search_bases()` theo thứ tự gói đi kèm, thư mục cài đặt, CWD.
- Khi đọc cấu hình CSDL, `src/services/db_config.py` lấy nơi ghi bằng `data_path(..., for_write=True)` (dòng 135) và bản mặc định bằng `shipped_data_path()` (dòng 172).
- `src/core/env.py` dùng `app_dir()` và `user_data_dir()` để biết hai nơi có thể có tệp `.env`.

**Lưu ý khi sửa tệp này**
- Đọc bằng `data_path(x)` nhưng khi ghi phải gọi lại `data_path(x, for_write=True)`. Đường dẫn dùng để đọc có thể là bản đi kèm, tức nằm trong thư mục tạm của PyInstaller hoặc thư mục cài đặt; ghi vào đó là sai nguyên tắc bảo mật và có thể mất dữ liệu.
- Bốn hàm có `lru_cache` giữ kết quả suốt đời tiến trình. Kiểm thử muốn đổi thư mục phải thay hàm như `tests/test_core.py` làm (`mock.patch.object(paths, "user_data_dir", ...)`, dòng 94), đổi biến môi trường `APPDATA` sau lần gọi đầu sẽ không có tác dụng.
- Thêm thư mục tài nguyên mới (ngoài `assets/images`) thì phải thêm vào danh sách `datas` khi đóng gói, nếu không `find_resource()` chỉ thấy tệp khi chạy mã nguồn.
- Đổi thứ tự trong `_search_bases()` hay `shipped_data_path()` là đổi tệp nào thắng khi trùng tên ở nhiều nơi.

---

## `src/core/env.py`

**Vai trò.** Tệp nạp các tệp `.env` vào bảng biến môi trường của tiến trình và cung cấp bốn hàm đọc: `env_text()` (chuỗi thường), `env_secret()` (chuỗi có thể đã mã hóa `dpapi:`), `env_flag()` (bật/tắt) và `decode_secret()` (giải mã một giá trị đã có sẵn). Nó dựa vào `core/paths.py` để biết hai nơi có thể có tệp `.env`, vào thư viện `python-dotenv` để đọc tệp, và vào `utils/secret_box.py` để giải mã chuỗi `dpapi:` bằng Windows DPAPI.

Nơi gọi (tìm bằng Grep; không tính `src/services/email_service.py`):

| Hàm | Nơi gọi |
|---|---|
| `load_env_files()` | `src/services/db_config.py` (dòng 207, 267); `env_text()` trong chính tệp này |
| `env_text()` | `src/services/chatbot_client.py` (dòng 122, 137), `src/services/database_service.py` (dòng 277) |
| `env_secret()` | `src/services/database_service.py` (dòng 236, 278) |
| `decode_secret()` | `src/services/db_config.py` (dòng 330) |
| `env_flag()` | chưa có nơi nào trong `src` gọi; chỉ `tests/test_core.py` (dòng 162–165) dùng |
| `env_file_candidates()` | chỉ dùng bên trong tệp này |

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–24 | Thứ tự ưu tiên của các nguồn, cách tạo chuỗi `dpapi:` |
| Import, khóa, cờ trạng thái | 25–41 | Thư viện và ba biến trạng thái cấp mô-đun |
| `env_file_candidates()` | 44–54 | Hai vị trí tệp `.env` được hỗ trợ |
| `load_env_files()` | 56–81 | Nạp `.env` vào `os.environ`, chỉ đọc đĩa ở lần đầu |
| `env_text()` | 83–92 | Đọc một biến dạng chuỗi |
| `decode_secret()` | 94–106 | Giải mã giá trị `dpapi:` |
| `env_secret()` | 108–114 | Đọc một biến bí mật |
| `env_flag()` | 116–127 | Đọc một biến bật/tắt |

### Dòng 1–24 — Docstring: nguồn nào thắng, bí mật viết thế nào

```python
# ◄ Docstring đầu tệp: nêu ba nguồn biến theo thứ tự ưu tiên và cách viết giá trị bí mật ở dạng đã mã hóa.
"""
Nạp biến môi trường từ tệp .env và đọc các giá trị bí mật (mật khẩu, khóa).

Vì sao cần mô-đun này
---------------------
Việc nạp biến môi trường từ tệp .env được gom về một hàm gọi được nhiều lần (chỉ nạp thật sự ở lần đầu), và mọi nơi cần đọc biến đều đi qua
`env_text()` / `env_secret()`.

Thứ tự ưu tiên (nguồn trên thắng nguồn dưới):
  1. Biến môi trường thật của Windows / của tiến trình.
  2. Tệp `.env` cạnh chương trình (thư mục gốc dự án khi lập trình, cạnh tệp .exe khi đóng gói).
  3. Tệp `%APPDATA%/<APP_FOLDER_DATA>/.env` (riêng từng tài khoản Windows trên máy người dùng).

Tệp .env KHÔNG được đưa lên git (đã có trong .gitignore) và KHÔNG được đóng gói vào exe.
Xem mẫu các biến ở tệp `.env.example` trong thư mục gốc dự án.

Giá trị bí mật có thể viết ở dạng đã mã hóa bằng Windows DPAPI ("dpapi:....") để không nằm dạng
thường trên đĩa. Tạo chuỗi mã hóa:

    cd src
    python -m utils.secret_box          (nhập mật khẩu, nhận về chuỗi dpapi:... để dán vào .env)

Chuỗi mã hóa chỉ dùng được với đúng tài khoản Windows trên đúng máy đã tạo ra nó.
"""
```

Tệp `.env` là tệp văn bản gồm các dòng `TÊN=giá trị`, dùng để giữ thông số riêng của từng máy (máy chủ CSDL, tài khoản, địa chỉ Chatbot...) bên ngoài mã nguồn. DPAPI (Data Protection API) là dịch vụ mã hóa có sẵn của Windows: khóa mã hóa gắn với tài khoản Windows đang đăng nhập, nên chuỗi `dpapi:...` chép sang máy khác hoặc tài khoản khác sẽ không giải mã được. Phần mã hóa nằm ở `src/utils/secret_box.py` (xem tài liệu `03_utils.md`).

### Dòng 25–41 — Import và trạng thái cấp mô-đun

```python
from __future__ import annotations

import logging    # ◄ ghi cảnh báo khi thiếu thư viện, tệp hỏng, giá trị không giải mã được
import os    # ◄ os.environ: bảng biến môi trường của tiến trình
import threading    # ◄ khóa bảo vệ việc nạp .env khi nhiều luồng cùng gọi
from typing import List, Optional

from core.paths import app_dir, user_data_dir    # ◄ hai thư mục có thể chứa tệp .env
from utils.secret_box import ENV_SECRET_PURPOSE, is_protected, unprotect_text    # ◄ nhận biết và giải mã chuỗi "dpapi:..."

logger = logging.getLogger(__name__)    # ◄ logger tên "core.env"; bản ghi đi về tệp log do logger/logger.py cấu hình

ENV_FILE_NAME = ".env"    # ◄ tên tệp cấu hình theo máy

_lock = threading.Lock()    # ◄ khóa (Lock): mỗi lúc chỉ một luồng được vào đoạn nạp tệp
_loaded = False    # ◄ cờ "đã nạp rồi", để các lần gọi sau không đọc đĩa nữa
_loaded_files: List[str] = []    # ◄ đường dẫn các tệp .env đã nạp thành công
```

`threading.Lock` là ổ khóa giữa các luồng: luồng nào lấy được khóa thì chạy tiếp, luồng khác muốn lấy phải đứng chờ tới khi khóa được nhả. Ba biến `_lock`, `_loaded`, `_loaded_files` nằm ở cấp mô-đun nên cả tiến trình chỉ có một bộ, dùng chung cho mọi luồng.

### Dòng 44–54 — `env_file_candidates()`: hai nơi có thể có tệp .env

```python
def env_file_candidates() -> List[str]:
    """Các vị trí tệp .env được hỗ trợ, theo thứ tự ưu tiên."""
    candidates = []
    seen = set()    # ◄ tránh nạp một tệp hai lần nếu hai thư mục trùng nhau
    for folder in (app_dir(), user_data_dir()):    # ◄ cạnh chương trình trước, %APPDATA%\<APP_FOLDER_DATA> sau
        path = os.path.join(str(folder), ENV_FILE_NAME)
        key = os.path.normcase(path)    # ◄ so trùng không phân biệt hoa/thường, đúng cách Windows hiểu đường dẫn
        if key not in seen:
            seen.add(key)
            candidates.append(path)
    return candidates
```

Thứ tự trong danh sách chính là thứ tự ưu tiên: tệp đứng trước được nạp trước và, như giải thích ở khối sau, biến nào đã có thì tệp sau không ghi đè được.

### Dòng 56–81 — `load_env_files()`: nạp .env một lần, an toàn giữa các luồng

```python
def load_env_files(force: bool = False) -> List[str]:
    """
    Nạp các tệp .env vào os.environ (không ghi đè biến đã có). Gọi được nhiều lần, từ mọi luồng;
    chỉ đọc tệp ở lần đầu (hoặc khi force=True). Trả về danh sách tệp đã nạp.
    """
    global _loaded  # pylint: disable=global-statement    # ◄ cho phép hàm gán lại biến cờ ở cấp mô-đun
    with _lock:    # ◄ `with` lấy khóa khi vào khối và luôn nhả khi ra, kể cả khi có ngoại lệ
        if _loaded and not force:
            return list(_loaded_files)    # ◄ đã nạp: trả BẢN SAO để nơi gọi không sửa nhầm danh sách bên trong
        _loaded = True    # ◄ đánh dấu trước khi đọc: dù lỗi cũng không thử lại ở mọi lần gọi sau
        _loaded_files.clear()
        try:
            from dotenv import load_dotenv  # pylint: disable=import-outside-toplevel    # ◄ nhập trễ: thiếu thư viện thì app vẫn chạy
        except ImportError:
            logger.warning("Chưa cài python-dotenv: bỏ qua tệp .env (chỉ dùng biến môi trường)")
            return []
        for path in env_file_candidates():
            if not os.path.isfile(path):    # ◄ máy không có tệp .env ở vị trí này: chuyện bình thường
                continue
            try:
                # utf-8-sig: Notepad hay lưu tệp kèm BOM, nếu không bỏ BOM thì biến đầu tiên bị sai tên
                load_dotenv(path, override=False, encoding="utf-8-sig")    # ◄ override=False: biến đã có trong os.environ được giữ nguyên
                _loaded_files.append(path)
            except (OSError, UnicodeDecodeError) as exc:
                logger.error("Không đọc được tệp %s: %s", path, exc)    # ◄ tệp bị khóa hoặc sai bảng mã: bỏ qua tệp này, đi tiếp
        return list(_loaded_files)
```

**Thứ tự ưu tiên được tạo ra thế nào.** Không có dòng nào so sánh ưu tiên. Thứ tự đến từ hai điều: `override=False` (không ghi đè biến đã có) và thứ tự nạp tệp. Biến thật của Windows có sẵn trong `os.environ` từ trước nên luôn thắng. Tệp cạnh chương trình được nạp trước tệp trong `%APPDATA%`, nên với cùng một tên biến, giá trị ở tệp cạnh chương trình đã chiếm chỗ. `tests/test_core.py` (dòng 124–153) kiểm đúng các tình huống này.

**BOM là gì.** Đó là ba byte vô hình mà một số trình soạn thảo thêm vào đầu tệp UTF-8. Nếu đọc bằng bảng mã `utf-8` thường, ba byte đó dính vào tên biến đầu tiên của tệp, và chương trình báo thiếu biến dù tệp có ghi. Bảng mã `utf-8-sig` tự bỏ BOM nếu có.

**An toàn luồng.** `env_text()` được gọi từ luồng giao diện lẫn luồng nền (ví dụ khi tạo kết nối CSDL trong một tác vụ nền). `_lock` bảo đảm hai luồng không cùng lúc đọc tệp và sửa `_loaded_files`; luồng đến sau chờ luồng đến trước nạp xong rồi nhận kết quả đã có.

**Giới hạn của `force=True`.** Nạp lại không làm mới được giá trị của một biến đã nạp ở lần trước, vì biến đó nay đã nằm trong `os.environ` và `override=False` không ghi đè. `force=True` chỉ thêm được biến mới. Sửa `.env` xong muốn có hiệu lực thì mở lại phần mềm, đúng như lời nhắc trong `.env.example`.

### Dòng 83–92 — `env_text()`: đọc một biến dạng chuỗi

```python
def env_text(name: str, default: Optional[str] = None) -> Optional[str]:
    """
    Giá trị chuỗi của biến môi trường không được set thì gán default. Trả về None nếu biến không tồn tại và default=None.
    Tự động nạp các tệp .env (nếu chưa nạp).
    """
    load_env_files()    # ◄ bảo đảm .env đã được nạp; từ lần thứ hai chỉ tốn một lần lấy khóa
    value = os.environ.get(name)
    if value is None or value.strip() == "":    # ◄ không khai báo, hoặc khai báo rỗng như dòng `DB_USER=` trong .env
        return default
    return value.strip()    # ◄ bỏ khoảng trắng hai đầu do gõ thừa
```

Hàm coi "biến rỗng" như "không có biến". Nhờ vậy tệp `.env` chép từ `.env.example` (nhiều dòng để trống sau dấu `=`) không vô tình tạo ra các giá trị chuỗi rỗng.

### Dòng 94–114 — `decode_secret()` và `env_secret()`: giá trị bí mật

```python
def decode_secret(value: Optional[str], name: str = "") -> Optional[str]:
    """
    Giải mã một giá trị bí mật nếu nó ở dạng "dpapi:..."; giá trị thường được trả lại nguyên vẹn.
    Không giải mã được (tệp .env chép từ máy/tài khoản Windows khác) -> None và ghi cảnh báo.
    """
    if value is None or not is_protected(value):    # ◄ giá trị thường (không bắt đầu bằng "dpapi:"): dùng luôn
        return value
    plain = unprotect_text(value, ENV_SECRET_PURPOSE)    # ◄ nhờ Windows DPAPI giải mã; thất bại thì hàm đó trả chuỗi rỗng
    if not plain:
        # ◄ chỉ ghi TÊN biến vào log, không bao giờ ghi giá trị
        logger.warning("Không giải mã được giá trị bí mật %s (được mã hóa trên máy hoặc tài khoản "
                       "Windows khác). Hãy tạo lại bằng: python -m utils.secret_box", name)
        return None
    return plain

def env_secret(name: str, default: Optional[str] = None) -> Optional[str]:
    """
    Như env_text() nhưng chấp nhận giá trị đã mã hóa bằng DPAPI ("dpapi:...").
    Không giải mã được (tệp .env chép từ máy/tài khoản Windows khác) -> None và ghi cảnh báo.
    """
    value = decode_secret(env_text(name), name)    # ◄ đọc chuỗi thô rồi giải mã nếu cần
    return default if value is None else value    # ◄ thiếu biến HOẶC giải mã hỏng đều rơi về default
```

`ENV_SECRET_PURPOSE` (giá trị `"Env"`, khai báo ở `src/utils/secret_box.py` dòng 38) là "mục đích" của chuỗi mã hóa: chuỗi tạo cho tệp `.env` không giải mã được bằng mục đích khác và ngược lại.

`env_secret()` không phân biệt "không khai báo biến" với "khai báo nhưng không giải mã được": cả hai đều trả `default`, chỉ khác ở một dòng cảnh báo trong log. Nơi gọi cần biết điều này. Ví dụ `_otp_hmac_key()` trong `src/services/database_service.py` (dòng 236) viết `env_secret('OTP_HMAC_KEY') or '123456'`: nếu chép tệp `.env` có `OTP_HMAC_KEY=dpapi:...` sang máy khác, máy đó lặng lẽ dùng khóa mặc định, khác với khóa của các máy còn lại. Ngược lại `src/services/db_config.py` (dòng 328–335) gọi thẳng `decode_secret()` để khi nhận `None` thì báo lỗi rõ ràng cho người dùng.

### Dòng 116–127 — `env_flag()`: biến bật/tắt

```python
def env_flag(name: str, default: bool = False) -> bool:
    """Biến môi trường dạng bật/tắt: 1/true/yes/on là bật, 0/false/no/off là tắt."""
    value = env_text(name)
    if value is None:    # ◄ không khai báo: dùng mặc định
        return default
    text = value.lower()    # ◄ chấp nhận True / TRUE / true như nhau
    if text in ("1", "true", "yes", "y", "on"):
        return True
    if text in ("0", "false", "no", "n", "off"):
        return False
    logger.warning("Giá trị của %s không hợp lệ (%r); dùng mặc định %s", name, value, default)    # ◄ gõ sai: báo vào log thay vì đoán
    return default
```

Hàm này hiện chưa được mã chạy thật sử dụng (chỉ có kiểm thử gọi). Nó có sẵn để khi cần thêm một công tắc cấu hình trong `.env` thì không phải tự viết lại việc đọc `1/0/true/false`.

**Tóm tắt luồng chạy**
- Lần đầu có nơi gọi `env_text()` hoặc `load_env_files()` (thường là `DatabaseSettings.load_draft()` trong `src/services/db_config.py`, dòng 207, lúc khởi động), tệp `.env` cạnh chương trình rồi tệp `.env` trong `%APPDATA%\<APP_FOLDER_DATA>` được nạp vào `os.environ`.
- Từ đó `_loaded = True`: mọi lời gọi sau chỉ lấy khóa, thấy đã nạp và trả ngay.
- `env_text("TÊN")` đọc `os.environ`, coi chuỗi rỗng là không có, bỏ khoảng trắng hai đầu.
- `env_secret("TÊN")` đi qua `env_text()` rồi `decode_secret()`; chuỗi `dpapi:` được `utils.secret_box.unprotect_text()` giải mã bằng DPAPI.
- Giải mã thất bại: ghi cảnh báo kèm tên biến, trả `None` (hoặc `default`).

**Lưu ý khi sửa tệp này**
- Đừng đổi `override=False` thành `True`: biến môi trường thật của Windows sẽ bị tệp `.env` ghi đè, đảo ngược thứ tự ưu tiên đã ghi trong docstring và trong `tests/test_core.py`.
- Đừng ghi giá trị bí mật vào log. Các lời gọi `logger` trong tệp chỉ in tên biến và đường dẫn tệp.
- Giá trị trong `.env` do `python-dotenv` phân tích: phần sau ` #` (dấu thăng có khoảng trắng đứng trước) bị coi là chú thích, và `${TÊN}` bị thay bằng giá trị biến khác. Mật khẩu có các ký tự đó phải đặt trong nháy đơn, hoặc dùng dạng `dpapi:` (chỉ gồm chữ, số và `+/=`).
- Thêm vị trí `.env` mới thì thêm vào bộ trong `env_file_candidates()`; vị trí đứng trước thắng vị trí đứng sau.

---

## `src/core/context.py`

**Vai trò.** `AppContext` là một "túi đồ nghề" gom các dịch vụ dùng chung (cửa sổ chính, dịch vụ CSDL, bộ lập lịch, bộ điều phối giao diện, phiên đăng nhập, kho thông báo) vào một đối tượng để truyền cho trang nào cần. `App.__init__` trong `src/main.py` tạo đúng một đối tượng rồi gán thêm `task_manager` ngay sau đó. `create_page()` trong `src/gui/navigation.py` (dòng 146–159) chỉ truyền nó cho những lớp trang có khai báo tham số `app_context` trong `__init__`, và `BasePage` cất nó vào `self.context` (`src/gui/base_page.py` dòng 52). `ScheduledTaskManager` cũng nhận nó để hàm của tác vụ lập lịch lấy được CSDL và cửa sổ chính qua `TaskRunContext.database` / `TaskRunContext.app` (`src/schedule_work/tasks.py` dòng 198–206).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–18 | Cách một trang khai báo và dùng `app_context` |
| Import | 19–22 | `dataclass` và các kiểu |
| `AppContext` (các trường) | 25–38 | Bảy dịch vụ dùng chung |
| `session`, `permission`, `user_email` | 40–55 | Ba thuộc tính đọc nhanh thông tin người đang đăng nhập |

### Dòng 1–18 — Docstring: cách một trang nhận AppContext

```python
# ◄ Docstring đầu tệp: mẫu khai báo tham số app_context trong một trang và hai cách đăng ký công việc tự động.
"""
AppContext: gói các dịch vụ dùng chung để truyền cho các trang giao diện.

Trang nào cần thì khai báo thêm tham số `app_context` trong `__init__`:

    class ReportPage(BasePage):
        def __init__(self, parent, database_service, app_context=None):
            super().__init__(parent, database_service, app_context=app_context)
            # Cách 1 - công việc cố định trong mã nguồn: hằng ngày lúc 07:30
            self.context.scheduler.add_daily_job(self.export_report, hour=7, minute=30,
                                                 job_id="report.daily_export")
            # Cách 2 - tác vụ để Admin tự bật/tắt và đổi giờ ở trang "Lập lịch":
            #   self.context.task_manager.register(TaskDefinition(...))
            #   (xem schedule_work/tasks.py)

Trang không khai báo `app_context` vẫn hoạt động bình thường với cấu trúc cũ
`__init__(self, parent, database_service)`.
"""
```

Việc "trang nào khai báo thì mới được truyền" do `_accepts_app_context()` trong `src/gui/navigation.py` quyết định: hàm đó soi chữ ký của `__init__` xem có tham số tên `app_context` hay không. Nhờ vậy các trang viết theo cấu trúc cũ không phải sửa gì.

### Dòng 19–22 — Import

```python
from __future__ import annotations

from dataclasses import dataclass    # ◄ decorator tự sinh __init__, __repr__, __eq__ từ danh sách trường của lớp
from typing import Any, Callable, Optional
```

Mọi trường bên dưới đều có kiểu `Any` chứ không ghi tên lớp thật. Đây là chủ ý: nếu tệp này nhập `main.App`, `MyDatabase`, `JobScheduler`... thì `core` sẽ phụ thuộc ngược vào tầng giao diện và dịch vụ, dễ sinh vòng nhập (circular import). Tên lớp thật được ghi trong chú thích bên cạnh mỗi trường.

### Dòng 25–38 — Lớp `AppContext`: các dịch vụ dùng chung

```python
@dataclass    # ◄ biến lớp thành "lớp dữ liệu": mỗi dòng `tên: kiểu` bên dưới là một tham số của __init__
class AppContext:
    """Các dịch vụ dùng chung của ứng dụng."""

    app: Any                                  # Cửa sổ chính (main.App)
    # ◄ dịch vụ CSDL dùng chung; main.App._apply_database() gán lại trường này khi người dùng đổi cấu hình kết nối
    database: Any                             # services.database_service.MyDatabase (một instance duy nhất)
    scheduler: Any                            # schedule_work.scheduler.JobScheduler
    ui: Any                                   # core.ui_dispatcher.UiDispatcher
    get_session: Callable[[], Optional[Any]]  # Trả về AuthSession hiện tại hoặc None
    # schedule_work.tasks.ScheduledTaskManager: đăng ký tác vụ để Admin lập lịch ở trang "Lập lịch"
    task_manager: Any = None    # ◄ có giá trị mặc định vì được gán SAU khi tạo AppContext (xem giải thích bên dưới)
    # services.notification_service.NotificationCenter: kho thông báo dùng chung (chuông ở thanh trên cùng).
    # Trang nào cũng báo được cho người dùng: self.context.notifications.add("Tiêu đề", "Nội dung")
    notifications: Any = None    # ◄ None khi tạo AppContext mà không truyền (ví dụ trong kiểm thử): kiểm tra trước khi dùng
```

Năm trường đầu không có giá trị mặc định nên bắt buộc phải truyền khi tạo. `get_session` là một hàm chứ không phải giá trị: `App.__init__` truyền `lambda: self.current_auth`, nhờ đó mỗi lần hỏi đều nhận phiên đăng nhập mới nhất, kể cả sau khi đăng xuất rồi đăng nhập bằng tài khoản khác. Nếu lưu thẳng đối tượng phiên thì các trang sẽ giữ mãi phiên cũ.

`task_manager` phải có mặc định `None` vì có sự phụ thuộc vòng lúc khởi tạo: `ScheduledTaskManager` cần `app_context`, còn `AppContext` lại chứa `task_manager`. `App.__init__` giải bằng cách tạo `AppContext` trước, tạo `ScheduledTaskManager(app_context=self.context)`, rồi gán `self.context.task_manager = self.task_manager`. Lớp không dùng `frozen=True` nên gán lại trường sau khi tạo là hợp lệ.

### Dòng 40–55 — Ba thuộc tính đọc nhanh phiên đăng nhập

```python
    @property    # ◄ decorator biến hàm thành thuộc tính chỉ đọc: viết context.session, không có dấu ()
    def session(self) -> Optional[Any]:
        """Phiên đăng nhập hiện tại (services.auth_adapter.AuthSession) hoặc None."""
        return self.get_session()    # ◄ gọi hàm do main.App đưa vào: luôn là phiên của người đang đăng nhập lúc này

    @property
    def permission(self) -> Optional[str]:
        """Quyền của người dùng hiện tại (Admin / User / Guest) hoặc None nếu chưa đăng nhập."""
        session = self.get_session()
        return getattr(session, "permission", None)    # ◄ session là None (chưa đăng nhập) thì getattr trả None thay vì ném lỗi

    @property
    def user_email(self) -> Optional[str]:
        """Email của người dùng hiện tại hoặc None nếu chưa đăng nhập."""
        session = self.get_session()
        return getattr(session, "email", None)
```

Ví dụ dùng trong một trang kế thừa `BasePage` (minh họa, không phải mã của dự án):

```python
if self.context is not None and self.context.permission == "Admin":
    token = self.context.session.token      # token của phiên hiện tại, như trang Trò chuyện dùng
```

**Tóm tắt luồng chạy**
- `App.__init__` (`src/main.py`) tạo `AppContext(app=self, database=..., scheduler=..., ui=self.ui, get_session=lambda: self.current_auth, notifications=...)`.
- Ngay sau đó `App.__init__` tạo `ScheduledTaskManager` với `app_context=self.context` và gán `self.context.task_manager`.
- Khi người dùng mở một mục điều hướng lần đầu, `create_page()` tạo trang và truyền `app_context` nếu lớp trang có khai báo tham số đó; `BasePage.__init__` lưu vào `self.context`.
- Trang đọc `self.context.session` / `permission` / `user_email`: mỗi lần đọc đều gọi lại `get_session()`.
- Khi cấu hình kết nối CSDL đổi, `App._apply_database()` gán `self.context.database` mới; các trang tạo sau đó nhận dịch vụ mới.

**Lưu ý khi sửa tệp này**
- Thêm dịch vụ mới thì thêm trường CÓ giá trị mặc định ở cuối lớp. Trường không có mặc định đặt sau trường có mặc định sẽ làm `@dataclass` báo lỗi ngay lúc nạp tệp, và mọi nơi tạo `AppContext` (kể cả kiểm thử) phải sửa theo.
- Đừng nhập lớp thật của `main`, `services`, `gui` vào tệp này để ghi kiểu; giữ `Any` để tránh vòng nhập.
- `self.context` của trang có thể là `None` khi trang được chạy thử riêng (xem chú thích ở `src/gui/base_page.py` dòng 52), nên mã trang cần kiểm tra trước khi dùng.

---

## `src/core/ui_dispatcher.py`

**Vai trò.** `UiDispatcher` là cầu nối một chiều từ luồng nền về luồng giao diện. Luồng nền chỉ làm một việc: bỏ "lời gọi cần chạy" vào hàng đợi bằng `post()`. Luồng giao diện, theo nhịp do `after()` của Tk hẹn, lấy các lời gọi ra và chạy trong `_pump()`. Mỗi cửa sổ gốc có đúng một dispatcher, lấy bằng `get_dispatcher(widget)`; dispatcher còn mang theo một `TaskRunner` (thuộc tính `tasks`, xem `src/core/background.py`). Đây là nền của `BasePage.ui()` và `BasePage.run_async()` trong `src/gui/base_page.py`.

Nơi gọi (tìm bằng Grep):

| Thành phần | Nơi gọi |
|---|---|
| `get_dispatcher()` | `App.__init__` trong `src/main.py` (`self.ui = get_dispatcher(self)`), `src/gui/base_page.py` (dòng 53), `src/gui/db_setup_dialog.py` (dòng 75), `src/gui/widgets.py` (dòng 24), `src/utils/modal_loading.py` (dòng 76), `src/utils/loading_gif.py` (dòng 192) |
| `post()` | `src/core/background.py` (dòng 118), `src/utils/modal_loading.py` (dòng 164); `src/main.py` đưa `self.ui.post` cho bộ lập lịch (`JobScheduler(ui_post=...)`), biểu tượng khay (`TrayIcon(post=...)`), cửa sổ đăng nhập và `ActivationSignal` |
| `run()` | `BasePage.ui()` ở `src/gui/base_page.py` (dòng 123), `LogBox` ở `src/gui/widgets.py` (dòng 29, 33, 41), `src/utils/loading_gif.py` (dòng 219) |
| `is_ui_thread()` | `src/utils/modal_loading.py` (dòng 158) |
| `tasks.submit()` | `src/gui/base_page.py` (dòng 165), `src/gui/db_setup_dialog.py` (dòng 317), `App.logout()` và `App.get_information_from_server()` trong `src/main.py` |
| `stop()` | `App.destroy()` trong `src/main.py`; hàm `_on_destroy` gắn ở cuối tệp này |

**Kiến thức nền: vì sao luồng nền không được chạm vào Tk.** Tk (thư viện đồ họa bên dưới tkinter và CustomTkinter) gắn với một luồng duy nhất: luồng đã tạo cửa sổ gốc, trong tài liệu này gọi là luồng giao diện. Luồng đó chạy vòng lặp sự kiện (`mainloop`), lần lượt lấy từng sự kiện (bấm chuột, gõ phím, hẹn giờ, vẽ lại) ra xử lý. Khi một luồng khác gọi hàm của widget, tkinter không chạy ngay mà gửi lệnh sang luồng giao diện rồi đứng CHỜ kết quả. Ba chuyện xấu có thể xảy ra: nếu luồng giao diện đang chờ chính luồng kia (chờ một khóa, hay `join()`), hai bên chờ nhau mãi và phần mềm treo; nếu vòng lặp sự kiện chưa chạy hoặc đã dừng, lời gọi chờ 1 giây rồi ném `RuntimeError: main thread is not in main loop`; nếu widget đã bị hủy thì nhận `TclError: invalid command name`. Cả ba đều phụ thuộc thời điểm nên rất khó tái hiện.

Cách làm của tệp này: luồng nền không bao giờ gọi Tk. Nó chỉ đặt một bộ `(hàm, tham số)` vào hàng đợi; luồng giao diện tự hẹn giờ để định kỳ lấy ra chạy.

```text
luồng nền (tác vụ nền, bộ lập lịch, khay hệ thống, ActivationSignal)
      |   post(func, *args)        chỉ đặt vào hàng đợi, không chạm Tk, không chờ ai
      v
  queue.SimpleQueue                hàng đợi vào-trước-ra-trước, an toàn giữa các luồng
      ^
      |   get_nowait()             mỗi 12 ms khi bận, mỗi 80 ms khi rảnh
luồng giao diện:  after(delay, _pump)  ->  _pump() chạy func(*args)  ->  tự hẹn _pump lần sau
```

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–18 | Vấn đề, cách giải, bốn đặc điểm thiết kế |
| Import, hằng | 19–34 | Thư viện và tên thuộc tính gắn lên cửa sổ gốc |
| `UiDispatcher.__init__` | 37–57 | Tạo hàng đợi, ghi nhớ luồng giao diện, hẹn nhịp đầu |
| `stopped`, `is_ui_thread()` | 59–67 | Hỏi trạng thái |
| `post()`, `run()` | 69–86 | Xếp một lời gọi vào hàng đợi / chạy ngay nếu đúng luồng |
| `stop()` | 88–103 | Dừng nhịp kiểm tra, bỏ việc tồn |
| `_schedule()` | 105–113 | Hẹn nhịp kế tiếp bằng `after()` |
| `_pump()` | 115–142 | Một nhịp: lấy và chạy các lời gọi trong một lát thời gian |
| `get_dispatcher()` | 145–165 | Lấy (hoặc tạo) dispatcher của cửa sổ gốc |

### Dòng 1–18 — Docstring: vấn đề và bốn đặc điểm thiết kế

```python
# ◄ Docstring đầu tệp: vì sao widget.after(0, ...) từ luồng nền không an toàn, và bốn tính chất của hàng đợi này.
"""
UiDispatcher: cầu nối an toàn giữa luồng nền và luồng giao diện (Tk).

Tkinter chỉ cho phép thao tác widget trên luồng đã tạo ra nó. Gọi `widget.after(0, ...)`
từ luồng nền "thường chạy được" nhưng không được bảo đảm: có thể treo khi đóng chương trình,
ném `RuntimeError: main thread is not in main loop`, hoặc lỗi `invalid command name` khi
widget đã bị hủy. Cách an toàn là:

    luồng nền  --post(callable)-->  hàng đợi thread-safe  --luồng giao diện lấy ra và chạy

Mỗi cửa sổ gốc (Tk root) có đúng MỘT dispatcher, lấy bằng `get_dispatcher(widget)`.

Đặc điểm:
- Một vòng kiểm tra hàng đợi duy nhất cho toàn ứng dụng (thay cho nhiều vòng `after` riêng lẻ).
- Tự giãn nhịp kiểm tra khi rảnh, tăng nhịp khi đang có tác vụ nền -> ít tốn CPU mà vẫn mượt.
- Mỗi lượt chỉ xử lý trong một lát thời gian ngắn -> hàng nghìn dòng log không làm đơ giao diện.
- Không lồng nhau: nếu một callback mở hộp thoại (messagebox), các callback sau chờ hộp thoại đóng.
"""
```

`widget.after(0, hàm)` gọi từ luồng nền chính là một lời gọi Tk sai luồng: bản thân `after()` phải đăng ký lệnh với Tk, nên vướng đủ ba rủi ro kể ở phần kiến thức nền. Bốn đặc điểm trong docstring lần lượt được hiện thực ở `get_dispatcher()` (một dispatcher cho mỗi cửa sổ gốc), ở khối `finally` của `_pump()` (nhịp nhanh/chậm), ở biến `deadline` (lát thời gian) và ở vị trí của lệnh hẹn lại (không lồng nhau).

### Dòng 19–34 — Import và hằng

```python
from __future__ import annotations

import logging    # ◄ ghi lại ngoại lệ của callback thay vì để nó làm dừng nhịp kiểm tra
import queue    # ◄ hàng đợi an toàn giữa các luồng (SimpleQueue) và ngoại lệ queue.Empty
import threading    # ◄ lấy mã định danh của luồng đang chạy
import time    # ◄ hai đồng hồ: monotonic() cho khoảng "nóng", perf_counter() cho lát thời gian
from tkinter import TclError    # ◄ lỗi Tk ném ra khi thao tác trên cửa sổ đã bị hủy
from typing import Any, Callable

from core.background import TaskRunner    # ◄ bộ chạy tác vụ nền gắn kèm mỗi dispatcher
# ◄ ba hàm dọn đối tượng Tk đúng luồng, xem core/tk_finalizers.py
from core.tk_finalizers import (has_deferred_finalizers, install_thread_safe_tk_finalizers,
                                run_deferred_finalizers)

logger = logging.getLogger(__name__)

_ROOT_ATTRIBUTE = "_app_ui_dispatcher"    # ◄ tên thuộc tính dùng để cất dispatcher lên chính cửa sổ gốc
```

### Dòng 37–57 — `UiDispatcher.__init__`: tạo hàng đợi và hẹn nhịp đầu tiên

```python
class UiDispatcher:
    """Hàng đợi lời gọi cần chạy trên luồng giao diện. Phải được tạo trên luồng giao diện."""

    # ◄ bốn tham số chỉnh nhịp: nghỉ 80 ms khi rảnh, 12 ms khi bận, mỗi nhịp chạy tối đa ~10 ms, "nóng" 1,5 giây sau mỗi post()
    def __init__(self, root, *, idle_interval_ms: int = 80, busy_interval_ms: int = 12,
                 time_slice_ms: float = 10.0, hot_seconds: float = 1.5) -> None:
        self._root = root    # ◄ cửa sổ gốc Tk: nơi gọi after() / after_cancel()
        # ◄ hàng đợi FIFO không giới hạn; put() không bao giờ chặn; mỗi phần tử là bộ (hàm, args, kwargs)
        self._queue: "queue.SimpleQueue[tuple]" = queue.SimpleQueue()
        self._ui_thread_id = threading.get_ident()    # ◄ mã của luồng đang tạo dispatcher, được coi là luồng giao diện
        self._idle_interval_ms = idle_interval_ms
        self._busy_interval_ms = busy_interval_ms
        self._time_slice = time_slice_ms / 1000.0    # ◄ đổi sang giây để so với time.perf_counter()
        self._hot_seconds = hot_seconds
        self._hot_until = 0.0    # ◄ mốc thời gian: trước mốc này vẫn kiểm tra hàng đợi theo nhịp nhanh
        self._after_id = None    # ◄ mã của hẹn giờ after() đang chờ, để hủy được khi dừng
        self._stopped = False    # ◄ True sau khi cửa sổ gốc bị hủy: không nhận, không chạy lời gọi nào nữa
        # Đối tượng Tk (biến, ảnh, phông) bị bộ thu gom rác hủy ở luồng nền sẽ được dọn trên luồng
        # giao diện ở mỗi nhịp kiểm tra, thay vì gọi Tcl sai luồng (xem core.tk_finalizers).
        install_thread_safe_tk_finalizers()
        # Bộ chạy tác vụ nền đi kèm: kết quả được trả về qua chính dispatcher này.
        self.tasks = TaskRunner(self)    # ◄ nơi gọi dùng qua dispatcher.tasks.submit(...)
        self._schedule(self._idle_interval_ms)    # ◄ hẹn nhịp kiểm tra hàng đợi đầu tiên
```

`queue.SimpleQueue` là hàng đợi vào-trước-ra-trước viết bằng C, không giới hạn độ dài. `put()` của nó không bao giờ đứng chờ và an toàn khi nhiều luồng cùng gọi, nên luồng nền gọi `post()` xong là đi tiếp ngay. `threading.get_ident()` trả một số nguyên định danh luồng đang chạy; lớp ghi số này lúc khởi tạo để sau này `is_ui_thread()` so sánh. Chính vì vậy dòng docstring của lớp nhấn mạnh "phải được tạo trên luồng giao diện": tạo ở luồng khác thì lớp sẽ nhận nhầm luồng đó là luồng giao diện.

### Dòng 59–67 — `stopped` và `is_ui_thread()`

```python
    # ------------------------------------------------------------------ API
    @property    # ◄ thuộc tính chỉ đọc: viết dispatcher.stopped, không có dấu ()
    def stopped(self) -> bool:
        """Dispatcher đã dừng (cửa sổ gốc đã bị hủy) hay chưa."""
        return self._stopped

    def is_ui_thread(self) -> bool:
        """Luồng đang gọi có phải luồng giao diện không."""
        return threading.get_ident() == self._ui_thread_id    # ◄ so mã luồng hiện tại với mã đã ghi lúc tạo
```

### Dòng 69–86 — `post()` và `run()`: hai cách gửi việc về luồng giao diện

```python
    def post(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> bool:
        """
        Xếp `func(*args, **kwargs)` vào hàng đợi để chạy trên luồng giao diện.
        Gọi được từ MỌI luồng. Trả False nếu dispatcher đã dừng (lời gọi bị bỏ qua).
        """
        if self._stopped:
            return False    # ◄ cửa sổ đã hủy: báo cho nơi gọi biết lời gọi sẽ không chạy
        self._queue.put((func, args, kwargs))    # ◄ việc DUY NHẤT luồng nền làm: bỏ lời gọi vào hàng đợi, không chạm Tk
        # Vừa có việc: kiểm tra hàng đợi dày hơn trong một lúc để phản hồi nhanh.
        self._hot_until = time.monotonic() + self._hot_seconds    # ◄ monotonic(): đồng hồ chỉ tiến, không nhảy khi chỉnh giờ máy
        return True

    def run(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        """Chạy ngay nếu đang ở luồng giao diện; nếu đang ở luồng nền thì xếp hàng."""
        if self.is_ui_thread():
            func(*args, **kwargs)    # ◄ đã đúng luồng: gọi thẳng, ngoại lệ bay về nơi gọi
        else:
            self.post(func, *args, **kwargs)    # ◄ sai luồng: xếp hàng; ngoại lệ (nếu có) sẽ do _pump ghi log
```

**Vì sao `post()` không cần khóa.** Hàm chỉ đọc một cờ, gọi `put()` (bản thân đã an toàn giữa các luồng) và gán một số thực. Trường hợp xấu nhất là một lời gọi lọt vào hàng đợi đúng lúc chương trình đang dừng: nó nằm lại đó, không bao giờ chạy, và `post()` vẫn trả `True`. Lúc đó phần mềm đang thoát nên không gây hại.

**Giá trị trả về của `post()` được dùng ở đâu.** Bộ lập lịch (`src/schedule_work/scheduler.py` dòng 784–794) dựa vào `False` để biết công việc cần chạy trên luồng giao diện đã không được nhận và trả lại bộ đếm "đang chạy" của công việc đó.

**`run()` khác `post()` hai điểm.** Thứ nhất là thứ tự: gọi từ luồng giao diện thì `run()` chạy NGAY, vượt lên trước những lời gọi mà luồng nền đã xếp hàng từ trước. Thứ hai là ngoại lệ: chạy ngay thì ngoại lệ bay về nơi gọi, còn xếp hàng thì ngoại lệ được ghi log trong `_pump()` và nơi gọi không hay biết. Nếu thứ tự giữa hai nguồn là quan trọng, dùng `post()` cho cả hai.

### Dòng 88–103 — `stop()`: dừng khi cửa sổ gốc bị hủy

```python
    def stop(self) -> None:
        """Dừng vòng kiểm tra và bỏ các lời gọi còn tồn đọng. Gọi trên luồng giao diện."""
        if self._stopped:
            return    # ◄ gọi nhiều lần không sao
        self._stopped = True    # ◄ từ đây post() trả False
        after_id, self._after_id = self._after_id, None    # ◄ lấy mã hẹn giờ ra và xóa nó trong cùng một lệnh
        if after_id is not None:
            try:
                self._root.after_cancel(after_id)    # ◄ hủy nhịp _pump đang chờ
            except (TclError, RuntimeError):
                pass    # ◄ cửa sổ gốc đã hủy trước đó: không còn gì để hủy
        while True:    # ◄ rút sạch hàng đợi để nhả tham chiếu tới các hàm và trang còn nằm trong đó
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
```

`App.destroy()` trong `src/main.py` gọi `self.ui.stop()` sau khi đã dừng bộ lập lịch và biểu tượng khay, trước khi hủy cửa sổ. Thứ tự đó có lý do: các luồng kia là nơi gọi `post()`, dừng chúng trước thì ít lời gọi bị bỏ dở hơn. Việc rút sạch hàng đợi giúp các đối tượng mà lời gọi đang giữ (trang, kết quả truy vấn) được giải phóng thay vì bị treo trong hàng đợi.

### Dòng 105–113 — `_schedule()`: hẹn nhịp kế tiếp

```python
    # ------------------------------------------------------------- nội bộ
    def _schedule(self, delay_ms: int) -> None:
        if self._stopped:
            return
        try:
            # ◄ after(ms, hàm): nhờ vòng lặp sự kiện Tk gọi _pump MỘT lần sau delay_ms mili giây, trên luồng giao diện
            self._after_id = self._root.after(delay_ms, self._pump)
        except (TclError, RuntimeError):
            # Cửa sổ gốc đã bị hủy.
            self._stopped = True
```

`after()` chỉ hẹn một lần, không lặp. Muốn có nhịp đều thì mỗi lần `_pump()` chạy xong phải tự hẹn lại; đó là việc của khối `finally` ở khối mã kế tiếp. `_schedule()` chỉ được gọi từ `__init__` và từ `_pump()`, tức luôn trên luồng giao diện, nên lời gọi `after()` ở đây là hợp lệ.

### Dòng 115–142 — `_pump()`: một nhịp xử lý hàng đợi

```python
    def _pump(self) -> None:    # ◄ một "nhịp": Tk gọi hàm này trên luồng giao diện khi hẹn giờ tới hạn
        self._after_id = None    # ◄ hẹn giờ vừa nổ xong, không còn gì để hủy
        if self._stopped:
            return
        deadline = time.perf_counter() + self._time_slice    # ◄ hạn chót của nhịp này (~10 ms); perf_counter là đồng hồ đo khoảng ngắn chính xác nhất
        try:
            if has_deferred_finalizers():
                run_deferred_finalizers()    # ◄ dọn các biến/ảnh/phông Tk mà luồng nền để lại (core/tk_finalizers.py)
            while True:
                try:
                    func, args, kwargs = self._queue.get_nowait()    # ◄ lấy một lời gọi; hàng đợi rỗng thì ném queue.Empty chứ không chờ
                except queue.Empty:
                    break    # ◄ hết việc
                try:
                    func(*args, **kwargs)    # ◄ chạy lời gọi của luồng nền, ngay trên luồng giao diện
                except Exception:  # pylint: disable=broad-except
                    # ◄ ghi log kèm traceback rồi đi tiếp: một callback hỏng không làm chết cả hàng đợi
                    logger.exception("Lỗi khi xử lý tác vụ giao diện %s",
                                     getattr(func, "__qualname__", repr(func)))
                if self._stopped:
                    return    # ◄ callback vừa rồi đã đóng chương trình: thoát ngay (khối finally sẽ không hẹn lại)
                if time.perf_counter() >= deadline:
                    break    # ◄ hết lát thời gian: nhường cho Tk vẽ và nhận chuột/phím, phần còn lại để nhịp sau
        finally:
            if not self._stopped:
                busy = (not self._queue.empty()    # ◄ còn việc tồn trong hàng đợi
                        or self.tasks.active_count > 0    # ◄ hoặc còn tác vụ nền đang chạy (sắp có kết quả trả về)
                        or time.monotonic() < self._hot_until)    # ◄ hoặc vừa có post() trong 1,5 giây gần đây
                self._schedule(self._busy_interval_ms if busy else self._idle_interval_ms)    # ◄ tự hẹn nhịp kế: 12 ms nếu bận, 80 ms nếu rảnh
```

Đây là trái tim của tệp. Năm điều cần nắm:

1. **Lát thời gian.** Hạn `deadline` được tính trước, và sau mỗi lời gọi hàm kiểm tra đồng hồ. Khi luồng nền dồn hàng nghìn lời gọi (ví dụ ghi từng dòng vào `LogBox`), mỗi nhịp chỉ chạy khoảng 10 ms rồi dừng, 12 ms sau chạy tiếp. Xen giữa hai nhịp, Tk kịp vẽ lại và nhận chuột/phím nên cửa sổ không bị đơ. Vì đồng hồ được kiểm tra SAU khi chạy, mỗi nhịp luôn chạy ít nhất một lời gọi; một lời gọi chậm (vài trăm mili giây) vẫn làm giao diện khựng đúng bằng thời gian đó.
2. **Không lồng nhau.** Lệnh hẹn nhịp kế nằm trong `finally`, tức chỉ chạy khi `_pump()` sắp kết thúc. Nếu một callback mở hộp thoại (`messagebox.showerror(...)`), callback đó chưa trả về, `_pump()` chưa kết thúc, nên chưa có nhịp nào được hẹn. Hộp thoại có vòng lặp sự kiện riêng nên cửa sổ vẫn vẽ bình thường, nhưng các lời gọi trong hàng đợi nằm chờ tới khi người dùng đóng hộp thoại. Nếu hẹn lại ở ĐẦU hàm thì một `_pump()` thứ hai sẽ chạy lồng trong hộp thoại, và callback kế tiếp có thể chạm vào trang mà callback trước còn đang xử lý dở.
3. **Hệ quả của điểm 2.** Trong lúc hộp thoại đó còn mở, MỌI thứ đi qua hàng đợi đều chờ: lệnh từ biểu tượng khay ("Khôi phục", "Đóng chương trình" ở `src/gui/tray_icon.py` dòng 64–67), công việc lập lịch chạy trên giao diện, yêu cầu hiện cửa sổ từ lần mở chương trình thứ hai, kết quả của các tác vụ nền khác. Các hẹn giờ `after()` thông thường của trang thì không bị ảnh hưởng.
4. **Ngoại lệ.** `except Exception` bắt mọi lỗi thông thường của callback và ghi vào log kèm tên hàm (`__qualname__`, ví dụ `HomePage.show_rows`). Các ngoại lệ kiểu `SystemExit`, `KeyboardInterrupt` không thuộc `Exception` nên vẫn bay ra ngoài, sau khi `finally` đã hẹn nhịp kế.
5. **Nhịp nhanh, nhịp chậm.** Khi rảnh, hàm thức dậy 12–13 lần mỗi giây (80 ms) chỉ để thấy hàng đợi rỗng, gần như không tốn CPU. Khi có việc tồn, có tác vụ nền đang chạy, hoặc vừa có `post()` trong 1,5 giây gần đây, nhịp tăng lên 12 ms để kết quả hiện ra gần như tức thì. Độ trễ xấu nhất của một `post()` lúc đang rảnh là khoảng 80 ms, vì `post()` không hẹn lại hẹn giờ đang chờ (nó không được chạm Tk).

### Dòng 145–165 — `get_dispatcher()`: mỗi cửa sổ gốc một dispatcher

```python
def get_dispatcher(widget) -> UiDispatcher:
    """
    Lấy dispatcher của cửa sổ gốc chứa `widget` (tạo mới ở lần gọi đầu tiên).
    Phải gọi trên luồng giao diện.
    """
    root = widget._root()  # pylint: disable=protected-access    # ◄ đi ngược chuỗi master tới cửa sổ gốc chứa widget
    dispatcher = getattr(root, _ROOT_ATTRIBUTE, None)    # ◄ cửa sổ gốc này đã có dispatcher chưa?
    if dispatcher is None or dispatcher.stopped:    # ◄ chưa có, hoặc cái cũ đã dừng: tạo mới
        dispatcher = UiDispatcher(root)
        setattr(root, _ROOT_ATTRIBUTE, dispatcher)    # ◄ cất lên chính cửa sổ gốc để lần gọi sau dùng lại

        def _on_destroy(event, _root=root, _dispatcher=dispatcher):    # ◄ tham số mặc định giữ đúng root và dispatcher của lần tạo này
            # <Destroy> gắn trên cửa sổ gốc cũng nhận sự kiện của widget con -> phải lọc.
            if event.widget is _root:
                _dispatcher.stop()    # ◄ chính cửa sổ gốc bị hủy: dừng nhịp kiểm tra, bỏ việc tồn

        try:
            root.bind("<Destroy>", _on_destroy, add="+")    # ◄ add="+": thêm hàm xử lý, không thay các hàm đã gắn trước
        except TclError:
            pass
    return dispatcher
```

`widget._root()` là hàm nội bộ của tkinter, đi từ widget lên `master` cho tới cửa sổ gốc. Dispatcher được cất làm thuộc tính của cửa sổ gốc dưới tên `_app_ui_dispatcher`, nên `App`, mọi `BasePage`, `LogBox`, màn hình chờ... gọi `get_dispatcher(self)` đều nhận lại cùng một đối tượng: một hàng đợi, một nhịp kiểm tra cho cả ứng dụng. Sự kiện `<Destroy>` gắn trên cửa sổ gốc được Tk gửi cho cả các widget con (vì cửa sổ gốc nằm trong danh sách nhận sự kiện của chúng), nên phải so `event.widget is _root` để chỉ dừng khi chính cửa sổ gốc bị hủy; nếu không, hủy một nút bấm bất kỳ cũng làm dispatcher dừng. Lưới an toàn này bảo đảm dispatcher dừng kể cả khi nơi gọi quên gọi `stop()`.

**Tóm tắt luồng chạy**
- `App.__init__` (`src/main.py`) gọi `get_dispatcher(self)`: tạo `UiDispatcher`, cài bộ dọn đối tượng Tk, tạo `TaskRunner`, hẹn `_pump()` sau 80 ms.
- Các trang (`BasePage.__init__`, `src/gui/base_page.py` dòng 53) gọi `get_dispatcher(self)` và nhận lại đúng đối tượng đó.
- Luồng nền gọi `post(func, ...)`: bộ `(func, args, kwargs)` vào hàng đợi, mốc `_hot_until` được đẩy lùi 1,5 giây.
- `_pump()` chạy trên luồng giao diện: dọn đối tượng Tk tồn, lấy và chạy các lời gọi trong khoảng 10 ms, rồi tự hẹn lại sau 12 ms (bận) hoặc 80 ms (rảnh).
- Callback ném lỗi: lỗi vào log, nhịp vẫn tiếp tục.
- Thoát chương trình: `App.destroy()` gọi `self.ui.stop()`; nếu không, sự kiện `<Destroy>` của cửa sổ gốc cũng gọi `stop()`. Sau đó `post()` trả `False`.

**Lưu ý khi sửa tệp này**
- Không thêm bất kỳ lời gọi Tk nào (kể cả `after`) vào `post()`: hàm này chạy trên luồng nền.
- Không dời lệnh hẹn lại ra khỏi `finally` hay lên đầu `_pump()`: mất tính "không lồng nhau", callback sẽ chạy chồng lên nhau khi có hộp thoại.
- Tăng `time_slice_ms` làm hàng đợi vơi nhanh hơn nhưng cửa sổ kém mượt; giảm `idle_interval_ms` làm phản hồi nhanh hơn lúc rảnh nhưng tốn CPU khi phần mềm nằm ở khay hệ thống cả ngày.
- Callback đưa vào `post()` phải tự kiểm tra widget còn sống không (như `LogBox._append` dùng `winfo_exists()`), vì từ lúc xếp hàng tới lúc chạy trang có thể đã bị hủy. `BasePage.ui()` làm sẵn việc này bằng cờ `_page_alive`.

---

## `src/core/background.py`

**Vai trò.** Tệp cung cấp cách chuẩn để chạy một việc nặng (truy vấn CSDL, gọi mạng, đọc ghi tệp) ngoài luồng giao diện rồi nhận kết quả trở lại đúng luồng giao diện. `TaskRunner.submit()` tạo một luồng nền cho mỗi việc; khi việc xong, nó dùng `UiDispatcher.post()` để gọi các hàm `on_success` / `on_error` / `on_done` trên luồng giao diện. `TaskHandle` là "biên lai" trả cho nơi gọi để hỏi trạng thái hoặc bỏ kết quả. Mỗi `UiDispatcher` tự tạo một `TaskRunner` (thuộc tính `tasks`, `src/core/ui_dispatcher.py` dòng 56), nên không nơi nào tự tạo `TaskRunner` riêng.

Nơi gọi `submit()`: `BasePage.run_async()` ở `src/gui/base_page.py` (dòng 165) là đường chính, mọi trang đi qua đó; ngoài ra có `src/gui/db_setup_dialog.py` (dòng 317, thử kết nối CSDL) và hai chỗ trong `src/main.py` (`App.logout()` thu hồi phiên, `App.get_information_from_server()` tải ngầm bản cập nhật). `TaskHandle` được `BasePage` giữ trong `_task_handles` để gọi `cancel()` khi trang bị hủy (`src/gui/base_page.py` dòng 97–99).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–9 | Bốn nguyên tắc của tác vụ nền |
| Import | 10–17 | Thư viện |
| `TaskHandle` | 20–51 | Biên lai của một tác vụ: kết quả, lỗi, cờ hủy, cờ xong |
| `TaskRunner.__init__`, `active_count` | 54–66 | Bộ đếm tác vụ đang chạy |
| `submit()`: chữ ký và chuẩn bị | 68–89 | Tham số, tạo `TaskHandle` |
| `deliver()` | 91–105 | Giao kết quả, chạy trên luồng giao diện |
| `worker()` | 107–118 | Thân luồng nền |
| Tạo và khởi động luồng | 120–134 | Tăng bộ đếm, tạo luồng daemon |

### Dòng 1–9 — Docstring: bốn nguyên tắc

```python
# ◄ Docstring đầu tệp: bốn nguyên tắc mà mọi tác vụ nền trong phần mềm tuân theo.
"""
Chạy tác vụ nền (truy vấn CSDL, gọi mạng, đọc/ghi tệp...) và trả kết quả về luồng giao diện.

Nguyên tắc:
- Hàm `func` chạy trong luồng nền: KHÔNG được chạm vào widget Tk.
- Các callback `on_success` / `on_error` / `on_done` luôn chạy trên luồng giao diện.
- Mọi ngoại lệ trong luồng nền đều được ghi log; luồng không bao giờ "chết lặng".
- Luồng nền là daemon: đóng ứng dụng không phải chờ tác vụ đang treo (mất mạng, truy vấn dài).
"""
```

Vì sao cần luồng nền: luồng giao diện chỉ làm được một việc mỗi lúc. Nếu nó đứng chờ một truy vấn CSDL 5 giây thì trong 5 giây đó cửa sổ không vẽ lại, không nhận chuột, Windows hiện chữ "Not Responding". Đưa việc chờ sang luồng khác thì luồng giao diện rảnh tay tiếp tục vòng lặp sự kiện.

### Dòng 10–17 — Import

```python
from __future__ import annotations

import itertools    # ◄ itertools.count: bộ đếm tăng dần, dùng đặt tên luồng
import logging
import threading    # ◄ Thread (luồng), Event (cờ giữa các luồng), Lock (khóa)
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)
```

Tệp này không nhập `core.ui_dispatcher`. Chiều phụ thuộc là một chiều: `ui_dispatcher` nhập `TaskRunner`, còn `TaskRunner` chỉ cần một đối tượng có hàm `post()` được truyền vào lúc khởi tạo. Nhờ vậy không có vòng nhập giữa hai tệp.

### Dòng 20–51 — `TaskHandle`: biên lai của một tác vụ

```python
class TaskHandle:
    """Đại diện cho một tác vụ nền đã gửi đi."""

    __slots__ = ("name", "result", "error", "_cancelled", "_done")    # ◄ chỉ cho phép đúng năm thuộc tính này: nhẹ bộ nhớ, gõ sai tên là báo lỗi

    def __init__(self, name: str) -> None:
        self.name = name    # ◄ tên tác vụ, dùng trong log và tên luồng
        self.result: Any = None    # ◄ giá trị hàm nền trả về (luồng nền ghi, luồng giao diện đọc)
        self.error: Optional[BaseException] = None    # ◄ ngoại lệ hàm nền ném ra; None nếu thành công
        self._cancelled = threading.Event()    # ◄ Event: lá cờ an toàn giữa các luồng, có set() / is_set() / wait()
        self._done = threading.Event()    # ◄ được bật khi hàm nền chạy xong, dù thành công hay lỗi

    def cancel(self) -> None:
        """
        Bỏ qua kết quả của tác vụ: các callback sẽ KHÔNG được gọi nữa.
        Không dừng được đoạn mã đang chạy trong luồng nền (Python không hỗ trợ hủy luồng).
        """
        self._cancelled.set()    # ◄ chỉ bật cờ; deliver() thấy cờ này sẽ bỏ qua mọi callback

    @property
    def cancelled(self) -> bool:
        """Tác vụ đã bị yêu cầu bỏ qua kết quả hay chưa."""
        return self._cancelled.is_set()

    @property
    def done(self) -> bool:
        """Đoạn mã trong luồng nền đã chạy xong hay chưa."""
        return self._done.is_set()

    def wait(self, timeout: Optional[float] = None) -> bool:
        """Chờ luồng nền chạy xong (KHÔNG gọi trên luồng giao diện với timeout dài)."""
        return self._done.wait(timeout)    # ◄ chặn luồng đang gọi tới khi xong hoặc hết timeout; trả True nếu đã xong
```

"Hủy" ở đây chỉ có nghĩa là "tôi không cần kết quả nữa". Python không có cách dừng một luồng từ bên ngoài, nên truy vấn đang chạy vẫn chạy cho tới khi tự xong hoặc hết thời gian chờ của nó; chỉ có các callback là không được gọi. `done` bật trước khi callback chạy: nó cho biết luồng nền đã xong, không phải callback đã xong. `App.get_information_from_server()` dùng `done` để không tạo lượt tải cập nhật mới khi lượt trước còn chạy.

### Dòng 54–66 — `TaskRunner`: bộ đếm tác vụ đang chạy

```python
class TaskRunner:
    """Gửi tác vụ sang luồng nền và chuyển kết quả về luồng giao diện qua UiDispatcher."""

    def __init__(self, dispatcher) -> None:
        self._dispatcher = dispatcher    # ◄ UiDispatcher sở hữu runner này; kết quả đi về qua dispatcher.post()
        self._lock = threading.Lock()    # ◄ bảo vệ bộ đếm _active vì nhiều luồng cùng tăng/giảm
        self._active = 0    # ◄ số tác vụ nền chưa chạy xong
        self._sequence = itertools.count(1)    # ◄ bộ đếm 1, 2, 3... để mỗi luồng có tên riêng

    @property
    def active_count(self) -> int:
        """Số tác vụ nền đang chạy (dùng để bộ điều phối giao diện kiểm tra hàng đợi nhanh hơn)."""
        return self._active    # ◄ chỉ đọc một số nguyên nên không cần khóa; UiDispatcher._pump() đọc giá trị này
```

**Vì sao `_active += 1` cần khóa.** Lệnh đó thực ra gồm ba bước: đọc giá trị, cộng một, ghi lại. Hai luồng làm xen kẽ có thể cùng đọc số 3, cùng ghi số 4, và bộ đếm mất một đơn vị. Nếu bộ đếm lệch lên, `UiDispatcher` tưởng luôn có việc đang chạy và giữ nhịp 12 ms mãi; nếu lệch xuống, kết quả về chậm hơn. Bọc trong `with self._lock` thì mỗi lúc chỉ một luồng làm trọn ba bước.

### Dòng 68–89 — `submit()`: tham số và chuẩn bị

```python
    def submit(
        self,
        func: Callable[..., Any],    # ◄ hàm chạy trong luồng nền
        *args: Any,    # ◄ tham số vị trí truyền cho func
        on_success: Optional[Callable[[Any], None]] = None,
        on_error: Optional[Callable[[BaseException], None]] = None,
        on_done: Optional[Callable[[], None]] = None,
        guard: Optional[Callable[[], bool]] = None,
        name: Optional[str] = None,    # ◄ tên hiện trong log và tên luồng
        log_errors: bool = True,    # ◄ False: không tự ghi log lỗi (nơi gọi tự xử lý trong on_error)
    ) -> TaskHandle:
        """
        Chạy `func(*args)` trong luồng nền.

        - on_success(result): gọi trên luồng giao diện khi `func` trả về bình thường.
        - on_error(exc)     : gọi trên luồng giao diện khi `func` ném ngoại lệ.
        - on_done()         : gọi sau cùng (dùng để ẩn loading, mở lại nút bấm).
        - guard()           : trả False thì bỏ qua mọi callback (ví dụ trang đã bị hủy). Guard được
                              kiểm tra lại trước on_done, phòng khi callback trước đó vừa hủy trang.
        """
        task_name = name or getattr(func, "__name__", "task")    # ◄ không đặt tên thì lấy tên hàm
        handle = TaskHandle(task_name)    # ◄ biên lai trả cho nơi gọi, đồng thời là chỗ luồng nền cất kết quả
```

Các tham số sau `*args` chỉ truyền được bằng tên (`on_success=...`). Vì mọi tham số có tên đều dành cho `submit()`, hàm nền `func` chỉ nhận được tham số vị trí; muốn truyền tham số có tên cho `func` thì bọc bằng `lambda` hoặc `functools.partial`. Cách gọi trực tiếp (minh họa, không phải mã của dự án):

```python
handle = dispatcher.tasks.submit(
    database.get_information_all_user,            # chạy trong luồng nền
    on_success=show_rows,                         # luồng giao diện, nhận kết quả
    on_error=lambda exc: print("lỗi:", exc),      # luồng giao diện, nhận ngoại lệ
    on_done=hide_loading,                         # luồng giao diện, luôn chạy sau cùng
    guard=lambda: page.is_alive,                  # trang đã hủy thì bỏ qua cả ba callback
    name="LoadUsers",
)
```

Trong một trang, nên gọi `self.run_async(...)` của `BasePage` thay cho cách trên: nó tự gắn `guard`, tự hiện/ẩn màn hình chờ và có sẵn cách báo lỗi mặc định.

### Dòng 91–105 — `deliver()`: giao kết quả trên luồng giao diện

```python
        def deliver() -> None:    # ◄ hàm lồng (closure): nhớ handle, guard và các callback của lần submit này
            # Chạy trên luồng giao diện.
            if handle.cancelled or (guard is not None and not guard()):    # ◄ tác vụ bị bỏ hoặc trang đã hủy: không gọi callback nào
                return
            try:
                if handle.error is not None:
                    if on_error is not None:
                        on_error(handle.error)    # ◄ hàm nền ném lỗi: đưa ngoại lệ cho on_error
                elif on_success is not None:
                    on_success(handle.result)    # ◄ hàm nền trả về bình thường: đưa kết quả cho on_success
            finally:
                # Kiểm tra lại guard: on_success/on_error có thể vừa hủy chính trang/hộp thoại đó
                # (ví dụ lưu xong thì đóng hộp thoại) - khi ấy on_done không được chạm vào widget nữa.
                if on_done is not None and not handle.cancelled and (guard is None or guard()):
                    on_done()    # ◄ chạy sau cùng, kể cả khi on_success / on_error ném ngoại lệ
```

Hàm lồng là hàm định nghĩa bên trong hàm khác và dùng được biến của hàm ngoài (`handle`, `guard`, `on_success`...). Mỗi lần gọi `submit()` sinh ra một `deliver` riêng mang theo đúng các callback của lần đó.

`guard` được hỏi hai lần. Lần đầu để bỏ qua toàn bộ khi trang đã bị hủy trong lúc việc nền còn chạy. Lần hai trong `finally`, vì chính `on_success` có thể đóng hộp thoại hay hủy trang; khi đó `on_done` (thường là "bật lại nút bấm") sẽ chạm vào widget đã chết nếu không kiểm tra lại. Nếu hàm nền lỗi mà nơi gọi không truyền `on_error`, lỗi chỉ nằm trong log (nếu `log_errors=True`) và người dùng không thấy gì; `BasePage.run_async()` tránh điều đó bằng cách luôn truyền một `on_error` mặc định mở hộp thoại báo lỗi.

### Dòng 107–118 — `worker()`: thân luồng nền

```python
        def worker() -> None:    # ◄ thân của luồng nền
            try:
                handle.result = func(*args)    # ◄ chạy việc nặng (CSDL, mạng, tệp) NGOÀI luồng giao diện
            except BaseException as exc:  # pylint: disable=broad-except
                handle.error = exc    # ◄ giữ ngoại lệ lại để giao cho on_error, không để luồng chết lặng
                if log_errors:
                    logger.error("Tác vụ nền '%s' gặp lỗi: %s", task_name, exc, exc_info=True)    # ◄ exc_info=True: ghi kèm traceback
            finally:
                with self._lock:
                    self._active -= 1    # ◄ xong việc (dù lỗi): giảm bộ đếm dưới sự bảo vệ của khóa
                handle._done.set()  # pylint: disable=protected-access
            self._dispatcher.post(deliver)    # ◄ xếp deliver vào hàng đợi giao diện; dispatcher đã dừng thì kết quả bị bỏ
```

`BaseException` rộng hơn `Exception`: nó gồm cả `SystemExit` và `KeyboardInterrupt`. Bắt rộng như vậy để bất kể hàm nền kết thúc kiểu gì, nơi gọi vẫn nhận được `on_error` và `on_done`; nếu không, màn hình chờ sẽ treo mãi.

**Vì sao đọc/ghi `handle.result` không cần khóa.** Luồng nền ghi `result` hoặc `error` xong mới gọi `post(deliver)`; luồng giao diện chỉ đọc chúng bên trong `deliver`, tức sau khi lời gọi đã đi qua hàng đợi. Hàng đợi tạo ra thứ tự "ghi trước, đọc sau" giữa hai luồng, nên không lúc nào hai bên cùng chạm vào dữ liệu.

### Dòng 120–134 — Tạo và khởi động luồng

```python
        with self._lock:
            self._active += 1    # ◄ tăng TRƯỚC khi tạo luồng để _pump() thấy "đang bận" ngay
        thread = threading.Thread(
            target=worker,
            name=f"bg-{task_name}-{next(self._sequence)}",    # ◄ ví dụ "bg-UpdateCheck-3": dễ nhận ra trong log và trình gỡ lỗi
            daemon=True,    # ◄ luồng daemon: tiến trình thoát được mà không phải chờ luồng này
        )
        try:
            thread.start()
        except BaseException:
            # Không tạo được luồng (hết tài nguyên): trả lại bộ đếm rồi báo lỗi cho nơi gọi.
            with self._lock:
                self._active -= 1
            raise
        return handle
```

Luồng daemon là luồng không giữ chân tiến trình: khi luồng chính kết thúc, Python thoát luôn dù luồng daemon còn chạy. Đổi lại, luồng daemon có thể bị cắt giữa chừng lúc thoát, nên việc nền không được là việc "phải làm trọn" mà không có cơ chế riêng (giao dịch CSDL, ghi tệp kiểu nguyên tử).

Mỗi lần `submit()` tạo một luồng mới, không có bể luồng và không có giới hạn số luồng. Với thao tác do người dùng bấm thì đủ; nhưng một hẹn giờ gọi `run_async()` liên tục trong lúc CSDL đang treo sẽ chồng luồng lên nhau. Nơi gọi nên tự chặn, như `App.get_information_from_server()` kiểm tra `self._update_task.done` trước khi gửi lượt mới.

**Tóm tắt luồng chạy**
- Luồng giao diện gọi `submit(func, ...)`: tạo `TaskHandle`, tăng `_active`, khởi động luồng daemon `bg-<tên>-<số>`, trả `handle` ngay.
- Luồng nền chạy `worker()`: gọi `func(*args)`, cất kết quả vào `handle.result` hoặc lỗi vào `handle.error` (và ghi log).
- Trong `finally`: giảm `_active`, bật cờ `_done`.
- Luồng nền gọi `dispatcher.post(deliver)` rồi kết thúc.
- Ở nhịp `_pump()` kế tiếp, luồng giao diện chạy `deliver()`: hỏi `cancelled` và `guard`, gọi `on_error` hoặc `on_success`, cuối cùng gọi `on_done` (sau khi hỏi lại `guard`).
- Nếu trang bị hủy trước đó, `BasePage.cleanup()` đã gọi `handle.cancel()` và `guard` trả `False`: không callback nào chạy.

**Lưu ý khi sửa tệp này**
- Không có thời gian chờ cho `func`. Nếu hàm nền treo vĩnh viễn (gọi mạng không đặt timeout), `on_done` không bao giờ chạy, màn hình chờ của `run_async(loading=True)` không tự ẩn, và `_active` không giảm nên `UiDispatcher` giữ nhịp 12 ms mãi. Hàm nền phải tự có timeout.
- Giữ thứ tự trong `worker()`: ghi kết quả, giảm bộ đếm, bật `_done`, rồi mới `post(deliver)`. Đảo thứ tự làm `deliver` có thể đọc kết quả chưa được ghi.
- Callback chạy trên luồng giao diện nên phải nhanh; việc nặng tiếp theo thì gọi `submit()` lần nữa.
- `handle.error` giữ nguyên ngoại lệ kèm traceback (và qua đó giữ cả biến cục bộ của hàm nền) cho tới khi `handle` được giải phóng; đừng giữ `handle` lâu hơn cần thiết.

---

## `src/core/tk_finalizers.py`

**Vai trò.** Tệp vá một lỗ hổng rất khó thấy của tkinter: các đối tượng Tk (biến, ảnh, phông) khi bị Python hủy sẽ gọi lệnh Tcl để dọn phía Tk, và việc hủy có thể xảy ra ở luồng nền. Tệp bọc hàm hủy `__del__` của các lớp đó: ở luồng giao diện thì chạy như cũ, ở luồng khác thì xếp đối tượng vào danh sách chờ để luồng giao diện dọn sau. `UiDispatcher.__init__` gọi `install_thread_safe_tk_finalizers()` (`src/core/ui_dispatcher.py` dòng 54) và `UiDispatcher._pump()` gọi `has_deferred_finalizers()` / `run_deferred_finalizers()` ở mỗi nhịp (dòng 121–122). Mã của các trang không gọi gì ở đây. `tests/test_gui_smoke.py` (lớp `TkFinalizerTests`, dòng 573–647) kiểm đúng hai tình huống: bộ thu gom rác chạy ở luồng nền, và luồng nền làm rơi tham chiếu cuối cùng.

**Kiến thức nền: `__del__` chạy ở luồng nào.** Python giải phóng một đối tượng ngay khi không còn biến nào trỏ tới nó (đếm tham chiếu về 0), tại đúng luồng vừa bỏ tham chiếu cuối cùng. Với các đối tượng trỏ vòng vào nhau, bộ thu gom rác (GC) dọn; GC chạy ở bất kỳ luồng nào đang tạo đối tượng mới lúc bộ đếm của nó vượt ngưỡng. Trước khi giải phóng, Python gọi hàm `__del__` của đối tượng nếu có. Hệ quả: một luồng nền đang truy vấn CSDL có thể là nơi chạy `__del__` của một `StringVar` thuộc trang vừa bị hủy sau khi đăng xuất.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–26 | Vấn đề và cách xử lý |
| Import, biến cấp mô-đun | 27–37 | Danh sách chờ, mã luồng giao diện, nhãn "đã bọc" |
| `install_thread_safe_tk_finalizers()` | 40–62 | Chọn các lớp cần bọc |
| `_wrap_finalizer()` | 65–86 | Thay `__del__` của một lớp bằng hàm bọc |
| `has_deferred_finalizers()` | 89–91 | Có đối tượng đang chờ dọn không |
| `run_deferred_finalizers()` | 94–114 | Dọn danh sách chờ trên luồng giao diện |

### Dòng 1–26 — Docstring: vấn đề và cách xử lý

```python
# ◄ Docstring đầu tệp: vì sao __del__ của đối tượng Tk nguy hiểm khi chạy ở luồng nền, và cách tệp này hoãn nó lại.
"""
Dọn dẹp đối tượng Tk đúng luồng, kể cả khi bộ thu gom rác (GC) của Python chạy ở luồng nền.

Vấn đề
------
`tkinter.Variable`, `tkinter.Image`, `tkinter.font.Font` và `PIL.ImageTk.PhotoImage` có `__del__`
gọi lệnh Tcl để xóa biến/ảnh/phông tương ứng. Python chạy `__del__` ở BẤT KỲ luồng nào làm rơi
tham chiếu cuối cùng hoặc kích hoạt GC - rất thường là luồng nền đang truy vấn CSDL, giải mã ảnh.
Khi đó tkinter phải chuyển lệnh Tcl về luồng giao diện và CHỜ luồng giao diện xử lý xong:

- Nếu đúng lúc ấy luồng giao diện đang chờ một khóa mà luồng nền kia đang giữ (khóa import,
  khóa của logging, ...) thì hai luồng chờ nhau mãi mãi -> ứng dụng treo cứng, không có thông báo.
- Nếu vòng lặp sự kiện chưa chạy thì mỗi đối tượng chờ 1 giây rồi báo
  "RuntimeError: main thread is not in main loop".

Lỗi phụ thuộc thời điểm GC chạy nên rất khó tái hiện, nhất là sau khi đăng xuất (toàn bộ widget
của các trang trở thành rác cùng lúc).

Cách xử lý
----------
Bọc các `__del__` đó lại. Ở luồng giao diện: chạy như cũ. Ở luồng khác: KHÔNG gọi Tcl mà giữ đối
tượng lại trong một hàng đợi (thao tác không dùng khóa nên an toàn ngay cả khi đang ở giữa GC);
luồng giao diện dọn chúng ở nhịp kiểm tra kế tiếp của `UiDispatcher`.

`UiDispatcher` tự cài đặt và tự dọn; mã của trang không cần gọi gì ở đây.
"""
```

Tcl là ngôn ngữ kịch bản nằm bên dưới Tk; mọi thao tác của tkinter rốt cuộc là một lệnh Tcl, ví dụ `image delete <tên>`. Cụ thể trong bản Python của dự án: `tkinter.Variable.__del__` gọi `info exists` rồi xóa biến Tcl, `tkinter.Image.__del__` gọi `image delete`, `tkinter.font.Font.__del__` gọi `font delete`, và `PIL.ImageTk.PhotoImage.__del__` cũng gọi `image delete`. Tình huống treo điển hình: luồng nền đang giữ khóa của `logging` (đang ghi một dòng log) thì GC chạy và gọi `__del__` của một ảnh, lệnh Tcl phải chờ luồng giao diện; cùng lúc luồng giao diện muốn ghi log nên đang chờ chính khóa đó. Không bên nào đi tiếp được.

### Dòng 27–37 — Import và biến cấp mô-đun

```python
from __future__ import annotations

import collections    # ◄ collections.deque: hàng đợi hai đầu, thêm/lấy phần tử không cần khóa
import threading
from tkinter import TclError
from typing import Callable, Deque, Optional, Tuple

# (hàm __del__ gốc, đối tượng đang chờ dọn). deque.append/popleft là thao tác nguyên tử, không khóa.
_pending: Deque[Tuple[Callable[[object], None], object]] = collections.deque()    # ◄ danh sách chờ: luồng nền thêm vào, luồng giao diện lấy ra
_ui_thread_id: Optional[int] = None    # ◄ mã luồng giao diện; None nghĩa là chưa cài đặt
_WRAPPED_MARK = "_app_thread_safe_finalizer"    # ◄ nhãn gắn lên hàm __del__ đã bọc, để không bọc hai lần
```

**Vì sao dùng `deque` mà không dùng `queue.Queue` hay một khóa.** `__del__` có thể chạy giữa lúc GC đang làm việc, chen ngang bất kỳ dòng mã nào của luồng đó, kể cả lúc luồng đó đang giữ một khóa. Nếu `__del__` lại đi lấy khóa (như `queue.Queue.put()` làm bên trong), luồng có thể tự chờ chính mình mãi mãi. `deque.append()` và `deque.popleft()` là thao tác đơn lẻ viết bằng C, không lấy khóa nào, nên an toàn trong hoàn cảnh này.

### Dòng 40–62 — `install_thread_safe_tk_finalizers()`: chọn các lớp cần bọc

```python
def install_thread_safe_tk_finalizers() -> None:
    """
    Bọc `__del__` của các lớp đối tượng Tk. Phải gọi trên luồng giao diện (luồng tạo cửa sổ gốc);
    gọi lại nhiều lần không sao.
    """
    global _ui_thread_id  # pylint: disable=global-statement
    if _ui_thread_id is not None:
        return    # ◄ đã cài rồi (ví dụ một dispatcher thứ hai được tạo): không làm lại
    _ui_thread_id = threading.get_ident()    # ◄ luồng đang gọi hàm này được coi là luồng giao diện

    import tkinter           # pylint: disable=import-outside-toplevel
    import tkinter.font      # pylint: disable=import-outside-toplevel

    classes = [tkinter.Variable, tkinter.Image, tkinter.font.Font]    # ◄ ba lớp gốc; StringVar, PhotoImage, CTkFont... kế thừa nên được bảo vệ theo
    try:
        from PIL import ImageTk   # pylint: disable=import-outside-toplevel
    except ImportError:
        pass    # ◄ không có Pillow thì chỉ bọc các lớp của tkinter
    else:    # ◄ nhánh else của try: chỉ chạy khi import thành công
        classes.extend(cls for cls in (getattr(ImageTk, "PhotoImage", None),
                                       getattr(ImageTk, "BitmapImage", None)) if cls is not None)
    for cls in classes:
        _wrap_finalizer(cls)
```

Chỉ cần bọc lớp gốc. `StringVar`, `IntVar`, `BooleanVar` không tự khai báo `__del__` mà dùng của `tkinter.Variable`; `tkinter.PhotoImage` dùng của `tkinter.Image`; `CTkFont` của CustomTkinter kế thừa `tkinter.font.Font`. Thay `__del__` trên lớp gốc là mọi lớp con đổi theo. Riêng `PIL.ImageTk.PhotoImage` và `BitmapImage` là lớp độc lập của Pillow (không kế thừa `tkinter.Image`) nên phải thêm riêng; đây cũng là loại ảnh mà `CTkImage` tạo ra bên trong.

### Dòng 65–86 — `_wrap_finalizer()`: thay `__del__` của một lớp

```python
def _wrap_finalizer(cls: type) -> None:
    original = cls.__dict__.get("__del__")    # ◄ lấy __del__ khai báo NGAY TRÊN lớp này (không tính của lớp cha)
    if original is None or getattr(original, _WRAPPED_MARK, False):
        return    # ◄ lớp không có __del__ riêng, hoặc đã được bọc rồi

    # Các giá trị cần dùng được gắn vào tham số mặc định: `__del__` có thể chạy khi trình thông dịch
    # đang tắt, lúc biến toàn cục của mô-đun đã bị xóa.
    def __del__(self, _original=original, _get_ident=threading.get_ident,
                _defer=_pending.append, _ignored=(TclError, RuntimeError)):
        if _get_ident() == _ui_thread_id:    # ◄ đang ở luồng giao diện: gọi Tcl được
            try:
                _original(self)    # ◄ chạy __del__ gốc như chưa hề bọc
            except _ignored:
                pass   # Cửa sổ gốc đã bị hủy: phía Tcl không còn gì để dọn
        else:
            # Sai luồng: giữ đối tượng lại, luồng giao diện sẽ chạy __del__ gốc.
            # (Python chỉ gọi __del__ một lần cho mỗi đối tượng nên không bị lặp.)
            _defer((_original, self))    # ◄ thêm vào _pending: danh sách chờ giữ một tham chiếu nên đối tượng chưa bị giải phóng

    setattr(__del__, _WRAPPED_MARK, True)    # ◄ đánh dấu đây là hàm bọc
    __del__.__qualname__ = f"{cls.__qualname__}.__del__"    # ◄ đặt tên đầy đủ cho dễ đọc trong traceback
    cls.__del__ = __del__    # ◄ thay __del__ của lớp: mọi đối tượng, kể cả đã tạo từ trước, dùng hàm mới
```

Ba kỹ thuật đáng chú ý:

- **Tham số mặc định làm "kho riêng".** Giá trị mặc định của tham số được tính một lần lúc định nghĩa hàm và đi theo hàm. Hàm bọc cất `original`, `threading.get_ident`, `_pending.append` và bộ lỗi cần bỏ qua vào đó, để không phải tra tên trong mô-đun vào lúc chạy. Lý do ghi trong chú thích gốc: khi Python đang tắt, biến cấp mô-đun có thể đã bị xóa trong khi `__del__` vẫn còn được gọi.
- **"Cứu sống" đối tượng.** Đang giữa lúc bị hủy, đối tượng lại được cất vào `_pending`, tức lại có nơi trỏ tới nó, nên Python hoãn việc giải phóng. Python bảo đảm `__del__` chỉ được gọi tự động một lần cho mỗi đối tượng, nên khi danh sách chờ nhả nó ra, hàm bọc không chạy lại lần nữa.
- **Bộ `(_original, self)`.** Danh sách chờ cất kèm hàm `__del__` gốc của đúng lớp đã bọc, nên luồng giao diện gọi được đúng hàm dọn cho từng loại đối tượng mà không phải tra lại.

### Dòng 89–114 — `has_deferred_finalizers()` và `run_deferred_finalizers()`

```python
def has_deferred_finalizers() -> bool:
    """Có đối tượng Tk nào đang chờ luồng giao diện dọn không."""
    return bool(_pending)    # ◄ deque rỗng cho False; UiDispatcher._pump() hỏi hàm này ở mỗi nhịp


def run_deferred_finalizers(limit: int = 500) -> int:
    """
    Dọn các đối tượng Tk đã bị hủy ở luồng khác (tối đa `limit` đối tượng mỗi lần gọi).
    Chỉ có tác dụng trên luồng giao diện; trả về số đối tượng đã dọn.
    """
    if threading.get_ident() != _ui_thread_id:
        return 0    # ◄ gọi nhầm từ luồng khác: không làm gì, tránh đúng cái lỗi mà tệp này sinh ra để chặn
    count = 0
    while count < limit:    # ◄ giới hạn mỗi lượt để không chiếm luồng giao diện quá lâu khi có hàng nghìn đối tượng (sau đăng xuất)
        try:
            original, obj = _pending.popleft()    # ◄ lấy phần tử cũ nhất; thao tác nguyên tử nên không cần khóa
        except IndexError:
            break    # ◄ danh sách chờ đã hết
        count += 1
        try:
            original(obj)    # ◄ giờ mới gọi __del__ gốc: xóa biến/ảnh/phông phía Tcl, đúng luồng
        except Exception:  # pylint: disable=broad-except
            pass   # Ví dụ TclError khi cửa sổ gốc đã bị hủy
        # Bỏ tham chiếu ngay tại đây để đối tượng được giải phóng trên luồng giao diện
        del original, obj
    return count
```

Lệnh `del original, obj` ở cuối vòng lặp bỏ tham chiếu cuối cùng tới đối tượng ngay trên luồng giao diện, nên bộ nhớ của nó được trả lại ở đây chứ không chờ tới vòng lặp sau. Nếu còn hơn 500 đối tượng, phần dư nằm lại trong `_pending`; `UiDispatcher._pump()` thấy `has_deferred_finalizers()` vẫn đúng ở nhịp sau và dọn tiếp.

**Tóm tắt luồng chạy**
- Dispatcher đầu tiên được tạo: `install_thread_safe_tk_finalizers()` ghi mã luồng giao diện và thay `__del__` của `Variable`, `Image`, `Font`, `ImageTk.PhotoImage`, `ImageTk.BitmapImage`.
- Một đối tượng Tk bị hủy trên luồng giao diện: hàm bọc gọi `__del__` gốc ngay, bỏ qua `TclError` / `RuntimeError`.
- Một đối tượng Tk bị hủy trên luồng nền: hàm bọc chỉ thêm `(hàm gốc, đối tượng)` vào `_pending`, không gọi Tcl.
- Ở nhịp `_pump()` kế tiếp (chậm nhất khoảng 80 ms sau), luồng giao diện gọi `run_deferred_finalizers()`: lấy từng phần tử, gọi `__del__` gốc, nhả tham chiếu.
- Khi dispatcher đã dừng (đang thoát), phần còn lại trong `_pending` không được dọn nữa; Windows thu hồi toàn bộ khi tiến trình kết thúc.

**Lưu ý khi sửa tệp này**
- Trong hàm bọc `__del__` không được thêm lệnh nào lấy khóa, ghi log hay `print`: nó có thể chạy giữa lúc GC làm việc, trên luồng đang giữ đúng khóa đó.
- Nếu dự án dùng thêm một lớp có `__del__` gọi Tcl (lớp ảnh của thư viện khác, chẳng hạn), thêm lớp đó vào danh sách `classes`; lớp con của các lớp đã có thì không cần.
- Hàm cài đặt chỉ ghi nhận luồng ở LẦN GỌI ĐẦU. Gọi lần đầu từ luồng nền sẽ làm mọi đối tượng bị hủy ở luồng giao diện thật rơi vào danh sách chờ và không ai dọn.

---

## `src/logger/logger.py`

**Vai trò.** Tệp cấu hình việc ghi nhật ký cho toàn bộ phần mềm. Mỗi ngày có một thư mục riêng `%APPDATA%\<APP_FOLDER_LOG>\log\<DD-MM-YY>\` chứa hai tệp: `log.log` (các lệnh `logger.info/warning/error...`) và `system_out.log` (mọi thứ `print()` ra và traceback của lỗi chưa bắt). Tệp tự chuyển sang thư mục của ngày mới ở lần ghi đầu tiên sau 0 giờ và tự xóa thư mục quá 15 ngày. `run_app()` trong `src/main.py` gọi `setup_logging(logging.INFO)` đúng một lần, sau khi đã chắc chắn đây là bản duy nhất đang chạy; chế độ dòng lệnh quản trị cấu hình (cũng trong `src/main.py`) gọi `setup_logging(logging.INFO, redirect_std=False)`. `delete_old_logs()` còn được tác vụ lập lịch "xóa log cũ" gọi (`cleanup_old_logs` ở `src/schedule_work/builtin_tasks.py`, dòng 70–77). Các tệp khác không nhập gì từ đây, chỉ viết `logger = logging.getLogger(__name__)`.

Một dòng trong `log.log` có dạng (ví dụ minh họa):

```text
25/12/2026 06:04:44 PM INFO:	 main.py - Line: 228 message: Người dùng đã truy cập vào Trang chủ
```

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–14 | Nơi ghi, cách dùng |
| Import, hằng, thư mục gốc | 15–38 | Định dạng ngày, tên tệp, mẫu dòng log |
| `_today()`, `_day_file()` | 41–53 | Ngày hôm nay, đường dẫn tệp trong thư mục ngày |
| `delete_old_logs()` | 55–81 | Xóa thư mục log quá hạn |
| `DailyFolderFileHandler.__init__` | 84–98 | Mở tệp log hôm nay, dọn log cũ |
| `_write_internal()`, `_cleanup()` | 100–112 | Ghi một dòng nội bộ, gọi dọn log |
| `_rollover_if_new_day()`, `emit()` | 114–132 | Đổi tệp khi sang ngày, ghi một bản ghi |
| `DailyFolderStream` (khởi tạo, đổi tệp) | 135–165 | Thay `sys.stdout` / `sys.stderr` |
| `DailyFolderStream` (các hàm của tệp) | 167–196 | `write`, `flush`, `fileno`, `close`... |
| `setup_logging()` | 199–227 | Điểm vào duy nhất: cấu hình logger gốc |

### Dòng 1–14 — Docstring: ghi ở đâu, dùng thế nào

```python
# ◄ Docstring đầu tệp: hai tệp log theo ngày, tự đổi thư mục khi sang ngày, tự xóa log cũ, và cách gọi từ main.py.
"""
Cấu hình logger cho ứng dụng:
- Ghi log vào  %APPDATA%/<APP_FOLDER_LOG>/log/<DD-MM-YY>/log.log
- Ghi print/lỗi chưa bắt (stdout/stderr) vào  .../<DD-MM-YY>/system_out.log
  (khi đóng gói không có terminal nên cần lưu ra tệp)
- Tự chuyển sang thư mục của ngày mới ngay ở lần ghi đầu tiên sau 0h (không cần thread nền)
- Tự xóa thư mục log cũ quá LOG_EXPIRATION_DAYS ngày

Cách dùng (chỉ gọi 1 lần trong main.py):
    from logger.logger import setup_logging
    setup_logging(logging.INFO)

Các tệp khác chỉ cần:  logger = logging.getLogger(__name__)
"""
```

Bản đóng gói của dự án là ứng dụng cửa sổ (không có cửa sổ dòng lệnh), nên `print()` và traceback không có chỗ hiện ra. Vì vậy `sys.stdout` và `sys.stderr` được thay bằng một đối tượng ghi vào tệp. "Không cần thread nền" nghĩa là không có luồng nào canh đồng hồ chờ 0 giờ: việc so ngày được làm ngay trước mỗi lần ghi.

### Dòng 15–38 — Import, hằng và thư mục gốc chứa log

```python
import datetime    # ◄ lấy ngày hôm nay, tính tuổi của thư mục log
import io    # ◄ io.TextIOBase: lớp cha để tự viết một "tệp văn bản" thay cho stdout/stderr
import logging
import os
import shutil    # ◄ shutil.rmtree: xóa cả cây thư mục
import sys    # ◄ để thay sys.stdout / sys.stderr
import threading    # ◄ khóa cho luồng ghi print

from utils.constants import APP_FOLDER_LOG    # ◄ tên thư mục log của app trong %APPDATA% (src/utils/constants.py dòng 8)

# Định dạng tên thư mục theo ngày, vd: 03-03-25
DAY_FORMAT = "%d-%m-%y"    # ◄ ngày-tháng-năm, năm viết hai chữ số
# Số ngày lưu trữ log, quá thời gian này thì tự động xóa thư mục
LOG_EXPIRATION_DAYS = 15

# Các tệp log trong thư mục ngày, vd: 03-03-25/log.log
LOG_FILE_NAME = "log.log"    # ◄ nơi các lệnh logger.info / error... ghi vào
PRINT_FILE_NAME = "system_out.log"    # ◄ nơi print() và traceback của lỗi chưa bắt ghi vào
# ◄ mẫu một dòng log: thời gian, mức, tên tệp, số dòng, nội dung
LOG_FORMAT = "%(asctime)s %(levelname)s:\t %(filename)s - Line: %(lineno)d message: %(message)s"
LOG_DATE_FORMAT = "%d/%m/%Y %I:%M:%S %p"    # ◄ giờ kiểu 12 tiếng kèm AM/PM

# Thư mục gốc chứa log: C:\Users\<user>\AppData\Roaming\<APP_FOLDER_LOG>\log
_appdata_dir = os.getenv("APPDATA") or os.path.expanduser("~")    # ◄ tính MỘT lần lúc nạp tệp; thiếu APPDATA thì dùng thư mục nhà
log_root_dir = os.path.join(_appdata_dir, APP_FOLDER_LOG, "log")
```

Tệp này không dùng `core/paths.py` mà tự tính thư mục, và dùng một hằng riêng (`APP_FOLDER_LOG`), nên log nằm ở thư mục khác với dữ liệu của app (`APP_FOLDER_DATA`). Muốn gửi log cho người hỗ trợ chỉ cần nén thư mục log, không kèm cấu hình.

### Dòng 41–53 — `_today()` và `_day_file()`

```python
def _today() -> str:
    """
    Trả về ngày hôm nay theo định dạng DAY_FORMAT, vd: 03-03-25
    """
    return datetime.datetime.now().strftime(DAY_FORMAT)    # ◄ giờ địa phương của máy: "sang ngày mới" tính theo đồng hồ Windows

def _day_file(day: str, file_name: str) -> str:
    """
    Trả về đường dẫn tệp trong thư mục của ngày `day`, tạo thư mục nếu chưa có.
    """
    day_dir = os.path.join(log_root_dir, day)
    os.makedirs(day_dir, exist_ok=True)    # ◄ tạo ...\log\<ngày> và các thư mục cha; ném OSError nếu đĩa đầy hoặc không có quyền
    return os.path.join(day_dir, file_name)
```

### Dòng 55–81 — `delete_old_logs()`: xóa thư mục log quá hạn

```python
def delete_old_logs(max_days: int = LOG_EXPIRATION_DAYS) -> list[str]:
    """
    Xóa các thư mục log (tên dạng DD-MM-YY) cũ hơn `max_days` ngày.
    Tuổi được tính theo TÊN thư mục, không theo thời gian sửa đổi (mtime) — mtime của
    thư mục trên Windows có thể thay đổi bất ngờ (antivirus, indexer, xóa/tạo tệp bên trong).

    Trả về danh sách thư mục đã xóa. Hàm KHÔNG tự ghi log vì nó được gọi từ bên trong
    handler (ghi log lúc đó sẽ gọi ngược lại chính handler).
    """
    removed: list[str] = []
    if not os.path.isdir(log_root_dir):
        return removed    # ◄ chưa từng ghi log: không có gì để xóa

    today = datetime.datetime.now()
    for folder in os.listdir(log_root_dir):
        folder_path = os.path.join(log_root_dir, folder)
        if not os.path.isdir(folder_path):
            continue    # ◄ bỏ qua tệp lẻ nằm trong thư mục log
        try:
            folder_date = datetime.datetime.strptime(folder, DAY_FORMAT)    # ◄ đọc ngày từ TÊN thư mục: "03-03-25" thành 0 giờ ngày 3/3/2025
        except ValueError:
            continue  # Không phải thư mục ngày -> bỏ qua
        if (today - folder_date).days > max_days:    # ◄ .days là số ngày trọn đã trôi qua kể từ 0 giờ ngày ghi trên tên thư mục
            # ignore_errors=True: tệp đang bị mở (vd app khác) thì bỏ qua, không crash
            shutil.rmtree(folder_path, ignore_errors=True)
            removed.append(folder_path)    # ◄ ghi nhận là đã xóa, kể cả khi rmtree bỏ sót tệp đang bị khóa
    return removed
```

Ví dụ với `max_days=15`: hôm nay là 25/12 lúc 18 giờ. Thư mục `10-12-26` cách 15 ngày 18 giờ, `.days` bằng 15, không lớn hơn 15 nên được giữ. Thư mục `09-12-26` có `.days` bằng 16 nên bị xóa. Như vậy luôn còn hôm nay và 15 ngày trước đó. Thư mục có tên không đúng dạng ngày (do người dùng tự tạo) được bỏ qua, không bao giờ bị xóa.

Vì `ignore_errors=True` nuốt mọi lỗi, danh sách trả về là "các thư mục đã thử xóa". Nếu một tệp bên trong đang bị chương trình khác mở, thư mục còn lại trên đĩa nhưng vẫn được báo là đã xóa; lần dọn sau sẽ thử lại và báo lại.

### Dòng 84–98 — `DailyFolderFileHandler`: mở tệp log của hôm nay

```python
class DailyFolderFileHandler(logging.FileHandler):    # ◄ kế thừa FileHandler có sẵn của logging, chỉ thêm việc đổi thư mục theo ngày
    """
    FileHandler tự chuyển sang  <log_root_dir>/<DD-MM-YY>/log.log  khi sang ngày mới.

    Ngày được kiểm tra ngay trước mỗi lần ghi, nên bản ghi đầu tiên sau 0h luôn vào đúng
    thư mục mới. logging gọi emit() trong khi đã giữ self.lock, nên việc đổi tệp an toàn
    khi nhiều thread cùng ghi log.
    """

    def __init__(self, formatter: logging.Formatter | None = None) -> None:
        self.current_day = _today()    # ◄ ngày của tệp đang mở, dùng để phát hiện "đã sang ngày mới"
        # ◄ mở ngay tệp log của hôm nay; mode="a" là ghi nối vào cuối, không xóa nội dung cũ
        super().__init__(_day_file(self.current_day, LOG_FILE_NAME), mode="a", encoding="utf-8")
        if formatter is not None:
            self.setFormatter(formatter)  # Gắn trước _cleanup để dòng log xóa thư mục cũng có định dạng
        self._cleanup()    # ◄ mỗi lần khởi động: xóa các thư mục log quá hạn
```

Trong thư viện `logging`, handler là nơi nhận bản ghi và đưa nó tới đích (ở đây là một tệp). Mỗi handler có sẵn một khóa (`self.lock`); `logging` lấy khóa đó trước khi gọi `emit()` và nhả sau khi xong. Vì thế toàn bộ mã trong `emit()`, kể cả việc đóng tệp cũ và mở tệp mới, không bao giờ chạy đồng thời trên hai luồng.

### Dòng 100–112 — `_write_internal()` và `_cleanup()`

```python
    def _write_internal(self, level: int, msg: str) -> None:
        """Ghi một dòng thẳng vào tệp hiện tại, không đi qua logger (tránh đệ quy)."""
        record = logging.LogRecord("logger", level, __file__, 0, msg, None, None)    # ◄ tự tạo bản ghi: tên "logger", tệp này, dòng 0
        logging.FileHandler.emit(self, record)    # ◄ gọi emit của LỚP CHA, bỏ qua emit() bên dưới nên không kiểm tra ngày lần nữa

    def _cleanup(self) -> None:
        try:
            removed = delete_old_logs()
        except Exception as e:  # pylint: disable=broad-except
            self._write_internal(logging.ERROR, f"Không thể xóa thư mục log cũ: {e}")    # ◄ việc dọn log hỏng không được phép làm hỏng việc ghi log
            return
        for path in removed:
            self._write_internal(logging.INFO, f"Xóa thư mục log cũ: {path}")
```

Nếu handler tự gọi `logging.info(...)` để báo việc mình vừa làm, lời gọi đó lại đi vào chính handler này, lại kiểm tra ngày, lại dọn, và có thể lặp vô hạn. `_write_internal()` tránh vòng đó bằng cách dựng bản ghi bằng tay và gọi thẳng hàm ghi của lớp cha. Các dòng viết kiểu này hiện trong log với tên tệp `logger.py` và `Line: 0`.

### Dòng 114–132 — `_rollover_if_new_day()` và `emit()`: đổi tệp khi sang ngày

```python
    def _rollover_if_new_day(self) -> None:
        day_now = _today()
        if day_now == self.current_day:
            return    # ◄ vẫn trong ngày: đường đi thường gặp nhất, chỉ tốn một lần so chuỗi
        old_path = self.baseFilename    # ◄ đường dẫn tệp của ngày cũ, để ghi vào dòng nối tiếp
        self.current_day = day_now    # ◄ ghi nhận ngày mới NGAY, trước khi tạo được thư mục mới (xem ghi chú bên dưới)
        if self.stream:
            self.stream.close()
            self.stream = None  # FileHandler.emit() sẽ tự mở lại theo baseFilename mới
        self.baseFilename = _day_file(day_now, LOG_FILE_NAME)    # ◄ trỏ sang ...\log\<ngày mới>\log.log, tạo thư mục nếu chưa có
        self._write_internal(logging.INFO, f"Sang ngày mới, tiếp tục log từ tệp: {old_path}")    # ◄ dòng đầu của tệp mới chỉ về tệp cũ
        self._cleanup()    # ◄ sang ngày: tiện thể xóa thư mục quá hạn

    def emit(self, record: logging.LogRecord) -> None:    # ◄ logging gọi hàm này cho MỖI bản ghi, trong lúc đang giữ khóa của handler
        try:
            self._rollover_if_new_day()
        except Exception:  # pylint: disable=broad-except
            self.handleError(record)    # ◄ lỗi khi đổi tệp: in traceback ra stderr rồi vẫn cố ghi bản ghi
        super().emit(record)    # ◄ ghi bản ghi vào tệp; tự mở lại tệp nếu stream đang là None
```

Phần mềm thường nằm ở khay hệ thống qua đêm, nên việc sang ngày xảy ra khi chương trình đang chạy. Bản ghi đầu tiên sau 0 giờ làm `_today()` khác `current_day`: tệp cũ được đóng, `baseFilename` trỏ sang thư mục ngày mới, và `FileHandler.emit()` của lớp cha tự mở tệp mới khi thấy `stream` là `None`.

**Một trường hợp biên cần biết.** `current_day` được gán ngày mới trước khi `_day_file()` tạo xong thư mục mới. Nếu đúng lúc đó `_day_file()` ném `OSError` (đĩa đầy, thư mục bị chương trình khác khóa), `emit()` bắt lỗi và ghi tiếp, nhưng `baseFilename` vẫn là tệp của ngày cũ, còn `current_day` đã là ngày mới nên các lần ghi sau không thử đổi tệp nữa. Kết quả là log của cả ngày hôm đó nằm trong thư mục của ngày hôm trước, và lượt dọn log của ngày đó bị bỏ qua. Lớp `DailyFolderStream` bên dưới làm theo thứ tự an toàn hơn: mở tệp mới trước, thành công rồi mới đổi ngày.

### Dòng 135–165 — `DailyFolderStream`: thay cho `sys.stdout` / `sys.stderr`

```python
class DailyFolderStream(io.TextIOBase):    # ◄ một "tệp văn bản" tự viết; print() và traceback chỉ cần các hàm write / flush
    """
    Thay thế sys.stdout / sys.stderr: ghi vào  <log_root_dir>/<DD-MM-YY>/system_out.log
    và tự chuyển tệp khi sang ngày mới.

    - Dùng CHUNG 1 tệp cho stdout và stderr (1 handle duy nhất) -> không bị chồng chéo nội dung.
    - Mọi thao tác nằm trong lock, và tệp mới được mở TRƯỚC khi đóng tệp cũ, nên thread khác
      đang print() không bao giờ gặp lỗi "I/O operation on closed file".
    """

    def __init__(self) -> None:
        super().__init__()
        self._lock = threading.Lock()    # ◄ nhiều luồng cùng print(): mỗi lúc chỉ một luồng được ghi hoặc đổi tệp
        self._day = _today()
        self._file = self._open(self._day)    # ◄ mở ...\log\<hôm nay>\system_out.log

    @staticmethod    # ◄ hàm thuộc lớp nhưng không dùng tới self
    def _open(day: str):
        # buffering=1: ghi theo từng dòng -> app crash vẫn không mất các dòng print cuối
        # ◄ mode="a": ghi nối vào cuối tệp; tệp cố ý để mở lâu dài nên tắt cảnh báo "nên dùng with" của pylint
        return open(_day_file(day, PRINT_FILE_NAME), mode="a", encoding="utf-8", buffering=1)  # pylint: disable=consider-using-with

    def _rollover_if_new_day(self) -> None:
        day_now = _today()
        if day_now == self._day:
            return
        new_file = self._open(day_now)    # ◄ mở tệp ngày mới TRƯỚC; nếu lỗi thì chưa có gì thay đổi, lần ghi sau thử lại
        old_file, self._file, self._day = self._file, new_file, day_now    # ◄ đổi cả ba giá trị trong một lệnh gán
        try:
            old_file.close()
        except OSError:
            pass
```

`io.TextIOBase` là lớp cha chuẩn của mọi "tệp văn bản" trong Python. Kế thừa nó và viết lại vài hàm là đủ để `print()` chấp nhận đối tượng này thay cho màn hình. Khác với handler của `logging` (đã có khóa sẵn), lớp này phải tự tạo khóa vì `print()` không có cơ chế bảo vệ nào giữa các luồng.

### Dòng 167–196 — Các hàm mà một "tệp" phải có

```python
    @property
    def encoding(self) -> str:  # type: ignore[override]
        return "utf-8"    # ◄ một số thư viện hỏi sys.stdout.encoding trước khi in

    def writable(self) -> bool:
        return True    # ◄ báo đây là luồng ghi được

    def isatty(self) -> bool:
        return False    # ◄ không phải cửa sổ dòng lệnh: thư viện sẽ không in mã màu hay thanh tiến trình

    def write(self, s: str) -> int:    # ◄ print() và phần in traceback gọi hàm này
        with self._lock:
            try:
                self._rollover_if_new_day()
            except OSError:
                pass  # Không mở được tệp mới -> tiếp tục ghi vào tệp cũ
            return self._file.write(s)    # ◄ trả số ký tự đã ghi, đúng giao ước của tệp văn bản

    def flush(self) -> None:
        with self._lock:
            self._file.flush()

    def fileno(self) -> int:
        with self._lock:
            return self._file.fileno()    # ◄ số hiệu tệp của hệ điều hành, cho thư viện nào cần ghi thẳng

    def close(self) -> None:
        with self._lock:
            self._file.close()
        super().close()    # ◄ đánh dấu đối tượng đã đóng theo giao ước của io
```

Khóa ở đây là `threading.Lock` thường, tức không cho cùng một luồng lấy hai lần. Vì vậy bên trong `write()` không được có lệnh nào dẫn tới một lần `print()` khác trên cùng luồng; mã hiện tại chỉ gọi các hàm tệp của thư viện chuẩn nên không vi phạm.

### Dòng 199–227 — `setup_logging()`: điểm vào duy nhất

```python
_configured = False    # ◄ cờ cấp mô-đun: setup_logging() đã chạy chưa


def setup_logging(level: int = logging.INFO, redirect_std: bool = True) -> None:
    """
    Cấu hình root logger (thay cho logging.basicConfig). Gọi 1 lần khi khởi động app;
    gọi lại lần nữa sẽ không làm gì.

    - level: mức log của root logger (logging.DEBUG / INFO / ...).
    - redirect_std: chuyển print()/traceback sang system_out.log. Khi debug trong IDE
      có thể đặt False để vẫn thấy print trên terminal.
    """
    # ◄ cho phép hàm gán lại cờ ở cấp mô-đun
    global _configured  # pylint: disable=global-statement  # chỉ là cờ "đã cấu hình", không đổi sau đó
    if _configured:
        return
    _configured = True

    if redirect_std:
        stream = DailyFolderStream()
        sys.stdout = stream    # ◄ từ đây print() ghi vào system_out.log
        sys.stderr = stream    # ◄ traceback của lỗi chưa bắt cũng vào cùng tệp (chung một đối tượng)

    root = logging.getLogger()    # ◄ logger gốc: mọi logger con (logging.getLogger(__name__)) đều chuyển bản ghi về đây
    # Tương đương force=True của basicConfig: gỡ handler có sẵn do thư viện khác gắn vào
    for handler in root.handlers[:]:    # ◄ [:] tạo bản sao danh sách để gỡ phần tử trong lúc duyệt
        root.removeHandler(handler)
        handler.close()
    # ◄ handler duy nhất của logger gốc: ghi tệp theo ngày với mẫu dòng đã khai báo ở đầu tệp
    root.addHandler(DailyFolderFileHandler(logging.Formatter(LOG_FORMAT, datefmt=LOG_DATE_FORMAT)))
    root.setLevel(level)    # ◄ bản ghi dưới mức này (ví dụ DEBUG khi level=INFO) bị bỏ
```

Các tệp khác chỉ viết `logger = logging.getLogger(__name__)` mà log vẫn vào đúng tệp, vì trong `logging` các logger xếp thành cây: logger tên `core.env` không có handler riêng nên chuyển bản ghi lên logger gốc, nơi có handler vừa gắn ở đây.

`run_app()` trong `src/main.py` gọi hàm này bên trong khối `with single_instance(...)`. Lý do được ghi trong chính `src/main.py`: lần mở thứ hai (bị chặn vì đã có bản đang chạy) không được đụng tới thư mục log hay `system_out.log` của bản đang chạy. Hệ quả là mọi lệnh ghi log chạy trước thời điểm đó (ví dụ ở cấp mô-đun, lúc nạp tệp) sẽ không vào tệp.

Hàm không bắt lỗi khi tạo `DailyFolderStream` hoặc handler. Nếu `%APPDATA%` không ghi được (đĩa đầy, hồ sơ người dùng lỗi), `OSError` bay ra khỏi `setup_logging()` và phần mềm dừng ngay lúc khởi động; với bản đóng gói không có cửa sổ dòng lệnh thì người dùng không thấy thông báo nào.

**Tóm tắt luồng chạy**
- `run_app()` (`src/main.py`) gọi `setup_logging(logging.INFO)` sau khi lấy được mutex "chỉ một bản chạy".
- `DailyFolderStream()` mở `system_out.log` của hôm nay; `sys.stdout` và `sys.stderr` trỏ vào nó.
- Logger gốc bị gỡ hết handler cũ rồi gắn một `DailyFolderFileHandler`; khi khởi tạo, handler mở `log.log` của hôm nay và gọi `delete_old_logs()`.
- Mỗi `logger.info(...)` ở bất kỳ tệp nào: `logging` lấy khóa của handler, gọi `emit()`, `emit()` kiểm tra ngày rồi ghi một dòng.
- Mỗi `print(...)` hoặc traceback: `DailyFolderStream.write()` lấy khóa riêng, kiểm tra ngày, ghi vào `system_out.log`.
- Bản ghi đầu tiên sau 0 giờ: đổi sang thư mục ngày mới, ghi dòng "Sang ngày mới...", dọn thư mục quá hạn.
- Hằng ngày (mặc định 00:30, theo `SCHEDULE` trong `src/utils/constants.py`), tác vụ lập lịch `cleanup_old_logs` gọi `delete_old_logs(days)` với số ngày do Admin đặt.

**Lưu ý khi sửa tệp này**
- Bên trong handler không gọi `logging.*` hay `logger.*`; cần ghi thì dùng `_write_internal()`. Tương tự, `delete_old_logs()` không được tự ghi log (xem docstring của hàm).
- Đổi `DAY_FORMAT` thì các thư mục tạo theo định dạng cũ không còn được nhận ra là thư mục ngày, nên không bao giờ bị xóa.
- Khi sửa `_rollover_if_new_day()` của handler, nên theo thứ tự của `DailyFolderStream`: tạo được tệp mới rồi mới đổi `current_day`.
- Đừng gọi `setup_logging()` trước khi kiểm tra "chỉ một bản chạy", và đừng ghi log ở cấp mô-đun trong các tệp khác.

