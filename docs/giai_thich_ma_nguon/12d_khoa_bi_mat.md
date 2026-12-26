# Khóa bí mật: kho khóa, lệnh cấp khóa và cấu hình nhúng trong exe

Nhóm tệp này trả lời câu hỏi: phần mềm cần mật khẩu hộp thư, tài khoản dịch vụ, mật khẩu SQL, vậy những giá trị đó nằm
ở đâu và ai đưa chúng vào? `secret_store.py` là nơi mọi mã nguồn hỏi khóa; `secret_cli.py` là lệnh để quản trị viên cấp
khóa cho cả máy; `db_embedded_config.py` lo riêng phần thông số kết nối CSDL nhúng trong exe. Ba tệp trong `tools/` là
công cụ chạy trên máy lập trình, trước khi đóng gói, để tạo hoặc xóa các tệp nhúng. Cách sử dụng từng bước (chọn nguồn
nào, đổi khóa, xử lý sự cố) đã có ở [`docs/HUONG_DAN_KHOA_BI_MAT.md`](../HUONG_DAN_KHOA_BI_MAT.md); tài liệu này chỉ
giải thích mã.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/services/secret_store.py`](../../src/services/secret_store.py) | 421 | Kho khóa bí mật: `get_secret()` tìm lần lượt ở bốn nguồn; hàm ghi/xóa cho từng nguồn |
| [`src/services/secret_cli.py`](../../src/services/secret_cli.py) | 155 | Ba lệnh của exe để cấp, xem tên, xóa khóa trong kho của máy |
| [`src/services/db_embedded_config.py`](../../src/services/db_embedded_config.py) | 290 | Mã hóa/giải mã dữ liệu nhúng; tạo và đọc cấu hình CSDL nhúng trong exe |
| [`tools/_runner.py`](../../tools/_runner.py) | 78 | Phần chung của các công cụ: chạy lại bằng `.venv_source`, giữ cửa sổ khi nhấp đúp |
| [`tools/embed_secrets.py`](../../tools/embed_secrets.py) | 183 | Công cụ tạo/xem/xóa tệp khóa nhúng `src/core/_embedded_secrets.py` |
| [`tools/embed_db_config.py`](../../tools/embed_db_config.py) | 178 | Công cụ tạo/xem/xóa tệp cấu hình CSDL nhúng `src/core/_embedded_db.py` |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-26. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

---

## `src/services/secret_store.py`

**Vai trò.** Tệp này là cửa duy nhất để mã nguồn lấy một giá trị bí mật: gọi `get_secret("TEN_KHOA")` rồi dùng, không cần
biết giá trị nằm ở đâu. Nơi gọi: `src/services/notification_service.py` (các khóa `NOTIFICATION_*`),
`src/services/database_service.py` (`OTP_HMAC_KEY`) và dịch vụ gửi email. `src/services/secret_cli.py` dùng các hàm
của kho máy; `tools/embed_secrets.py` dùng các hàm của kho nhúng. Tệp dựa vào `src/core/env.py` (đọc `.env`),
`src/utils/secret_box.py` (DPAPI theo tài khoản), `src/services/db_machine_config.py` (DPAPI theo máy, đặt quyền thư mục,
kiểm tra tệp có do quản trị viên tạo ra không)
và `src/services/db_embedded_config.py` (hai hàm `seal()`/`unseal()`).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, hằng số | 1–86 | Mô tả bốn nguồn; mẫu tên khóa; tên và nhãn của từng nguồn |
| `SecretStoreError`, `check_name()` | 89–99 | Lỗi hiển thị được cho người dùng; kiểm tra tên khóa |
| `user_store_path()`, `_read_json_object()`, `_user_values()` | 102–150 | Nguồn 2: vị trí, đọc và giải mã kho của người dùng |
| `set_user_secret()`, `delete_user_secret()` | 153–180 | Nguồn 2: thêm/xóa một khóa |
| `machine_store_path()`, `_machine_values()` | 183–214 | Nguồn 3: vị trí, đọc và giải mã kho của máy; bỏ qua kho không do quản trị viên tạo |
| `write_machine_secrets()` | 217–256 | Nguồn 3: ghi khóa (cần quyền quản trị) |
| `remove_machine_secrets()` | 259–289 | Nguồn 3: xóa vài khóa hoặc cả kho (cần quyền quản trị) |
| `_embedded_module()`, `_embedded_values()`, `embedded_names()` | 296–325 | Nguồn 4: đọc khóa nhúng trong exe |
| `_TEMPLATE`, `create_embedded_secrets()`, `remove_embedded_secrets()` | 328–370 | Nguồn 4: sinh/xóa tệp nhúng trước khi đóng gói |
| `_lookup()` | 377–392 | Tìm lần lượt bốn nguồn, trả (giá trị, tên nguồn) |
| `get_secret()`, `has_secret()`, `secret_source()`, `describe()` | 395–421 | Các hàm công khai để đọc và kiểm tra khóa |

### Dòng 1–30 — Docstring: bốn nguồn và giới hạn của chúng

```python
# ◄ `r"""` là chuỗi thô: dấu `\` trong đường dẫn Windows được giữ nguyên, không bị hiểu là ký tự đặc biệt
r"""
KHO KHÓA BÍ MẬT dùng chung của phần mềm: mật khẩu hộp thư gửi mail, tài khoản dịch vụ, API key...

Người dùng cuối KHÔNG cần biết các giá trị này. Mã nguồn chỉ gọi một hàm:

    from services.secret_store import get_secret
    password = get_secret("NOTIFICATION_PASSWORD")      # "" nếu chưa cấp ở đâu cả

Hàm tìm theo thứ tự ưu tiên (nguồn đứng trước thắng nguồn đứng sau):

    1. Biến môi trường / tệp .env          máy lập trình, hoặc IT muốn ghi đè trên một máy
    2. Kho của NGƯỜI DÙNG                  %APPDATA%\<app>\data\secrets.json   - DPAPI theo tài khoản Windows
    3. Kho của MÁY                         %PROGRAMDATA%\<app>\secrets.json     - DPAPI theo máy, IT cấp một lần
    4. Kho NHÚNG trong exe                 src/core/_embedded_secrets.py        - làm rối, sinh trước khi đóng gói

Chọn nguồn nào (chi tiết và hình minh họa: docs/HUONG_DAN_KHOA_BI_MAT.md):

    - Muốn người dùng tải exe về là dùng, không ai phải làm gì trên máy họ  -> nguồn 4 (chạy tools/embed_secrets.py)
    - Không muốn bí mật nằm trong exe, IT chạy một lệnh trên mỗi máy        -> nguồn 3 (<exe> --provision-secrets,
                                                                               xem services/secret_cli.py)
    - Thử nghiệm trên máy lập trình                                         -> nguồn 1 (.env)

GIỚI HẠN CỦA NGUỒN 4 - ĐỌC KỸ: khóa giải mã buộc phải nằm trong exe, nên đây là LÀM RỐI chứ không phải
bí mật tuyệt đối. Người dùng thường, công cụ tìm chuỗi và kho git đều không thấy giá trị, nhưng người biết
dịch ngược exe Python vẫn lấy được. Chỉ nhúng những khóa có QUYỀN TỐI THIỂU (tài khoản dịch vụ riêng, hộp
thư chỉ để gửi...), và đổi khóa rồi phát hành bản mới ngay khi nghi bị lộ.

Thêm một khóa mới: KHÔNG phải sửa tệp này. Chỉ cần đặt một tên (chữ in hoa, số, gạch dưới), cấp giá trị
bằng một trong bốn nguồn trên, rồi gọi get_secret("TEN_KHOA") ở nơi cần dùng.
"""
```

**Điều cần nhớ.** Nguồn đứng trước thắng nguồn đứng sau, và nguồn càng "riêng" càng đứng trước. Nhờ vậy một lập trình
viên có thể thử bằng `.env` dù exe đã nhúng sẵn khóa khác. DPAPI (Data Protection API) là dịch vụ mã hóa có sẵn của
Windows: Windows tự giữ khóa giải mã, gắn với tài khoản (nguồn 2) hoặc với máy (nguồn 3), nên phần mềm không phải cất
khóa ở đâu cả. Nguồn 4 không có lợi thế này: exe phải mang theo cả bản mã lẫn khóa giải mã.

### Dòng 31–65 — Import

```python
from __future__ import annotations    # ◄ giữ chú thích kiểu ở dạng chuỗi, không tính khi nạp tệp

import json    # ◄ ba kho đều là JSON "tên khóa" -> "giá trị"
import logging    # ◄ ghi cảnh báo khi một kho hỏng; không bao giờ ghi giá trị khóa
import os    # ◄ đọc biến môi trường PROGRAMDATA, xem tệp kho đã có chưa
import re    # ◄ biểu thức chính quy để kiểm tra tên khóa
import secrets    # ◄ bộ sinh số ngẫu nhiên an toàn cho mật mã (khác `random`)
import sys    # ◄ để thêm thư mục `src` vào đường tìm module
from datetime import datetime    # ◄ ghi thời điểm tạo vào đầu tệp nhúng
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

# Chạy trực tiếp tệp này (hoặc gọi từ thư mục tools) vẫn tìm được các gói trong src
SRC_DIR = Path(__file__).resolve().parents[1]    # ◄ tệp này ở `src/services/`, lùi hai cấp là ra `src`
if str(SRC_DIR) not in sys.path:    # ◄ đã có trong đường tìm thì không thêm lần hai
    sys.path.insert(0, str(SRC_DIR))    # ◄ đặt đầu danh sách để `core`, `services`, `utils` của dự án được tìm thấy trước

# pylint: disable=wrong-import-position    # ◄ báo pylint: các import dưới buộc phải đứng sau đoạn sửa `sys.path`
# ◄ đọc biến môi trường/.env, tự giải mã nếu giá trị ở dạng "dpapi:..."
from core.env import env_secret
# ◄ đổi tên tệp thành đường dẫn trong %APPDATA%\DucQuan\data
from core.paths import data_path
# ◄ `seal` = mã hóa kèm chống sửa, `unseal` = giải mã: dùng chung với cấu hình CSDL nhúng
from services.db_embedded_config import EmbeddedConfigError, seal, unseal
# ◄ dùng lại phần mã hóa phạm vi máy, kiểm tra chủ sở hữu và khóa thư mục của cấu hình CSDL chung
from services.db_machine_config import (
    MACHINE_PREFIX,    # ◄ tiền tố "dpapi-machine:" đánh dấu giá trị đã mã hóa phạm vi máy
    MachineConfigError,    # ◄ lỗi chung khi mã hóa/giải mã/đặt quyền ở phạm vi máy
    _print,    # ◄ in ra màn hình kèm ghi log, dùng cho câu CẢNH BÁO khi cấp khóa
    check_machine_file,    # ◄ kho không do quản trị viên tạo ra: ghi cảnh báo một lần, báo cho nơi gọi bỏ qua
    is_trusted_file,    # ◄ tệp và thư mục chứa nó có chủ sở hữu là Administrators/SYSTEM không
    prepare_machine_folder,    # ◄ tạo hoặc thay thư mục chung rồi khóa quyền, trước khi ghi
    protect_machine_text,
    set_admin_owner,    # ◄ đặt chủ sở hữu của tệp vừa ghi là nhóm Administrators
    unprotect_machine_text,
)
# ◄ tên thư mục dữ liệu ("DucQuan") và bảng tên tệp (`FILE_PATH["SECRETS"]` = "secrets.json")
from utils.constants import APP_FOLDER_DATA, FILE_PATH
# ◄ mã hóa/giải mã DPAPI theo tài khoản Windows (tiền tố "dpapi:")
from utils.secret_box import is_protected, protect_text, unprotect_text
# ◄ `StoreError`: lỗi khi Windows (DPAPI) không mã hóa/giải mã được; `atomic_write`: ghi ra tệp tạm rồi đổi tên, mất điện giữa chừng không làm hỏng tệp cũ
from utils.secure_session_store import StoreError, atomic_write
```

Các hàm mượn từ `db_machine_config.py` được giải thích ở [`14a_cau_hinh_csdl.md`](14a_cau_hinh_csdl.md). `secrets.json` và
`database.json` nằm chung một thư mục trong `C:\ProgramData`, nên dùng chung một cách khóa và một cách kiểm tra.

### Dòng 67–86 — Hằng số: mẫu tên khóa, tên nguồn, vị trí tệp nhúng

```python
logger = logging.getLogger(__name__)    # ◄ logger mang tên module này

# Tên khóa giống tên biến môi trường: bắt đầu bằng chữ in hoa, chỉ gồm chữ in hoa, số và gạch dưới
# ◄ một chữ in hoa rồi 1–63 ký tự in hoa/số/gạch dưới: tổng cộng 2–64 ký tự
NAME_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")

SOURCE_ENV = "env"    # ◄ bốn mã nguồn ngắn, do `secret_source()` trả về
SOURCE_USER = "user"
SOURCE_MACHINE = "machine"
SOURCE_EMBEDDED = "embedded"
# ◄ nhãn tiếng Việt của từng nguồn, để `describe()` in ra khi kiểm tra cấu hình
SOURCE_LABELS = {
    SOURCE_ENV: "biến môi trường / tệp .env",
    SOURCE_USER: "kho của người dùng (%APPDATA%, DPAPI)",
    SOURCE_MACHINE: "kho của máy (%PROGRAMDATA%, DPAPI)",
    SOURCE_EMBEDDED: "nhúng trong chương trình (làm rối)",
}

# Tệp module được sinh ra trước khi đóng gói (nằm trong .gitignore)
# ◄ chỉ dùng khi TẠO/XÓA tệp nhúng trên máy lập trình; lúc chạy thì đọc bằng lệnh import (dòng 303)
EMBEDDED_FILE = SRC_DIR / "core" / "_embedded_secrets.py"
# "Mục đích" của DPAPI: chuỗi mã hóa cho kho này không giải mã được bằng mục đích khác
_USER_PURPOSE = "AppSecrets"    # ◄ thành phần "muối" của DPAPI trong `secret_box`: "Quan.AppSecrets.v1"
```

### Dòng 89–99 — `SecretStoreError` và `check_name()`

```python
# ◄ kế thừa `ValueError`: nơi nào bắt `ValueError` thì bắt được cả lỗi này
class SecretStoreError(ValueError):
    """Tên khóa không hợp lệ, hoặc không ghi/đọc được một kho (thông báo hiển thị được cho người dùng)."""


def check_name(name: str) -> str:    # ◄ nhận tên khóa, trả lại chính nó để dùng nối tiếp được
    """Kiểm tra tên khóa; trả lại chính tên đó nếu hợp lệ."""
    # ◄ `fullmatch`: cả chuỗi phải khớp mẫu, không cho phép ký tự thừa (kể cả dấu xuống dòng ở cuối)
    if not isinstance(name, str) or not NAME_PATTERN.fullmatch(name):
        # ◄ tên sai là lỗi của người viết mã hoặc của tệp nguồn: báo ngay thay vì trả "" rồi khó tìm nguyên nhân
        raise SecretStoreError(
            # ◄ `!r` in tên trong dấu nháy nên nhìn thấy cả khoảng trắng thừa
            f"Tên khóa bí mật không hợp lệ: {name!r}. Chỉ dùng chữ IN HOA, số và gạch dưới, "
            "bắt đầu bằng chữ, dài 2-64 ký tự (ví dụ NOTIFICATION_PASSWORD).")
    return name    # ◄ tên hợp lệ
```

### Dòng 102–138 — Nguồn 2: vị trí kho và hàm đọc tệp JSON

```python
# ---------------------------------------------------------------------------
# Nguồn 2: kho của người dùng (%APPDATA%, DPAPI theo tài khoản Windows)
# ---------------------------------------------------------------------------

# ◄ một hàm chứ không phải hằng số: đường dẫn phụ thuộc tài khoản Windows đang chạy, và kiểm thử thay được
def user_store_path() -> Path:
    r"""%APPDATA%\<APP_FOLDER_DATA>\data\secrets.json - riêng từng tài khoản Windows."""
    # ◄ `for_write=True` ép dùng %APPDATA% (và tạo sẵn thư mục), không rơi về tệp mặc định đi kèm chương trình
    return data_path(FILE_PATH["SECRETS"], for_write=True)


# ◄ dùng chung cho kho của người dùng và kho của máy; `strict` phải ghi rõ tên khi gọi
def _read_json_object(path: Path, *, strict: bool = False) -> Dict[str, Any]:
    """
    Đọc một tệp JSON dạng object; không có tệp -> {}.
    Tệp CÓ nhưng hỏng hoặc không đọc được:
      - strict=False (đường ĐỌC khóa): ghi cảnh báo và coi như rỗng, để phần mềm vẫn chạy bằng nguồn khác;
      - strict=True (đường GHI): ném SecretStoreError. Không được lấy "kho rỗng" làm nền rồi ghi đè, vì như
        vậy thêm một khóa sẽ làm mất hết các khóa đang có trong tệp.
    """
    try:
        with open(path, "r", encoding="utf-8-sig") as stream:    # ◄ `utf-8-sig`: bỏ ký tự BOM mà Notepad hay thêm ở đầu tệp
            raw = json.load(stream)
    except FileNotFoundError:    # ◄ chưa có kho là chuyện bình thường, kể cả khi `strict=True`
        return {}
    # ◄ tệp bị khóa/không có quyền (`OSError`) hoặc JSON sai (`ValueError`, gồm cả lỗi giải mã UTF-8)
    except (OSError, ValueError) as exc:
        if strict:    # ◄ nơi gọi sắp ghi đè tệp này
            raise SecretStoreError(    # ◄ dừng trước khi có gì bị ghi; chỉ nêu loại lỗi, không đưa nội dung tệp vào câu báo
                f"Kho khóa bí mật {path} đang có nhưng không đọc được ({type(exc).__name__}). Tệp được giữ "
                "nguyên; hãy sửa hoặc xóa tệp đó rồi làm lại (kho của máy: có thể dùng --replace để thay "
                "toàn bộ).") from exc
        logger.warning("Không đọc được kho khóa bí mật %s: %s", path, exc)    # ◄ log chỉ ghi đường dẫn và lỗi, không ghi nội dung
        return {}    # ◄ kho hỏng coi như trống để việc tìm khóa đi tiếp sang nguồn sau
    if not isinstance(raw, dict):    # ◄ JSON đúng cú pháp nhưng là danh sách, số hoặc chuỗi
        if strict:    # ◄ đường ghi: cũng không được ghi đè
            raise SecretStoreError(    # ◄ câu báo chỉ cách xử lý cho người quản trị
                f"Kho khóa bí mật {path} không đúng định dạng (phải là một JSON object). Tệp được giữ nguyên; "
                "hãy sửa hoặc xóa tệp đó rồi làm lại (kho của máy: có thể dùng --replace để thay toàn bộ).")
        return {}    # ◄ đường đọc: coi như kho trống
    return raw    # ◄ từ điển "tên khóa" -> giá trị còn ở dạng đã mã hóa
```

**Vì sao có hai cách xử lý tệp hỏng.** Khi chỉ đọc, coi kho hỏng là rỗng là hợp lý: phần mềm vẫn chạy nhờ nguồn khác. Khi
ghi thì không được: các hàm ghi đọc hết tệp, sửa rồi ghi đè cả tệp. Nếu tệp có 5 khóa nhưng bị sửa tay sai một dấu phẩy mà
hàm ghi tưởng là kho rỗng, thì thêm một khóa mới sẽ xóa mất cả 5 khóa cũ. `strict=True` dừng lại và giữ nguyên tệp để người
quản trị sửa.

### Dòng 141–150 — `_user_values()`: giải mã kho của người dùng

```python
# ◄ đọc lại kho ở mỗi lần gọi, không lưu đệm: khóa vừa đổi được thấy ngay ở lần gọi kế tiếp
def _user_values() -> Dict[str, str]:
    """Các khóa trong kho của người dùng, đã giải mã (khóa không giải mã được thì bỏ qua)."""
    values: Dict[str, str] = {}    # ◄ kết quả: tên khóa -> giá trị thường, chỉ sống trong bộ nhớ
    for name, stored in _read_json_object(user_store_path()).items():
        if not isinstance(stored, str) or not stored:    # ◄ bỏ qua mục không phải chuỗi hoặc rỗng
            continue
        # ◄ có tiền tố "dpapi:" thì giải mã; viết dạng thường (sửa tay) thì dùng luôn
        plain = unprotect_text(stored, _USER_PURPOSE) if is_protected(stored) else stored
        if plain:    # ◄ giải mã thất bại trả "": bỏ qua khóa đó để tìm ở nguồn sau
            values[name] = plain
    return values
```

**Khi chép kho sang máy khác.** DPAPI từ chối giải mã, `unprotect_text()` ghi cảnh báo và trả `""`, khóa bị bỏ qua. Người
dùng không thấy lỗi "giải mã", chỉ thấy phần mềm lấy khóa từ kho máy hoặc kho nhúng, hoặc báo chưa cấu hình.

### Dòng 153–180 — Nguồn 2: thêm và xóa khóa của người dùng

```python
# ◄ hiện chưa có màn hình nào gọi; chỉ kiểm thử dùng. Để sẵn cho màn hình nhập khóa cá nhân
def set_user_secret(name: str, value: str) -> Path:
    """
    Lưu một khóa vào kho của người dùng hiện tại (mã hóa DPAPI). Dùng khi phần mềm có màn hình
    cho quản trị viên nhập khóa một lần trên máy đó. Trả về đường dẫn tệp đã ghi.
    """
    check_name(name)    # ◄ chặn tên sai trước khi đụng tới tệp
    if not isinstance(value, str) or not value:    # ◄ giá trị trống không phân biệt được với "chưa cấp", nên không cho lưu
        raise SecretStoreError("Giá trị của khóa bí mật không được để trống.")
    path = user_store_path()
    # ◄ giữ các khóa đang có (vẫn ở dạng mã hóa), bỏ các mục không phải chuỗi; kho hỏng thì `strict=True` làm hàm dừng ở đây
    stored = {key: item for key, item in _read_json_object(path, strict=True).items() if isinstance(item, str)}
    protected = protect_text(value, _USER_PURPOSE)    # ◄ mã hóa theo tài khoản Windows, kết quả có tiền tố "dpapi:"
    if not is_protected(protected):    # ◄ không có tiền tố "dpapi:" nghĩa là chưa được mã hóa
        # protect_text() trả lại chuỗi gốc khi Windows không mã hóa được: không lưu khóa ở dạng thường
        # ◄ thà báo lỗi còn hơn để khóa nằm dạng thường trên đĩa mà không ai biết
        raise SecretStoreError("Windows không mã hóa được khóa bí mật (DPAPI lỗi) nên khóa chưa được lưu.")
    stored[name] = protected    # ◄ thêm mới hoặc thay khóa cùng tên
    # ◄ `ensure_ascii=False` giữ chữ Việt; `indent=2` để người đọc tệp dễ nhìn; ghi kiểu nguyên tử
    atomic_write(path, json.dumps(stored, ensure_ascii=False, indent=2).encode("utf-8"))
    return path    # ◄ để màn hình gọi có thể báo "đã lưu vào ..."


# ◄ chỉ xóa ở nguồn 2: sau đó `get_secret()` vẫn có thể tìm thấy khóa ở nguồn khác
def delete_user_secret(name: str) -> bool:
    """Xóa một khóa khỏi kho của người dùng. Trả True nếu trước đó có khóa này."""
    path = user_store_path()
    stored = _read_json_object(path, strict=True)    # ◄ kho hỏng thì báo lỗi, không ghi đè
    if name not in stored:    # ◄ không có gì để xóa thì không ghi lại tệp
        return False
    del stored[name]    # ◄ các khóa còn lại giữ nguyên bản mã
    atomic_write(path, json.dumps(stored, ensure_ascii=False, indent=2).encode("utf-8"))    # ◄ ghi lại cả tệp, trừ khóa vừa xóa
    return True
```

**Kiểu "đọc – sửa – ghi".** Cả hai hàm đọc hết tệp, sửa trong bộ nhớ rồi ghi đè, và không có khóa chống ghi đồng thời.
Nếu tệp đang tồn tại nhưng không đọc được, cả hai ném `SecretStoreError` và tệp được giữ nguyên. Màn hình nào gọi hai hàm
này cần bắt `SecretStoreError` rồi hiện câu báo của nó.

**Vì sao kiểm tra lại sau `protect_text()`.** Hàm đó được viết cho tệp cấu hình: DPAPI lỗi thì nó trả lại chuỗi gốc để
không làm mất cấu hình của người dùng. Với kho khóa bí mật, cách đó sẽ lặng lẽ lưu khóa ở dạng thường, nên ở đây phải xem
kết quả có tiền tố "dpapi:" hay không.

### Dòng 183–214 — Nguồn 3: đọc kho của máy

```python
# ---------------------------------------------------------------------------
# Nguồn 3: kho của máy (%PROGRAMDATA%, DPAPI phạm vi máy, quản trị viên cấp một lần)
# ---------------------------------------------------------------------------

# ◄ cùng thư mục với cấu hình CSDL chung `database.json` của `db_machine_config.py`
def machine_store_path() -> Path:
    r"""%PROGRAMDATA%\<APP_FOLDER_DATA>\secrets.json - dùng chung cho mọi tài khoản Windows trên máy."""
    # ◄ thường là `C:\ProgramData`; vế sau dùng khi biến không tồn tại
    base = os.environ.get("PROGRAMDATA") or r"C:\ProgramData"
    return Path(base) / APP_FOLDER_DATA / FILE_PATH["SECRETS"]    # ◄ ví dụ `C:\ProgramData\DucQuan\secrets.json`


# ◄ chạy được dưới tài khoản thường: thư mục cho Users quyền đọc
def _machine_values() -> Dict[str, str]:
    """
    Các khóa trong kho của máy, đã giải mã (khóa không giải mã được thì bỏ qua và ghi cảnh báo).
    Kho không do quản trị viên tạo ra thì bỏ qua cả tệp: trong C:\\ProgramData người dùng thường tự tạo được
    tệp, nên một tệp do họ đặt sẵn không được phép cấp khóa (ví dụ địa chỉ máy chủ) cho mọi người trên máy.
    """
    path = machine_store_path()
    stored_values = _read_json_object(path)    # ◄ không có tệp hoặc tệp hỏng thì là `{}`
    # ◄ `enforce=True`: kho không đáng tin thì bỏ qua hẳn; kho rỗng thì khỏi xét, tránh cảnh báo thừa
    if not stored_values or not check_machine_file(path, enforce=True, command="--provision-secrets"):
        return {}    # ◄ coi như máy không có kho; `_lookup()` đi tiếp sang nguồn 4
    values: Dict[str, str] = {}
    for name, stored in stored_values.items():
        if not isinstance(stored, str) or not stored:
            continue
        if not stored.startswith(MACHINE_PREFIX):    # ◄ không có tiền tố "dpapi-machine:" tức là chưa mã hóa
            # ◄ chấp nhận để IT sửa nhanh bằng tay, đổi lại khóa nằm dạng thường trên đĩa
            values[name] = stored       # Quản trị viên sửa tay, ghi dạng thường: vẫn dùng được
            continue
        try:
            values[name] = unprotect_machine_text(stored)    # ◄ DPAPI phạm vi máy: tài khoản nào trên máy này cũng giải mã được
        except MachineConfigError:    # ◄ tệp chép từ máy khác, hoặc bị sửa hỏng
            # ◄ chỉ ghi TÊN khóa; các khóa còn lại vẫn dùng được
            logger.warning("Không giải mã được khóa %s trong kho của máy (tệp chép từ máy khác?)", name)
    return values
```

**Vì sao phải biết ai tạo ra tệp.** Windows mặc định cho mọi tài khoản tạo tệp và thư mục mới trong `C:\ProgramData`. Một
người dùng thường có thể tự tạo `secrets.json` trước khi quản trị viên cấp khóa, ghi vào đó địa chỉ máy chủ của họ. Giá trị
dạng thường vẫn được chấp nhận, và kho của máy thắng kho nhúng, nên phần mềm của mọi người khác trên máy sẽ gửi tài khoản
dịch vụ tới máy chủ đó. `check_machine_file()` chặn việc này bằng **chủ sở hữu** của tệp: tệp do ai tạo thì mang tên người
đó, và người dùng thường không tự đổi được thành Administrators. Xem thêm
[mục 8.4 của `HUONG_DAN_KHOA_BI_MAT.md`](../HUONG_DAN_KHOA_BI_MAT.md#84-phần-mềm-chỉ-tin-tệp-do-quản-trị-viên-tạo-ra).

**Khác với `database.json`.** Tệp đó mặc định chỉ bị cảnh báo rồi vẫn dùng, để không làm gián đoạn các máy đã cấp bằng bản
cũ. Kho khóa là tính năng mới, không có máy cũ nào phải giữ tương thích, nên bị chặn hẳn ngay từ đầu.

Khóa dạng thường do quản trị viên sửa tay **trong tệp do lệnh cấp tạo ra** vẫn dùng được, miễn là chủ sở hữu của tệp vẫn là
Administrators hoặc SYSTEM.

### Dòng 217–256 — `write_machine_secrets()`: ghi kho của máy

```python
# ◄ dấu `*`: các tham số sau nó phải gọi bằng tên, tránh nhầm hai cờ True/False. `secret_cli.py` gọi hàm này
def write_machine_secrets(values: Mapping[str, str], *, replace: bool = False,
                          # ◄ `path` và `restrict_access` để kiểm thử ghi vào thư mục tạm, không cần quyền quản trị
                          path: Optional[Path] = None, restrict_access: bool = True) -> Path:
    """
    Ghi các khóa vào kho của MÁY (cần chạy bằng quyền Administrator). Giá trị được mã hóa DPAPI phạm vi
    máy: mọi tài khoản Windows trên máy này dùng được, chép tệp sang máy khác thì không giải mã được.
    replace=False: giữ các khóa đang có, chỉ thêm/ghi đè các khóa trong `values`. Kho đang có mà không do
    quản trị viên tạo ra thì KHÔNG được giữ lại (xem _machine_values).
    restrict_access=False chỉ dùng trong kiểm thử: không đổi quyền, không đổi chủ sở hữu của thư mục tạm.
    """
    path = Path(path) if path else machine_store_path()    # ◄ không chỉ định thì ghi vào %PROGRAMDATA%
    stored: Dict[str, Any] = {}    # ◄ `replace=True` hoặc chưa có kho: bắt đầu từ kho trống, nên tệp hỏng cũng thay được
    if not replace and os.path.lexists(path):    # ◄ cần giữ khóa cũ và đang có tệp (`lexists` tính cả liên kết hỏng)
        if is_trusted_file(path):    # ◄ kho do quản trị viên cấp trước đây: gộp được
            # ◄ `strict=True`: kho đang có mà không đọc được thì dừng, không ghi đè
            stored = {key: item for key, item in _read_json_object(path, strict=True).items()
                      if isinstance(item, str)}
        else:
            # Tệp đang có do người dùng thường đặt sẵn: không gộp các khóa của họ vào kho do quản trị viên ghi
            # ◄ chỉ báo rồi đi tiếp: `stored` vẫn trống
            _print(f"CẢNH BÁO: {path} đang có nhưng không do quản trị viên tạo ra. "
                   "Các khóa trong tệp đó bị bỏ, kho được ghi mới hoàn toàn.")
    # ◄ kiểm tra và mã hóa HẾT trong bộ nhớ trước: một khóa sai thì chưa có gì bị ghi
    for name, value in values.items():
        check_name(name)
        if not isinstance(value, str) or not value:
            raise SecretStoreError(f"Giá trị của khóa {name} không được để trống.")    # ◄ báo đúng khóa nào đang trống
        try:    # ◄ DPAPI là dịch vụ của Windows nên có thể thất bại
            stored[name] = protect_machine_text(value)    # ◄ kết quả dạng "dpapi-machine:<base64>"
        # ◄ `StoreError` không phải `SecretStoreError`: phải đổi loại thì `secret_cli.py` mới bắt được
        except (StoreError, OSError) as exc:
            # ◄ nêu tên khóa, không nêu giá trị; không đổi loại lỗi thì quản trị viên chỉ thấy traceback
            raise SecretStoreError(f"Windows không mã hóa được khóa {name} (DPAPI phạm vi máy): {exc}") from exc
    try:
        if restrict_access:
            # Khóa thư mục TRƯỚC khi ghi: người dùng thường chỉ đọc được, không sửa/thay được tệp
            prepare_machine_folder(path.parent)    # ◄ thư mục do người dùng thường tạo sẵn bị đổi tên và thay bằng thư mục mới
        else:
            path.parent.mkdir(parents=True, exist_ok=True)    # ◄ kiểm thử: chỉ cần có thư mục
        # ◄ tệp tạm sinh ra trong thư mục đã khóa nên kế thừa luôn quyền đúng
        atomic_write(path, json.dumps(stored, ensure_ascii=False, indent=2).encode("utf-8"))
        if restrict_access:
            # ◄ quyền thì kế thừa từ thư mục, chủ sở hữu thì không, nên phải đặt riêng sau khi ghi
            set_admin_owner(path)       # dấu hiệu "do quản trị viên tạo ra" mà _machine_values() kiểm tra
    # ◄ thiếu quyền ghi (`OSError`), không chuẩn bị được thư mục hoặc `icacls` thất bại (`MachineConfigError`)
    except (OSError, MachineConfigError) as exc:
        # ◄ `from exc` giữ lỗi gốc để tra trong log; câu thông báo gợi ý nguyên nhân thường gặp nhất
        raise SecretStoreError(
            f"Không ghi được kho khóa của máy {path}: {exc}. Hãy chạy bằng quyền Administrator.") from exc
    return path    # ◄ đường dẫn để lệnh in ra màn hình
```

**Vì sao phải khóa thư mục.** Mặc định Windows cho người dùng thường tạo thư mục và tệp trong `C:\ProgramData`, và người
tạo là chủ sở hữu. Không siết quyền thì sau khi cấp, họ vẫn thêm được tệp vào thư mục này. DPAPI phạm vi máy chỉ chống chép
tệp sang máy khác, không chống được việc đó.

**Vì sao không gộp kho đang có mà không đáng tin.** Giả sử một người dùng đặt sẵn `secrets.json` chứa địa chỉ máy chủ của họ,
rồi quản trị viên cấp thêm một khóa khác. Nếu gộp, tệp ghi ra là của Administrators và chứa cả địa chỉ giả: chính lệnh cấp
đã hợp thức hóa nó. Vì vậy các khóa cũ bị bỏ và lệnh in `CẢNH BÁO`. Hệ quả: tệp nguồn phải có đủ mọi khóa cần dùng khi gặp
cảnh báo này.

**Thứ tự bắt buộc.** `prepare_machine_folder()` → ghi → `set_admin_owner()`. Bước cuối thất bại thì hàm báo lỗi dù tệp đã nằm
trên đĩa; sửa nguyên nhân rồi chạy lại lệnh cấp.

### Dòng 259–289 — `remove_machine_secrets()`: xóa khóa hoặc cả kho

```python
# ◄ `names=None` nghĩa là "xóa hết", khác với danh sách rỗng (không xóa gì)
def remove_machine_secrets(names: Optional[Iterable[str]] = None, *, path: Optional[Path] = None,
                           # ◄ False chỉ dùng trong kiểm thử: không đổi chủ sở hữu của tệp tạm
                           restrict_access: bool = True) -> int:
    """Xóa các khóa `names` khỏi kho của máy (None = xóa cả tệp). Trả về số khóa đã xóa."""
    path = Path(path) if path else machine_store_path()
    if names is None:    # ◄ trường hợp xóa cả tệp: luôn được phép, dù tệp do ai tạo
        # ◄ không dùng `strict`: đây là cách bỏ một kho đã hỏng
        stored = _read_json_object(path)        # tệp hỏng vẫn xóa được: chỉ đọc để đếm số khóa
        try:
            path.unlink()    # ◄ `unlink` = xóa tệp
        except FileNotFoundError:    # ◄ không có tệp: đã xóa 0 khóa, không phải lỗi
            return 0
        except OSError as exc:    # ◄ thường gặp nhất là thiếu quyền quản trị
            raise SecretStoreError(f"Không xóa được {path}: {exc}. Hãy chạy bằng quyền Administrator.") from exc
        return len(stored)    # ◄ số khóa đọc được trước khi xóa; tệp hỏng thì là 0 dù tệp vừa bị xóa thật
    if os.path.lexists(path) and not is_trusted_file(path):    # ◄ có tệp nhưng không do quản trị viên tạo ra
        # Xóa vài khóa nghĩa là GHI LẠI tệp bằng quyền quản trị viên: các khóa còn lại do người khác đặt sẵn
        # sẽ thành "do quản trị viên tạo ra". Vì vậy không sửa tệp này, chỉ cho xóa cả tệp
        # ◄ dừng trước khi ghi gì; câu báo chỉ luôn cách làm đúng
        raise SecretStoreError(
            f"Kho khóa của máy {path} không do quản trị viên tạo ra nên không sửa từng khóa được. "
            "Hãy xóa cả kho (--remove-machine-secrets, không nêu tên khóa) rồi cấp lại bằng --provision-secrets.")
    # ◄ xóa theo tên phải ghi lại phần còn lại, nên cần đọc được cả kho
    stored = _read_json_object(path, strict=True)   # tệp hỏng: báo lỗi, không ghi đè bằng kho rỗng
    removed = [name for name in names if name in stored]    # ◄ chỉ lấy những tên có trong kho; tên lạ bị bỏ qua êm
    if removed:    # ◄ không có gì để xóa thì không ghi lại tệp
        for name in removed:
            del stored[name]
        try:
            # ◄ ghi lại phần còn lại; nếu xóa hết từng tên thì tệp còn `{}`
            atomic_write(path, json.dumps(stored, ensure_ascii=False, indent=2).encode("utf-8"))
            if restrict_access:
                # ◄ thiếu bước này, `_machine_values()` có thể bỏ qua cả kho sau khi chỉ xóa một khóa
                set_admin_owner(path)   # tệp vừa ghi lại là tệp mới: đặt lại chủ sở hữu như lúc cấp
        except (OSError, MachineConfigError) as exc:    # ◄ thiếu quyền ghi, hoặc `icacls` không đặt được chủ sở hữu
            raise SecretStoreError(f"Không ghi được {path}: {exc}. Hãy chạy bằng quyền Administrator.") from exc
    return len(removed)    # ◄ `secret_cli.py` in con số này
```

**Vì sao từ chối xóa từng khóa trên kho không đáng tin.** Xóa một khóa thật ra là ghi lại cả tệp với các khóa còn lại. Lệnh
chạy bằng quyền quản trị, nên các khóa do người khác đặt sẵn sẽ nằm trong một tệp "của quản trị viên" và được phần mềm tin.
Xóa cả kho thì không để lại gì, nên luôn được phép.

### Dòng 292–325 — Nguồn 4: đọc khóa nhúng trong exe

```python
# ---------------------------------------------------------------------------
# Nguồn 4: kho nhúng trong exe (làm rối)
# ---------------------------------------------------------------------------

def _embedded_module():    # ◄ tách thành hàm riêng để kiểm thử thay bằng module giả
    """
    Module core/_embedded_secrets.py nếu có, ngược lại None.
    Phải viết lệnh import trực tiếp (không dùng importlib với chuỗi) để PyInstaller nhìn thấy và
    đóng gói module này vào exe.
    """
    try:
        # ◄ PyInstaller quét mã để tìm câu lệnh import; thấy dòng này nó mới đưa tệp nhúng vào exe
        from core import _embedded_secrets  # pylint: disable=import-outside-toplevel,no-name-in-module
    except ImportError:    # ◄ chưa nhúng gì: tình trạng bình thường của máy lập trình
        return None
    return _embedded_secrets


def _embedded_values() -> Dict[str, str]:    # ◄ gọi từ `_lookup()`, chỉ khi ba nguồn trước đều không có
    """Các khóa nhúng trong chương trình (giải mã trong bộ nhớ). Không có hoặc hỏng -> {}."""
    module = _embedded_module()
    if module is None:    # ◄ không có module thì coi như kho rỗng
        return {}
    try:
        # ◄ `KEY` lưu dạng hex nên đổi về byte; `unseal` kiểm tra mã xác thực rồi mới giải mã
        values = unseal(module.BLOB, bytes.fromhex(module.KEY))
    # ◄ thiếu `BLOB`/`KEY`, hex sai, hoặc bản mã bị sửa
    except (AttributeError, ValueError) as exc:     # EmbeddedConfigError là một ValueError
        # ◄ mức `error` vì exe phát hành mà hỏng chỗ này là lỗi đóng gói
        logger.error("Kho khóa nhúng trong chương trình bị hỏng: %s", exc)
        return {}    # ◄ vẫn cho phần mềm chạy tiếp, chỉ thiếu khóa
    # ◄ loại các mục lạ, chỉ giữ chuỗi khác rỗng
    return {name: value for name, value in values.items() if isinstance(value, str) and value}


def embedded_names() -> List[str]:    # ◄ `tools/embed_secrets.py` dùng để liệt kê
    """Tên các khóa đang nhúng (không giải mã, không lộ giá trị)."""
    module = _embedded_module()
    # ◄ chỉ đọc hằng `NAMES`; `getattr(..., ())` để tệp nhúng thiếu hằng này không gây lỗi
    return sorted(str(name) for name in getattr(module, "NAMES", ())) if module is not None else []
```

### Dòng 328–360 — Sinh tệp nhúng trước khi đóng gói

```python
# ◄ khuôn của tệp Python sẽ sinh ra; các chỗ `{...}` được `format()` điền ở dòng 357. Chỉ có tên khóa, không có giá trị thường
_TEMPLATE = '''"""
TỆP SINH TỰ ĐỘNG bởi tools/embed_secrets.py   ({created})
Chứa các khóa bí mật đã mã hóa để nhúng vào exe. KHÔNG sửa tay.
KHÔNG đưa lên git (đã có trong .gitignore). Xóa: đặt ACTION = "remove" trong tools/embed_secrets.py rồi chạy tệp đó
"""
KEY = "{key}"
BLOB = "{blob}"
NAMES = {names}
'''


# ◄ `tools/embed_secrets.py` gọi; `target` để kiểm thử ghi vào thư mục tạm
def create_embedded_secrets(values: Mapping[str, str], *, target: Optional[Path] = None) -> Path:
    """
    Mã hóa các khóa bằng một khóa ngẫu nhiên mới rồi ghi module nhúng (chạy trên máy lập trình,
    TRƯỚC khi đóng gói exe). Ghi đè tệp cũ: `values` phải là TOÀN BỘ các khóa muốn nhúng.
    """
    target = Path(target) if target else EMBEDDED_FILE    # ◄ mặc định `src/core/_embedded_secrets.py`
    payload: Dict[str, str] = {}    # ◄ bản sao đã kiểm tra, là thứ sẽ được mã hóa
    for name, value in values.items():
        check_name(name)    # ◄ tên sai bị chặn ở máy lập trình, không đợi tới máy người dùng
        if not isinstance(value, str) or not value:    # ◄ giá trị trống thì dừng, chưa ghi gì
            raise SecretStoreError(f"Giá trị của khóa {name} không được để trống.")
        payload[name] = value
    if not payload:    # ◄ tránh sinh một tệp nhúng rỗng vô nghĩa
        raise SecretStoreError("Chưa có khóa nào để nhúng.")
    key = secrets.token_bytes(32)    # ◄ 32 byte ngẫu nhiên, mỗi lần tạo là một khóa mới
    blob = seal(payload, key)    # ◄ chuỗi base64 gồm nonce, bản mã và mã xác thực
    # ◄ phát hiện lỗi ngay lúc tạo thay vì sau khi đã phát hành
    if unseal(blob, key) != payload:        # Tự kiểm: giải mã lại phải ra đúng những gì vừa mã hóa
        raise SecretStoreError("Mã hóa kho khóa nhúng không khớp khi kiểm tra lại; chưa ghi tệp nào.")
    # ◄ điền thời điểm tạo và khóa (dạng hex) vào khuôn
    text = _TEMPLATE.format(created=datetime.now().strftime("%Y-%m-%d %H:%M"), key=key.hex(),
                            # ◄ `repr` của tuple là mã Python hợp lệ, ví dụ `('A_KEY', 'B_KEY')`
                            blob=blob, names=repr(tuple(sorted(payload))))
    # ◄ UTF-8, xuống dòng kiểu Windows; ghi đè hẳn tệp cũ nên `values` phải đủ mọi khóa
    target.write_text(text, encoding="utf-8", newline="\r\n")
    return target
```

**Vì sao chỉ là "làm rối".** `KEY` và `BLOB` nằm cạnh nhau trong cùng một tệp. Ai giải nén được exe và đọc được module
này đều gọi `unseal()` như phần mềm. Khi phát hành, `update_app/tools/audit.py` nhận ra tên module
`core._embedded_secrets` và in cảnh báo để người phát hành biết exe đang mang khóa.

### Dòng 363–370 — `remove_embedded_secrets()`

```python
def remove_embedded_secrets(target: Optional[Path] = None) -> bool:    # ◄ `tools/embed_secrets.py` gọi khi `ACTION = "remove"`
    """Xóa module nhúng. Trả True nếu có tệp để xóa."""
    target = Path(target) if target else EMBEDDED_FILE
    try:
        target.unlink()    # ◄ xóa thẳng, không kiểm tra tồn tại trước
        return True
    except FileNotFoundError:    # ◄ không có tệp: báo False để công cụ in câu phù hợp
        return False
```

### Dòng 373–392 — `_lookup()`: tìm lần lượt bốn nguồn

```python
# ---------------------------------------------------------------------------
# Đọc khóa (dùng trong phần mềm)
# ---------------------------------------------------------------------------

# ◄ trả cả giá trị lẫn tên nguồn, để `get_secret()` và `secret_source()` dùng chung một thứ tự tìm
def _lookup(name: str, include_env: bool = True) -> Tuple[str, str]:
    """(giá trị, nguồn) của khóa `name`; không nguồn nào có -> ("", ""). include_env=False: bỏ qua nguồn 1."""
    check_name(name)    # ◄ tên sai ném `SecretStoreError`, không âm thầm trả ""
    # ◄ nguồn 1; `env_secret` trả None khi không có hoặc không giải mã được, cả hai đều đi tiếp
    value = env_secret(name) if include_env else ""
    if value:
        return value, SOURCE_ENV
    # ◄ ba cặp (tên nguồn, hàm đọc kho) theo đúng thứ tự ưu tiên; hàm chỉ chạy khi vòng lặp tới lượt nó
    for source, loader in ((SOURCE_USER, _user_values), (SOURCE_MACHINE, _machine_values),
                           (SOURCE_EMBEDDED, _embedded_values)):
        try:
            value = loader().get(name, "")    # ◄ đọc và giải mã cả kho rồi lấy một khóa
        # ◄ ví dụ không tạo được thư mục %APPDATA% (`EmbeddedConfigError` vốn đã là `ValueError`)
        except (OSError, ValueError, EmbeddedConfigError) as exc:
            # ◄ một nguồn trục trặc không được làm hỏng việc tìm ở nguồn khác
            logger.warning("Bỏ qua nguồn khóa bí mật '%s': %s", source, exc)
            continue
        if value:    # ◄ giá trị rỗng coi như chưa có
            return value, source    # ◄ dừng ở nguồn đầu tiên có giá trị
    return "", ""    # ◄ không nguồn nào có
```

**Chi phí.** Không có bộ nhớ đệm: mỗi lần gọi đọc lại tệp và giải mã lại. Với vài lần gọi lúc khởi tạo dịch vụ thì không
đáng kể; đừng gọi `get_secret()` trong vòng lặp dày, hãy lấy một lần rồi giữ trong biến.

### Dòng 395–421 — Các hàm công khai

```python
def get_secret(name: str, default: str = "", *, include_env: bool = True) -> str:    # ◄ hàm mà gần như mọi nơi trong dự án dùng
    """
    Giá trị của khóa bí mật `name` theo thứ tự ưu tiên: .env -> kho người dùng -> kho của máy -> kho nhúng.
    Không nguồn nào có thì trả `default`. Giá trị chỉ nằm trong bộ nhớ: đừng ghi nó vào log hay tệp.
    include_env=False: chỉ tìm trong ba kho (dùng khi nơi gọi đã tự đọc biến môi trường, ví dụ email_service).
    """
    value, _source = _lookup(name, include_env)    # ◄ `_source`: dấu gạch dưới báo rằng cố ý không dùng tới
    return value or default    # ◄ không tìm thấy thì trả giá trị mặc định do nơi gọi chọn


# ◄ hiện chỉ kiểm thử dùng; tiện khi muốn ẩn một nút nếu chưa có khóa
def has_secret(name: str) -> bool:
    """Khóa `name` đã được cấp ở một nguồn nào đó chưa."""
    return bool(_lookup(name)[0])    # ◄ phần tử [0] là giá trị; đổi sang True/False để không lộ nó


def secret_source(name: str) -> str:    # ◄ cho biết khóa đang tới từ đâu
    """Nguồn đang cung cấp khóa `name`: "env", "user", "machine", "embedded" hoặc "" (chưa cấp)."""
    return _lookup(name)[1]    # ◄ phần tử [1] là tên nguồn


# ◄ `python -m services.notification_service` và `tools/embed_secrets.py` (ACTION = "show") gọi để in bảng kiểm tra
def describe(names: Iterable[str]) -> List[Tuple[str, str]]:
    """[(tên khóa, mô tả nguồn)] để in ra khi kiểm tra cấu hình. KHÔNG bao giờ trả giá trị của khóa."""
    result = []
    for name in names:
        source = secret_source(name)    # ◄ mỗi tên được tìm một lượt đầy đủ
        # ◄ đổi mã nguồn sang nhãn tiếng Việt; "" không có nhãn nên thành "CHƯA ĐƯỢC CẤP"
        result.append((name, SOURCE_LABELS.get(source, "CHƯA ĐƯỢC CẤP")))
    return result
```


Ví dụ dùng khóa ở một dịch vụ mới:

```python
from services.secret_store import get_secret

api_key = get_secret("SMS_API_KEY")
if not api_key:
    raise RuntimeError("Chưa cấp SMS_API_KEY (xem docs/HUONG_DAN_KHOA_BI_MAT.md)")
```

**Tóm tắt luồng chạy**

- Dịch vụ gọi `get_secret("TEN_KHOA")` → `_lookup()` kiểm tra tên.
- `env_secret()` xem biến môi trường và `.env`; có giá trị thì dừng ở đây.
- Không có: đọc `%APPDATA%\DucQuan\data\secrets.json`, giải mã DPAPI theo tài khoản.
- Không có: đọc `%PROGRAMDATA%\DucQuan\secrets.json`, kiểm tra tệp do quản trị viên tạo ra (không phải thì bỏ qua cả tệp),
  giải mã DPAPI theo máy.
- Không có: import `core._embedded_secrets`, kiểm tra và giải mã bằng `unseal()`.
- Vẫn không có: trả `default` (mặc định `""`); nơi gọi tự quyết định báo lỗi hay tắt tính năng.

**Lưu ý khi sửa tệp này**

- Đừng đổi `from core import _embedded_secrets` (dòng 303) sang `importlib` với tên dạng chuỗi: PyInstaller sẽ không đưa
  tệp nhúng vào exe, và lỗi chỉ lộ ra trên máy người dùng.
- Đổi `_USER_PURPOSE` thì mọi khóa người dùng đã lưu không giải mã được nữa.
- Hàm mới có ghi lại kho phải đọc bằng `_read_json_object(..., strict=True)`; thiếu `strict` thì một tệp hỏng bị ghi đè và
  mọi khóa cũ mất.
- Hàm mới có ghi kho của máy phải kiểm tra `is_trusted_file()` trước khi giữ lại khóa cũ, và gọi `set_admin_owner()` sau khi
  ghi. Thiếu bước đầu thì khóa cài sẵn được hợp thức hóa; thiếu bước sau thì phần mềm có thể bỏ qua kho vừa ghi.
- Không đưa giá trị khóa vào log hay thông báo lỗi; chỉ dùng tên khóa.
- Thêm khóa mới không cần sửa tệp này.

---

## `src/services/secret_cli.py`

**Vai trò.** Tệp xử lý ba lệnh quản trị kho khóa của máy, chạy bằng chính exe đã phát hành. `src/main.py` (dòng 1188–1190)
gọi `wants_cli()` trước khi mở giao diện; nếu đúng là lệnh quản trị thì gọi `run_cli()` rồi thoát với mã trả về. Việc
đọc/ghi thật nằm ở `src/services/secret_store.py`; các hàm về cửa sổ dòng lệnh, quyền quản trị và kiểm tra chủ sở
hữu tệp mượn từ `src/services/db_machine_config.py`. Cách dùng cho người quản trị: mục 8.1 của
[`HUONG_DAN_KHOA_BI_MAT.md`](../HUONG_DAN_KHOA_BI_MAT.md).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, hằng số | 1–48 | Cú pháp lệnh; tên các cờ; mã thoát khi thiếu quyền |
| `wants_cli()` | 51–53 | Dòng lệnh có phải lệnh quản trị kho khóa không |
| `read_source_file()` | 56–71 | Đọc và kiểm tra tệp JSON nguồn |
| `stored_names()` | 74–81 | Liệt kê tên khóa trong kho, không giải mã |
| `run_cli()` | 84–155 | Phân tích tham số và thực hiện lệnh |

### Dòng 1–27 — Docstring: ba lệnh và tệp nguồn

```python
# ◄ chuỗi thô vì có đường dẫn `D:\...`; các giá trị trong ví dụ chỉ là mẫu
r"""
Lệnh quản trị KHO KHÓA BÍ MẬT CỦA MÁY (nguồn 3 của services/secret_store.py), chạy bằng chính tệp exe:

    DucQuan.exe --provision-secrets D:\secrets_provision.json --delete-source     (cần Run as administrator)
    DucQuan.exe --show-machine-secrets                                            (ai cũng chạy được)
    DucQuan.exe --remove-machine-secrets                                          (cần Run as administrator)
    (chạy mã nguồn:  python src\main.py --provision-secrets D:\secrets_provision.json)

Vì sao ở đây vẫn dùng tham số dòng lệnh: lệnh này chạy trên MÁY NGƯỜI DÙNG, nơi chỉ có tệp exe, không có mã
nguồn để sửa thông số. Các công cụ chạy trên máy lập trình (thư mục tools/) thì sửa thông số ngay trong tệp.

Tệp nguồn (chỉ quản trị viên giữ) là một JSON object "tên khóa" -> "giá trị", ví dụ:

    { "PASSWORD_EMAIL_SENDER": "abcd efgh ijkl mnop", "NOTIFICATION_PASSWORD": "..." }

Lệnh --provision-secrets đọc tệp đó rồi ghi %PROGRAMDATA%\<APP_FOLDER_DATA>\secrets.json, trong đó mỗi giá trị
được mã hóa bằng Windows DPAPI phạm vi MÁY: mọi tài khoản Windows trên máy này dùng được, chép tệp sang máy
khác thì không giải mã được; thư mục chỉ cho Administrators/SYSTEM ghi, người dùng thường chỉ đọc.
Mặc định lệnh GIỮ các khóa đang có và chỉ thêm/ghi đè các khóa trong tệp nguồn; thêm --replace để thay toàn bộ.

Phần mềm chỉ dùng kho của máy khi tệp và thư mục chứa nó do quản trị viên tạo ra (chủ sở hữu là nhóm
Administrators hoặc SYSTEM). Kho do một người dùng thường tự đặt sẵn trong C:\ProgramData bị bỏ qua, và
--show-machine-secrets in cảnh báo khi gặp kho như vậy.

Giới hạn giống mọi cách "giấu trên máy người dùng": chương trình khác chạy trên chính máy đó vẫn giải mã
được (DPAPI phạm vi máy). Chỉ cấp những khóa có quyền tối thiểu. Xem docs/HUONG_DAN_KHOA_BI_MAT.md.
"""
```

Đoạn dòng 21–23 là quy tắc mà `_machine_values()` của `secret_store.py` thực hiện khi phần mềm đọc kho. Lý do và cách xử lý
từng tình huống: [mục 8.4 của `HUONG_DAN_KHOA_BI_MAT.md`](../HUONG_DAN_KHOA_BI_MAT.md#84-phần-mềm-chỉ-tin-tệp-do-quản-trị-viên-tạo-ra).

### Dòng 28–48 — Import và hằng số

```python
from __future__ import annotations    # ◄ giữ chú thích kiểu ở dạng chuỗi

import argparse    # ◄ bộ phân tích tham số dòng lệnh của thư viện chuẩn, tự sinh phần `--help`
import json    # ◄ đọc tệp nguồn và kho
import os    # ◄ chỉ dùng `os.path.lexists()` ở lệnh xem
from pathlib import Path
from typing import Dict, Sequence

# ◄ gắn vào cửa sổ dòng lệnh, kiểm tra quyền quản trị, in ra màn hình kèm ghi log, kiểm tra kho có do quản trị viên tạo không
from services.db_machine_config import _attach_console, _is_admin, _print, is_trusted_file
from services.secret_store import (
    SecretStoreError,    # ◄ lỗi có sẵn câu thông báo, chỉ việc in ra
    check_name,    # ◄ kiểm tra tên khóa trong tệp nguồn
    machine_store_path,    # ◄ `%PROGRAMDATA%\DucQuan\secrets.json`
    remove_machine_secrets,    # ◄ xóa vài khóa hoặc cả kho
    write_machine_secrets,    # ◄ mã hóa và ghi kho
)
from utils.constants import APP_NAME_SYSTEM    # ◄ "DucQuan": hiện ở đầu phần hướng dẫn cú pháp

# ◄ có một trong các cờ này thì exe chạy như lệnh, không mở giao diện
CLI_FLAGS = ("--provision-secrets", "--show-machine-secrets", "--remove-machine-secrets")
# Mã thoát khi thiếu quyền Administrator (trùng mã ERROR_ACCESS_DENIED của Windows, giống --provision-db)
EXIT_NEEDS_ADMIN = 5    # ◄ để kịch bản triển khai phân biệt "thiếu quyền" với lỗi khác
```

### Dòng 51–53 — `wants_cli()`

```python
def wants_cli(argv: Sequence[str]) -> bool:    # ◄ `argv` là các tham số sau tên chương trình
    """main.py gọi hàm này để biết có phải đang chạy lệnh quản trị kho khóa (không mở giao diện)."""
    # ◄ cắt ở dấu `=` để nhận cả hai cách viết `--provision-secrets tệp` và `--provision-secrets=tệp`
    return any(argument.split("=", 1)[0] in CLI_FLAGS for argument in argv)
```

### Dòng 56–81 — Đọc tệp nguồn và liệt kê tên khóa

```python
def read_source_file(source: Path) -> Dict[str, str]:    # ◄ chỉ dùng cho lệnh cấp khóa
    """Đọc + kiểm tra tệp nguồn: JSON object tên khóa -> giá trị (chuỗi khác rỗng). Sai -> SecretStoreError."""
    try:
        with open(source, "r", encoding="utf-8-sig") as stream:    # ◄ `utf-8-sig`: tệp do Notepad lưu kèm BOM vẫn đọc được
            raw = json.load(stream)
    # ◄ không có tệp, không có quyền, JSON sai cú pháp hoặc sai bảng mã
    except (OSError, ValueError) as exc:
        # ◄ đổi sang loại lỗi mà `run_cli()` bắt để in gọn
        raise SecretStoreError(f"Không đọc được tệp nguồn {source}: {exc}") from exc
    if not isinstance(raw, dict) or not raw:    # ◄ danh sách, số, hoặc `{}` đều không dùng được
        raise SecretStoreError(f"Tệp nguồn {source} phải chứa một JSON object \"TÊN_KHÓA\": \"giá trị\".")
    values: Dict[str, str] = {}    # ◄ chỉ chứa các mục đã qua kiểm tra
    for name, value in raw.items():
        check_name(name)    # ◄ tên sai thì dừng cả lệnh, không cấp nửa vời
        if not isinstance(value, str) or not value:    # ◄ số hay `true` cũng bị từ chối: khóa phải viết trong dấu nháy
            # ◄ nêu tên khóa sai, không nêu giá trị
            raise SecretStoreError(f"Giá trị của khóa {name} trong tệp nguồn phải là chuỗi khác rỗng.")
        values[name] = value
    return values


def stored_names(path: Path) -> list:    # ◄ dùng cho `--show-machine-secrets`
    """Tên các khóa đang có trong kho của máy (không giải mã, không lộ giá trị)."""
    try:
        with open(path, "r", encoding="utf-8-sig") as stream:
            raw = json.load(stream)
    except (OSError, ValueError):    # ◄ không có kho hoặc kho hỏng: coi như trống
        return []
    # ◄ tên khóa không được mã hóa nên người dùng thường cũng xem được
    return sorted(str(name) for name in raw) if isinstance(raw, dict) else []
```


Kho hỏng và kho chưa có cho cùng kết quả "chưa có kho" ở lệnh xem, vì `stored_names()` nuốt cả hai loại lỗi và không ghi
log. Muốn phân biệt, hãy chạy lệnh cấp khóa: kho hỏng thì lệnh đó báo lỗi rõ ràng và không ghi gì, trừ khi có `--replace`
hoặc kho đó không do quản trị viên tạo ra (khi ấy nó bị thay bằng kho mới, kèm cảnh báo).

### Dòng 84–103 — `run_cli()`: khai báo và phân tích tham số

```python
def run_cli(argv: Sequence[str]) -> int:    # ◄ trả mã thoát cho `main.py` đưa vào `sys.exit()`
    """Xử lý --provision-secrets / --show-machine-secrets / --remove-machine-secrets. Trả về mã thoát."""
    # ◄ exe không có cửa sổ dòng lệnh riêng; hàm này gắn vào cmd/PowerShell đã gọi nó để `print` hiện ra
    _attach_console()
    parser = argparse.ArgumentParser(    # ◄ bộ phân tích tham số
        prog=APP_NAME_SYSTEM, description="Kho khóa bí mật dùng chung cho mọi người dùng trên máy")
    # ◄ bắt buộc có đúng một trong ba lệnh, không cho dùng hai lệnh cùng lúc
    group = parser.add_mutually_exclusive_group(required=True)
    # ◄ nhận một giá trị là đường dẫn tệp; `metavar` chỉ là tên hiện trong phần trợ giúp
    group.add_argument("--provision-secrets", metavar="TEP_NGUON",
                       help="tệp JSON \"TÊN_KHÓA\": \"giá trị\" cần cấp cho máy này")
    # ◄ `store_true`: chỉ cần có mặt là True, không kèm giá trị
    group.add_argument("--show-machine-secrets", action="store_true",
                       help="xem TÊN các khóa đang có trong kho của máy (không hiện giá trị)")
    # ◄ `nargs="*"`: không, một hoặc nhiều tên. Không gõ cờ này thì là None, gõ mà không kèm tên thì là `[]`
    group.add_argument("--remove-machine-secrets", nargs="*", metavar="TEN_KHOA",
                       help="xóa các khóa nêu tên; không nêu tên nào thì xóa cả kho của máy")
    parser.add_argument("--replace", action="store_true",    # ◄ chỉ có tác dụng với `--provision-secrets`
                        help="thay toàn bộ kho bằng tệp nguồn (mặc định: giữ khóa cũ, chỉ thêm/ghi đè)")
    parser.add_argument("--delete-source", action="store_true",    # ◄ chỉ có tác dụng với `--provision-secrets`
                        help="xóa tệp nguồn sau khi cấp thành công")
    try:
        args = parser.parse_args(list(argv))    # ◄ `parse_args` tự in lỗi cú pháp hoặc phần `--help`
    # ◄ sau khi in, `argparse` gọi `sys.exit()`; bắt lại để hàm luôn TRẢ mã thoát (0 với `--help`, 2 khi sai cú pháp)
    except SystemExit as exc:
        return int(exc.code or 0)
```

### Dòng 105–122 — `run_cli()`: lệnh xem và kiểm tra quyền

```python
    target = machine_store_path()    # ◄ kho duy nhất mà ba lệnh cùng làm việc
    if args.show_machine_secrets:    # ◄ xem tên không cần quyền quản trị nên đứng trước bước kiểm tra quyền
        names = stored_names(target)
        if os.path.lexists(target) and not is_trusted_file(target):    # ◄ có tệp nhưng không do quản trị viên tạo ra
            # ◄ vẫn in tiếp tên các khóa bên dưới để quản trị viên biết trong kho lạ có gì
            _print(f"CẢNH BÁO: {target} không do quản trị viên tạo ra (chủ sở hữu của tệp hoặc của thư mục "
                   "chứa nó không phải Administrators/SYSTEM). Phần mềm BỎ QUA kho này. "
                   "Hãy chạy lại --provision-secrets bằng quyền Administrator.")
        if not names:    # ◄ chưa có khóa vẫn là kết quả hợp lệ, mã thoát 0
            _print(f"Máy này chưa có kho khóa bí mật ({target}).")
            return 0
        _print(f"Kho khóa bí mật của máy: {target}")
        for name in names:
            _print(f"  {name} = ********")    # ◄ dấu sao cố định, không để lộ cả độ dài giá trị
        return 0

    if not _is_admin():    # ◄ từ đây trở đi là các lệnh có ghi/xóa
        _print("LỖI: lệnh này cần quyền Administrator. Hãy mở cmd/PowerShell bằng 'Run as administrator'.")
        return EXIT_NEEDS_ADMIN    # ◄ mã 5
```

**Vì sao cần dòng cảnh báo.** `stored_names()` chỉ đọc tệp, không xét ai tạo ra nó. Không có cảnh báo, lệnh xem sẽ liệt kê
đủ tên khóa trong khi phần mềm lại bỏ qua cả kho, và quản trị viên không hiểu vì sao khóa "có mà không chạy". Cảnh báo không
đổi mã thoát: lệnh xem vẫn trả 0.

### Dòng 124–155 — `run_cli()`: xóa hoặc cấp khóa

```python
    try:
        # ◄ so với None chứ không xét True/False: danh sách rỗng `[]` vẫn có nghĩa là "có gõ lệnh xóa"
        if args.remove_machine_secrets is not None:
            names = args.remove_machine_secrets or None    # ◄ không nêu tên nào -> None -> xóa cả kho
            existed = target.exists()    # ◄ xem TRƯỚC khi xóa: sau đó không còn biết tệp đã từng có hay không
            # ◄ trả số khóa đã xóa; kho hỏng hoặc không do quản trị viên tạo thì báo lỗi nếu xóa theo tên, vẫn xóa được nếu xóa cả kho
            removed = remove_machine_secrets(names, path=target)
            if names is None and existed:    # ◄ xóa cả kho và đúng là có tệp
                # Xóa cả tệp: báo đúng việc đã làm, kể cả khi tệp hỏng nên không đếm được khóa bên trong
                _print(f"Đã xóa cả kho khóa của máy {target} ({removed} khóa).")    # ◄ tệp hỏng thì con số trong ngoặc là 0
            elif removed:    # ◄ xóa theo tên và có ít nhất một khóa bị xóa
                _print(f"Đã xóa {removed} khóa ({', '.join(names)}) khỏi {target}.")    # ◄ chỉ in tên khóa mà người dùng đã gõ
            else:    # ◄ không có tệp, hoặc không tên nào có trong kho
                _print(f"Không có khóa nào để xóa trong {target}.")    # ◄ vẫn là kết quả hợp lệ
            return 0

        # ◄ tới đây chắc chắn là lệnh cấp khóa; tệp sai thì dừng trước khi đụng tới kho
        values = read_source_file(Path(args.provision_secrets))
        path = write_machine_secrets(values, replace=args.replace, path=target)    # ◄ chuẩn bị thư mục, ghi kho, đặt chủ sở hữu
    except SecretStoreError as exc:    # ◄ mọi lỗi đã lường trước đều có câu giải thích sẵn
        _print(f"LỖI: {exc}")
        return 1    # ◄ mã thoát 1: thất bại

    # ◄ số khóa vừa cấp, không phải tổng số khóa trong kho
    _print(f"Đã ghi {len(values)} khóa vào kho của máy: {path}")
    _print("  " + ", ".join(sorted(values)))    # ◄ chỉ in tên
    _print("Giá trị đã được mã hóa (DPAPI phạm vi máy); người dùng thường chỉ có quyền đọc tệp.")
    if args.delete_source:    # ◄ chỉ xóa tệp nguồn sau khi đã ghi kho thành công
        try:
            Path(args.provision_secrets).unlink()    # ◄ xóa thẳng, không qua Thùng rác
            _print(f"Đã xóa tệp nguồn {args.provision_secrets}.")
        # ◄ không xóa được thì cảnh báo, vẫn trả 0 vì khóa đã được cấp xong
        except OSError as exc:
            _print(f"CẢNH BÁO: không xóa được tệp nguồn ({exc}). Hãy tự xóa vì nó chứa khóa dạng thường.")
    else:
        # ◄ tệp nguồn là nơi khóa nằm dạng thường: nhắc người chạy lệnh
        _print("Nhớ xóa hoặc cất kỹ tệp nguồn: nó chứa khóa dạng thường.")
    return 0
```

**Vì sao tách ba câu báo khi xóa.** Kho hỏng thì không đếm được khóa bên trong, nên `removed` là 0 dù tệp vừa bị xóa. Nếu chỉ
dựa vào con số này, lệnh sẽ in "Không có khóa nào để xóa" cho một việc đã làm xong. Biến `existed` giúp báo đúng.

**Về cửa sổ dòng lệnh.** cmd không đợi một chương trình có giao diện kết thúc, nên dấu nhắc có thể hiện lại trước khi exe
in xong. Kịch bản cần mã thoát thì gọi bằng `start /wait` (cmd) hoặc `Start-Process -Wait -PassThru` (PowerShell).

**Tóm tắt luồng chạy**

- Quản trị viên chạy `DucQuan.exe --provision-secrets D:\secrets_provision.json --delete-source`.
- `main.py` thấy `wants_cli()` trả True, thiết lập log rồi gọi `run_cli()`.
- `run_cli()` gắn vào cửa sổ dòng lệnh, phân tích tham số, kiểm tra quyền quản trị.
- `read_source_file()` kiểm tra tệp nguồn; `write_machine_secrets()` mã hóa, chuẩn bị và khóa thư mục, ghi kho, đặt chủ sở
  hữu là Administrators. Thư mục hoặc kho do người dùng thường đặt sẵn không được dùng lại; lệnh in `CẢNH BÁO`.
- In tên các khóa, xóa tệp nguồn nếu được yêu cầu, trả mã 0. Lỗi: 1; sai cú pháp: 2; thiếu quyền: 5.

**Lưu ý khi sửa tệp này**

- Thêm lệnh mới phải sửa hai chỗ: `CLI_FLAGS` và `group.add_argument(...)`. Quên `CLI_FLAGS` thì exe mở giao diện thay vì
  chạy lệnh.
- `run_cli()` chỉ bắt `SecretStoreError`. Hàm mới trong kho máy nên đổi lỗi hệ thống sang loại này, như
  `write_machine_secrets()` đang làm với lỗi DPAPI và lỗi `icacls`; nếu không quản trị viên thấy traceback.

---

## `src/services/db_embedded_config.py`

**Vai trò.** Tệp làm hai việc. Thứ nhất, nó chứa cặp hàm `seal()`/`unseal()` mã hóa một dict thành chuỗi base64 có chống
sửa đổi; `src/services/secret_store.py` cũng dùng cặp này. Thứ hai, nó tạo và đọc `src/core/_embedded_db.py`, tức thông số
kết nối CSDL nhúng trong exe. Lúc phần mềm chạy, `src/services/db_config.py` gọi `load_embedded_config()` (trong
`_read_embedded()`) và `is_embedded_config_locked()` (trong `configuration_locked()`). Lúc chuẩn bị đóng gói,
`tools/embed_db_config.py` gọi `create_embedded_config()`; tệp này cũng chạy được bằng dòng lệnh
`python -m services.db_embedded_config`. Nó chỉ dùng thư viện chuẩn để mã hóa.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–46 | Hai cách cấp cấu hình; giới hạn an toàn; thuật toán |
| Import, hằng số, `ALLOWED_FIELDS`, `EmbeddedConfigError` | 47–83 | Vị trí tệp nhúng; kích thước nonce/mã xác thực; các trường được phép nhúng |
| `_subkeys()`, `_keystream_xor()` | 90–104 | Tách khóa con; mã hóa/giải mã bằng dòng khóa HMAC |
| `seal()`, `unseal()` | 107–136 | Mã hóa kèm chống sửa; kiểm tra rồi giải mã |
| `_embedded_module()`, `load_embedded_config()`, `is_embedded_config_locked()` | 143–177 | Đọc cấu hình nhúng lúc phần mềm chạy |
| `_TEMPLATE`, `create_embedded_config()` | 184–207 | Sinh tệp nhúng |
| `read_source_file()` | 210–231 | Đọc, bổ sung mật khẩu, kiểm tra tệp nguồn |
| `_main()` | 234–290 | Các lệnh `--create`, `--show`, `--remove`, `--lock` |

### Dòng 1–31 — Docstring: hai cách cấp thông số kết nối

```python
# ◄ chuỗi thô: `..\data\...` và `\\` trong ví dụ JSON được giữ đúng như viết
r"""
Cấu hình kết nối CSDL NHÚNG SẴN VÀO EXE - máy client không phải làm gì.

Hai cách cấp thông số kết nối cho máy người dùng (chọn lúc đóng gói, không cần chạy gì trên client):

  Tùy chọn 1 - HỎI NGƯỜI DÙNG (mặc định, khi KHÔNG có cấu hình nhúng):
      Lần chạy đầu tiên phần mềm mở hộp thoại "Cấu hình kết nối cơ sở dữ liệu"; thông số được
      lưu vào %APPDATA%\DucQuan\data\database.json, mật khẩu mã hóa DPAPI theo tài khoản Windows.

  Tùy chọn 2 - NHÚNG SẴN (tệp này): trên MÁY LẬP TRÌNH, trước khi đóng gói exe, chạy:

      cd src
      python -m services.db_embedded_config --create ..\data\db_provision.json --lock
  hoặc (không khóa, người dùng vẫn tự cấu hình đè được):
      python -m services.db_embedded_config --create ..\data\db_provision.json

  Lệnh sinh ra tệp src/core/_embedded_db.py (ĐÃ nằm trong .gitignore) chứa thông số kết nối
  ĐÃ MÃ HÓA cùng khóa giải mã. PyInstaller tự đóng gói tệp này vào exe -> người dùng chỉ tải exe
  về là chạy, phần mềm tự kết nối, không hỏi gì.
      --lock : bỏ qua cấu hình người dùng tự nhập (%APPDATA%) và biến DB_*, ẩn liên kết
               "⚙ Cấu hình kết nối CSDL" ở màn hình đăng nhập.
      Không có --lock: người dùng vẫn có thể tự nhập cấu hình khác để ghi đè.
  Các lệnh khác:  --show (xem, che mật khẩu)   --remove (xóa -> quay về tùy chọn 1)
  Đổi mật khẩu SQL: chạy lại --create rồi đóng gói và phát hành exe mới (qua chức năng cập nhật).

Tệp nguồn data/db_provision.json (đã nằm trong .gitignore):
    { "server": "MAYCHU\\SQL2022", "database": "DucQuanApp", "auth_mode": "sql",
      "username": "app_runtime" }
KHÔNG ghi trường "password" vào tệp này: mật khẩu sẽ nằm dạng thường trong thư mục dự án, và trong cả
exe nếu thư mục data được đưa vào bản đóng gói. Thiếu "password" thì lệnh hỏi mật khẩu (không hiện khi gõ) hoặc
lấy từ biến môi trường DB_PROVISION_PASSWORD.
```


Cách tiện hơn hiện nay là sửa rồi chạy `tools/embed_db_config.py` (cuối tài liệu này): không cần tạo tệp nguồn JSON. Lệnh
`--create` ở trên vẫn dùng được.

### Dòng 32–46 — Docstring: giới hạn và thuật toán

```python
# ◄ phần này quan trọng hơn mã bên dưới: nó cho biết cách làm này bảo vệ được tới đâu

GIỚI HẠN - ĐỌC KỸ
-----------------
Khóa giải mã buộc phải nằm trong exe (vì client không làm gì cả), nên đây là LÀM RỐI chứ không
phải bí mật tuyệt đối: người dùng bình thường, công cụ tìm chuỗi trong exe, kho git đều KHÔNG thấy
mật khẩu; nhưng người có kỹ năng dịch ngược exe Python vẫn lấy được. Do đó BẮT BUỘC:
  1. Tài khoản SQL nhúng vào exe phải có QUYỀN TỐI THIỂU (chỉ EXECUTE các thủ tục cần dùng),
     không bao giờ là sa/db_owner; có thể giới hạn IP được phép kết nối bằng tường lửa.
  2. Máy thuộc domain: dùng "auth_mode": "windows" - không có mật khẩu nào trong exe.
  3. Cần bí mật tuyệt đối: phải có máy chủ API đứng giữa (exe không bao giờ cầm chuỗi kết nối).

Thuật toán (chỉ dùng thư viện chuẩn): khóa ngẫu nhiên 32 byte -> tách 2 khóa con bằng HMAC;
mã hóa bằng dòng khóa HMAC-SHA256(khóa, nonce || bộ đếm) XOR dữ liệu; chống sửa đổi bằng
HMAC-SHA256 (encrypt-then-MAC).
"""
```

### Dòng 47–83 — Import và hằng số

```python
from __future__ import annotations    # ◄ giữ chú thích kiểu ở dạng chuỗi

import argparse    # ◄ dòng lệnh `--create/--show/--remove`
import base64    # ◄ đổi byte thành chuỗi ASCII để đặt vào tệp Python
import getpass    # ◄ hỏi mật khẩu mà không hiện ký tự khi gõ
import hashlib    # ◄ hàm băm SHA-256
import hmac    # ◄ mã xác thực có khóa: ai không có khóa thì không tạo được mã đúng
import json    # ◄ đổi dict thành chuỗi trước khi mã hóa
import os
import secrets    # ◄ sinh khóa và nonce ngẫu nhiên an toàn
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

# Chạy trực tiếp bằng "python services/db_embedded_config.py" cũng tìm được các gói trong src
SRC_DIR = Path(__file__).resolve().parents[1]    # ◄ thư mục `src`
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))    # ◄ để `from core import ...` chạy được khi mở thẳng tệp này

# Tệp module được sinh ra (nằm trong .gitignore)
EMBEDDED_FILE = SRC_DIR / "core" / "_embedded_db.py"    # ◄ tệp được sinh ra; PyInstaller đưa nó vào exe
LOCK_FIELD = "locked"    # ◄ tên mục "khóa" trong dict trả về cho `db_config.py`
PROVISION_PASSWORD_VARIABLE = "DB_PROVISION_PASSWORD"    # ◄ biến môi trường chứa mật khẩu khi chạy tự động
# ◄ được tính vào mã xác thực: sau này đổi định dạng thành v2 thì dữ liệu v1 không bị đọc nhầm
_FORMAT_VERSION = b"v1"
_NONCE_SIZE = 16    # ◄ số byte ngẫu nhiên dùng một lần, đặt ở đầu dữ liệu
_MAC_SIZE = 32    # ◄ độ dài kết quả HMAC-SHA256, đặt ở cuối dữ liệu

# ◄ danh sách cho phép: trường lạ trong tệp nguồn không bao giờ lọt vào exe. Trùng các trường của `DatabaseSettings`
ALLOWED_FIELDS = (
    "server", "database", "auth_mode", "username", "password", "driver",
    "trust_server_certificate", "connect_timeout", "query_timeout",
    "max_concurrent_connections", "acquire_timeout", "application_name",
)


# ◄ kế thừa `ValueError`; dùng cho cả tệp nhúng hỏng lẫn tệp nguồn sai
class EmbeddedConfigError(ValueError):
    """Cấu hình nhúng bị hỏng/bị sửa hoặc tệp nguồn không hợp lệ."""
```

### Dòng 86–104 — Khóa con và dòng khóa

```python
# ---------------------------------------------------------------------------
# Mã hóa / giải mã
# ---------------------------------------------------------------------------

def _subkeys(key: bytes):    # ◄ nhận khóa gốc 32 byte
    """Tách khóa gốc thành khóa mã hóa và khóa xác thực (không dùng chung một khóa cho hai việc)."""
    # ◄ HMAC khóa gốc với một nhãn cố định cho ra khóa con; nhãn khác thì khóa con khác hẳn
    encryption = hmac.new(key, b"DucQuan.EmbeddedDb.encrypt", hashlib.sha256).digest()
    # ◄ khóa con thứ hai, chỉ để tính mã xác thực
    authentication = hmac.new(key, b"DucQuan.EmbeddedDb.mac", hashlib.sha256).digest()
    return encryption, authentication


# ◄ XOR hai lần với cùng dòng khóa thì ra dữ liệu ban đầu, nên một hàm dùng cho cả hai chiều
def _keystream_xor(key: bytes, nonce: bytes, data: bytes) -> bytes:
    """XOR dữ liệu với dòng khóa HMAC-SHA256(key, nonce || bộ đếm); gọi lại lần nữa là giải mã."""
    # ◄ mảng byte sửa được, nối thêm dần
    output = bytearray()
    # ◄ chia dữ liệu thành khối 32 byte; `counter` = 0, 1, 2... là số thứ tự khối
    for counter, start in enumerate(range(0, len(data), 32)):
        # ◄ mỗi khối một đoạn khóa 32 byte riêng, tính từ nonce và số thứ tự (8 byte, byte cao trước)
        block = hmac.new(key, nonce + counter.to_bytes(8, "big"), hashlib.sha256).digest()
        chunk = data[start:start + 32]    # ◄ khối cuối có thể ngắn hơn 32 byte
        output.extend(byte ^ pad for byte, pad in zip(chunk, block))    # ◄ `zip` dừng ở phía ngắn hơn nên không cần đệm thêm
    return bytes(output)    # ◄ đổi sang `bytes` không sửa được
```

**Nonce để làm gì.** Nếu dùng lại cùng khóa và cùng nonce cho hai dữ liệu khác nhau, XOR hai bản mã sẽ lộ quan hệ giữa hai
bản gốc. Ở đây mỗi lần `seal()` sinh nonce mới, và mỗi lần tạo tệp nhúng còn sinh cả khóa mới.

### Dòng 107–136 — `seal()` và `unseal()`

```python
def seal(values: Dict[str, Any], key: bytes) -> str:    # ◄ `secret_store.create_embedded_secrets()` cũng gọi hàm này
    """Mã hóa dict thông số thành chuỗi base64 (nonce || bản mã || mã xác thực)."""
    encryption, authentication = _subkeys(key)
    nonce = secrets.token_bytes(_NONCE_SIZE)    # ◄ 16 byte mới cho mỗi lần mã hóa
    # ◄ dict -> JSON -> byte -> XOR với dòng khóa
    ciphertext = _keystream_xor(encryption, nonce, json.dumps(values).encode("utf-8"))
    # ◄ "mã hóa trước, xác thực sau": mã xác thực phủ phiên bản, nonce và bản mã
    tag = hmac.new(authentication, _FORMAT_VERSION + nonce + ciphertext, hashlib.sha256).digest()
    return base64.b64encode(nonce + ciphertext + tag).decode("ascii")    # ◄ ghép ba phần rồi đổi sang base64


def unseal(blob: str, key: bytes) -> Dict[str, Any]:    # ◄ gọi mỗi khi phần mềm đọc dữ liệu nhúng
    """Giải mã chuỗi do seal() tạo. Bị sửa đổi hoặc sai khóa -> EmbeddedConfigError."""
    try:
        # ◄ `validate=True`: gặp ký tự ngoài bảng base64 thì báo lỗi, không bỏ qua
        raw = base64.b64decode(blob.encode("ascii"), validate=True)
    except (ValueError, AttributeError) as exc:    # ◄ `AttributeError` khi `blob` không phải chuỗi
        # ◄ mọi kiểu hỏng đều quy về một loại lỗi để nơi gọi dễ xử lý
        raise EmbeddedConfigError("Cấu hình nhúng trong chương trình bị hỏng") from exc
    if len(raw) < _NONCE_SIZE + _MAC_SIZE:    # ◄ ngắn hơn 48 byte thì chắc chắn bị cắt cụt
        raise EmbeddedConfigError("Cấu hình nhúng trong chương trình bị hỏng")
    # ◄ 16 byte đầu, phần giữa, 32 byte cuối
    nonce, ciphertext, tag = raw[:_NONCE_SIZE], raw[_NONCE_SIZE:-_MAC_SIZE], raw[-_MAC_SIZE:]
    encryption, authentication = _subkeys(key)
    # ◄ tính lại mã xác thực trên dữ liệu nhận được
    expected = hmac.new(authentication, _FORMAT_VERSION + nonce + ciphertext, hashlib.sha256).digest()
    # So sánh thời gian hằng để không lộ thông tin qua thời gian phản hồi
    # ◄ so hết mọi byte dù đã thấy khác, thời gian chạy không tiết lộ sai ở đâu
    if not hmac.compare_digest(tag, expected):
        # ◄ bị sửa hoặc sai khóa: dừng TRƯỚC khi giải mã
        raise EmbeddedConfigError("Cấu hình nhúng trong chương trình bị sửa đổi hoặc hỏng")
    try:
        values = json.loads(_keystream_xor(encryption, nonce, ciphertext).decode("utf-8"))    # ◄ XOR lần nữa để lấy lại JSON
    # ◄ gồm cả lỗi JSON và lỗi UTF-8; khó xảy ra vì mã xác thực đã đúng
    except ValueError as exc:
        raise EmbeddedConfigError("Cấu hình nhúng trong chương trình bị hỏng") from exc
    if not isinstance(values, dict):    # ◄ nơi gọi luôn cần dict
        raise EmbeddedConfigError("Cấu hình nhúng trong chương trình bị hỏng")
    return values
```


Ví dụ minh họa (khóa sinh tại chỗ, không phải khóa thật):

```python
import secrets
from services.db_embedded_config import seal, unseal

key = secrets.token_bytes(32)
blob = seal({"server": "MAYCHU"}, key)      # chuỗi base64, mỗi lần chạy một khác
unseal(blob, key)                           # {'server': 'MAYCHU'}
unseal(blob, secrets.token_bytes(32))       # EmbeddedConfigError: sai khóa
```

### Dòng 139–177 — Đọc cấu hình nhúng lúc phần mềm chạy

```python
# ---------------------------------------------------------------------------
# Đọc cấu hình nhúng lúc phần mềm chạy
# ---------------------------------------------------------------------------

def _embedded_module():    # ◄ kiểm thử thay hàm này bằng module giả
    """
    Module core/_embedded_db.py nếu có (tùy chọn 2), ngược lại None (tùy chọn 1).
    Phải viết lệnh import trực tiếp như dưới đây (không dùng importlib với chuỗi) để PyInstaller
    nhìn thấy và đóng gói module này vào exe.
    """
    try:
        # ◄ lệnh import viết rõ tên để PyInstaller nhìn thấy và đóng gói
        from core import _embedded_db  # pylint: disable=import-outside-toplevel,no-name-in-module
    except ImportError:    # ◄ chưa nhúng thì phần mềm quay về cách hỏi người dùng
        return None
    return _embedded_db    # ◄ đối tượng module, có `KEY`, `BLOB`, `LOCKED`


def load_embedded_config() -> Dict[str, Any]:    # ◄ `_read_embedded()` trong `db_config.py` gọi
    """
    Thông số kết nối nhúng trong chương trình (mật khẩu ở dạng thường, chỉ giữ trong bộ nhớ),
    kèm khóa "locked". Không có cấu hình nhúng (tùy chọn 1) -> {}.
    """
    module = _embedded_module()
    if module is None:
        return {}    # ◄ `{}` nghĩa là "không có cấu hình nhúng", khác với "có nhưng hỏng"
    try:
        values = unseal(module.BLOB, bytes.fromhex(module.KEY))    # ◄ hex -> byte, kiểm tra và giải mã
    except (AttributeError, ValueError) as exc:    # ◄ thiếu hằng số trong module, hoặc hex sai, hoặc `unseal` báo lỗi
        if isinstance(exc, EmbeddedConfigError):
            raise    # ◄ đã đúng loại lỗi thì ném lại nguyên vẹn
        # ◄ đổi lỗi khác về đúng loại; `from exc` giữ nguyên nhân gốc
        raise EmbeddedConfigError("Cấu hình nhúng trong chương trình bị hỏng") from exc
    # ◄ `LOCKED` nằm ngoài phần mã hóa; tệp cũ không có hằng này thì coi như không khóa
    values[LOCK_FIELD] = bool(getattr(module, "LOCKED", False))
    return values


def is_embedded_config_locked() -> bool:    # ◄ màn hình đăng nhập ẩn liên kết cấu hình dựa trên kết quả này
    """Cấu hình nhúng có bật --lock không (không cần giải mã)."""
    module = _embedded_module()
    # ◄ đọc thẳng hằng số nên dùng được cả khi `BLOB` hỏng
    return bool(getattr(module, "LOCKED", False)) if module is not None else False
```

**Khác với kho khóa.** Khóa nhúng hỏng thì `secret_store` chỉ ghi log rồi chạy tiếp; cấu hình CSDL nhúng hỏng thì ném lỗi.
`db_config.py` đổi lỗi đó thành câu "Hãy tải lại bản cài đặt phần mềm", vì không có CSDL thì phần mềm không làm việc được.
Cấu hình nhúng cũng không phải nguồn cao nhất: `database.json` của máy (`--provision-db`) ghi đè nó, kể cả khi có khóa;
`LOCKED` chỉ chặn cấu hình riêng của người dùng và biến `DB_*`.

### Dòng 180–207 — Sinh tệp nhúng

```python
# ---------------------------------------------------------------------------
# Tạo / xóa tệp nhúng (chạy trên máy lập trình trước khi đóng gói)
# ---------------------------------------------------------------------------

# ◄ khuôn của tệp Python sẽ sinh ra, điền ở dòng 204
_TEMPLATE = '''"""
TỆP SINH TỰ ĐỘNG bởi: python -m services.db_embedded_config --create ...   ({created})
Chứa thông số kết nối CSDL đã mã hóa để nhúng vào exe (tùy chọn 2). KHÔNG sửa tay.
KHÔNG đưa lên git (đã có trong .gitignore). Xóa: python -m services.db_embedded_config --remove
"""
KEY = "{key}"
BLOB = "{blob}"
LOCKED = {locked}
'''


# ◄ `tools/embed_db_config.py` và `_main()` gọi; hàm tin rằng `values` đã được kiểm tra
def create_embedded_config(values: Dict[str, Any], *, locked: bool = False,
                           target: Optional[Path] = None) -> Path:
    """Mã hóa thông số ĐÃ KIỂM TRA bằng một khóa ngẫu nhiên mới rồi ghi module nhúng."""
    target = Path(target) if target else EMBEDDED_FILE    # ◄ mặc định `src/core/_embedded_db.py`
    # ◄ chỉ lấy trường được phép và có giá trị
    payload = {name: values[name] for name in ALLOWED_FIELDS if values.get(name) is not None}
    # ◄ đăng nhập bằng tài khoản Windows: xóa tên/mật khẩu SQL còn sót để chúng không vào exe
    if payload.get("auth_mode") == "windows":
        payload.pop("username", None)
        payload.pop("password", None)
    key = secrets.token_bytes(32)    # ◄ khóa mới cho mỗi lần tạo
    # ◄ `LOCKED` được ghi dưới dạng `True`/`False` của Python
    text = _TEMPLATE.format(created=datetime.now().strftime("%Y-%m-%d %H:%M"),
                            key=key.hex(), blob=seal(payload, key), locked=bool(locked))
    target.write_text(text, encoding="utf-8", newline="\r\n")    # ◄ ghi đè tệp cũ, xuống dòng kiểu Windows
    return target
```

### Dòng 210–231 — `read_source_file()`: đọc và kiểm tra tệp nguồn

```python
# ◄ chỉ `_main()` dùng; `environ` và `ask_password` để kiểm thử không phải gõ mật khẩu
def read_source_file(source: Path, environ: Optional[Dict[str, str]] = None,
                     ask_password: bool = True) -> Dict[str, Any]:
    """Đọc + kiểm tra tệp nguồn; mật khẩu thiếu thì lấy từ DB_PROVISION_PASSWORD hoặc hỏi."""
    # ◄ import trong hàm vì `db_config.py` đã import tệp này: đặt ở đầu tệp sẽ thành vòng lặp import
    from services.db_config import DatabaseConfigError, settings_from_mapping  # pylint: disable=import-outside-toplevel

    environ = os.environ if environ is None else environ    # ◄ không truyền thì dùng biến môi trường thật (không nạp `.env`)
    try:
        with open(source, "r", encoding="utf-8-sig") as stream:    # ◄ chấp nhận tệp có BOM
            raw = json.load(stream)
    except (OSError, ValueError) as exc:    # ◄ không đọc được hoặc JSON sai
        raise EmbeddedConfigError(f"Không đọc được tệp nguồn {source}: {exc}") from exc
    if not isinstance(raw, dict):    # ◄ phải là `{...}`
        raise EmbeddedConfigError(f"Tệp nguồn {source} phải chứa một JSON object")
    values = {name: raw[name] for name in ALLOWED_FIELDS if raw.get(name) is not None}    # ◄ bỏ trường lạ và trường null
    # ◄ chỉ kiểu đăng nhập SQL mới cần mật khẩu; thiếu `auth_mode` thì coi là "sql"
    if str(values.get("auth_mode", "sql")).lower() == "sql" and not values.get("password"):
        # ◄ ưu tiên biến môi trường, không có mới hỏi người chạy
        values["password"] = environ.get(PROVISION_PASSWORD_VARIABLE) or (
            getpass.getpass("Mật khẩu tài khoản SQL (không hiện khi gõ): ") if ask_password else "")
    try:
        # ◄ ép kiểu và kiểm tra giống hệt lúc phần mềm khởi động: sai thì biết ngay trên máy lập trình
        settings = settings_from_mapping(values)
    except DatabaseConfigError as exc:    # ◄ ví dụ thiếu máy chủ, mật khẩu trống, thời gian chờ âm
        raise EmbeddedConfigError(f"Tệp nguồn chưa hợp lệ: {exc}") from exc
    # ◄ lấy từ đối tượng đã kiểm tra nên có đủ giá trị mặc định cho trường không khai báo
    return {name: getattr(settings, name) for name in ALLOWED_FIELDS}
```

### Dòng 234–266 — `_main()`: tham số, lệnh `--remove` và `--show`

```python
def _main(argv: Sequence[str]) -> int:    # ◄ trả mã thoát 0/1
    parser = argparse.ArgumentParser(    # ◄ bộ phân tích tham số dòng lệnh
        prog="python -m services.db_embedded_config",
        description="Nhúng cấu hình kết nối CSDL đã mã hóa vào exe (chạy trước khi đóng gói)")
    group = parser.add_mutually_exclusive_group(required=True)    # ◄ bắt buộc chọn đúng một trong ba lệnh
    group.add_argument("--create", metavar="TEP_NGUON", help="tệp JSON chứa thông số kết nối")
    group.add_argument("--show", action="store_true", help="xem cấu hình đang nhúng (che mật khẩu)")
    group.add_argument("--remove", action="store_true", help="xóa cấu hình nhúng (quay về tùy chọn 1)")
    parser.add_argument("--lock", action="store_true",    # ◄ chỉ có tác dụng với `--create`
                        help="không cho người dùng tự cấu hình đè, ẩn liên kết cấu hình ở màn hình đăng nhập")
    args = parser.parse_args(list(argv))    # ◄ sai cú pháp thì `argparse` tự in lỗi và thoát mã 2

    if args.remove:    # ◄ xóa tệp nhúng
        if EMBEDDED_FILE.exists():
            EMBEDDED_FILE.unlink()    # ◄ chỉ ảnh hưởng các bản exe đóng gói SAU đó
            print(f"Đã xóa {EMBEDDED_FILE}. Bản exe đóng gói sau này sẽ hỏi người dùng (tùy chọn 1).")
        else:
            print("Chưa có cấu hình nhúng.")
        return 0    # ◄ không có gì để xóa cũng là thành công

    if args.show:    # ◄ xem cấu hình đang nhúng
        try:
            values = load_embedded_config()
        except EmbeddedConfigError as exc:    # ◄ tệp nhúng hỏng hoặc bị sửa
            print(f"LỖI: {exc}")
            return 1
        if not values:    # ◄ `{}`: chưa nhúng
            print("Chưa có cấu hình nhúng (phần mềm sẽ hỏi người dùng - tùy chọn 1).")
            return 0
        if values.get("password"):    # ◄ che trước khi in
            values["password"] = "********"
        print(json.dumps(values, ensure_ascii=False, indent=2))    # ◄ các trường khác, kể cả tên tài khoản SQL, vẫn hiện
        return 0
```

### Dòng 268–290 — `_main()`: lệnh `--create` và điểm vào

```python
    try:
        values = read_source_file(Path(args.create))    # ◄ đọc tệp nguồn, hỏi mật khẩu nếu thiếu
    except EmbeddedConfigError as exc:
        print(f"LỖI: {exc}")
        return 1
    path = create_embedded_config(values, locked=args.lock)    # ◄ mã hóa và ghi tệp nhúng
    print(f"Đã tạo {path} (đã mã hóa, nằm trong .gitignore).")
    print("Bước tiếp theo: đóng gói exe như bình thường; người dùng chỉ cần tải exe về là dùng.")
    # Tệp nguồn còn ghi mật khẩu dạng thường (nằm trong thư mục dự án, dễ bị chép hoặc đóng gói theo) -> nhắc xóa
    try:
        # ◄ đọc lại tệp nguồn chỉ để biết nó có ghi mật khẩu dạng thường không
        source_has_password = bool(json.loads(Path(args.create).read_text(encoding="utf-8-sig")).get("password"))
    except (OSError, ValueError, AttributeError):    # ◄ không đọc được thì bỏ qua việc nhắc, tệp nhúng đã tạo xong
        source_has_password = False
    if source_has_password:
        # ◄ thư mục `data` đi kèm exe, nên mật khẩu trong đó sẽ lộ dạng thường
        print(f"CẢNH BÁO: {args.create} đang ghi mật khẩu dạng thường. Hãy XÓA trường \"password\" trước khi "
              "đóng gói (tệp trong thư mục data có thể bị đóng gói theo exe); lần sau lệnh sẽ hỏi mật khẩu.")
    return 0


if __name__ == "__main__":    # ◄ chỉ đúng khi chạy trực tiếp, không đúng khi được import
    if hasattr(sys.stdout, "reconfigure"):    # ◄ `stdout` có thể bị thay bằng đối tượng không có hàm này
        sys.stdout.reconfigure(errors="replace")    # ◄ ký tự cửa sổ không in được thì thay bằng "?" thay vì báo lỗi
    raise SystemExit(_main(sys.argv[1:]))    # ◄ thoát với mã do `_main()` trả
```

**Tóm tắt luồng chạy**

- Máy lập trình: `create_embedded_config()` lọc trường, sinh khóa, gọi `seal()`, ghi `src/core/_embedded_db.py`.
- PyInstaller thấy lệnh import ở dòng 150 và đưa tệp đó vào exe.
- Máy người dùng: `DatabaseSettings.load()` → `_read_embedded()` → `load_embedded_config()` → `unseal()`.
- Kết quả là dict có mật khẩu dạng thường, chỉ trong bộ nhớ, kèm mục `locked`.
- `LOCKED = True`: `db_config.py` bỏ qua cấu hình của người dùng và biến `DB_*`.

**Lưu ý khi sửa tệp này**

- Đổi nhãn trong `_subkeys()`, `_FORMAT_VERSION`, hoặc cách ghép dữ liệu trong `seal()` thì mọi tệp nhúng đã tạo không đọc
  được nữa, kể cả tệp khóa của `secret_store.py`. Phải chạy lại cả hai công cụ trong `tools/`.
- Thêm trường cấu hình mới: sửa `ALLOWED_FIELDS` ở đây, danh sách cùng tên trong `db_machine_config.py`, và
  `DatabaseSettings`, `_FIELD_TYPES` trong `db_config.py`.
- Giữ nguyên câu lệnh import trực tiếp ở dòng 150.

---

## `tools/_runner.py`

**Vai trò.** Phần chung của hai công cụ "sửa thông số rồi chạy": `tools/embed_secrets.py` và `tools/embed_db_config.py` đều
kết thúc bằng `run(main, __file__)`. Người dùng công cụ thường nhấp đúp vào tệp, khi đó Windows có thể mở bằng
một Python bất kỳ trên máy, và cửa sổ đóng ngay khi chạy xong. Tệp này xử lý cả hai việc đó. Nó chỉ dùng thư viện chuẩn, vì phải chạy được cả
bằng một Python chưa cài gì.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, hằng số | 1–22 | Đường dẫn dự án, Python của môi trường ảo, cờ `--no-pause` |
| `_same_file()`, `needs_project_python()` | 25–35 | Có đang chạy bằng nhầm Python không |
| `run()` | 38–78 | Chạy lại đúng Python, chạy `main()`, xử lý lỗi, giữ cửa sổ |

### Dòng 1–22 — Docstring, import và hằng số

```python
# ◄ dấu gạch dưới ở tên tệp báo rằng đây là phần nội bộ, không phải công cụ để chạy trực tiếp
"""
Dùng chung cho các tệp "sửa thông số rồi chạy" trong thư mục tools:

- chạy lại bằng Python của môi trường ảo .venv_source (nơi đã cài thư viện của phần mềm) khi tệp được nhấp
  đúp hoặc chạy bằng một Python khác trên máy;
- thêm thư mục src vào đường tìm module để import được `services...`, `utils...`, `core...`;
- giữ cửa sổ lại khi chạy bằng cách nhấp đúp, để kịp đọc kết quả.
"""
from __future__ import annotations

import os    # ◄ `samefile` và biến môi trường
import subprocess    # ◄ chạy lại công cụ trong một tiến trình khác
import sys    # ◄ `sys.argv`, `sys.executable`, `sys.path`, `sys.exit`
import traceback    # ◄ in chi tiết lỗi ngoài dự kiến
from pathlib import Path
from typing import Callable    # ◄ kiểu của tham số `main`: một hàm gọi được

ROOT = Path(__file__).resolve().parents[1]    # ◄ tệp ở `tools/`, lùi hai cấp là gốc dự án
SRC = ROOT / "src"    # ◄ nơi có `services`, `core`, `utils`
VENV_PYTHON = ROOT / ".venv_source" / "Scripts" / "python.exe"    # ◄ Python đã cài thư viện của phần mềm
# Cờ nội bộ: tiến trình con (đã chạy bằng .venv_source) không chờ Enter lần nữa
NO_PAUSE_FLAG = "--no-pause"    # ◄ tiến trình cha truyền cho tiến trình con
```

### Dòng 25–35 — Có đang chạy bằng nhầm Python không

```python
def _same_file(first: Path, second: Path) -> bool:    # ◄ so sánh tệp thật, không so chuỗi đường dẫn
    """Hai đường dẫn có trỏ tới cùng một tệp không (đường dẫn không tồn tại -> False)."""
    try:
        # ◄ hỏi hệ điều hành: khác hoa/thường hay cách viết đường dẫn vẫn nhận ra cùng một tệp
        return os.path.samefile(first, second)
    except OSError:    # ◄ một trong hai tệp không tồn tại
        return False


def needs_project_python() -> bool:    # ◄ `run()` gọi để quyết định có chạy lại không
    """True nếu có môi trường ảo .venv_source mà tệp lại đang được chạy bằng một Python khác."""
    # ◄ chưa tạo `.venv_source` thì trả False: cứ chạy bằng Python hiện có thay vì chặn lại
    return VENV_PYTHON.is_file() and not _same_file(Path(sys.executable), VENV_PYTHON)
```

### Dòng 38–55 — `run()`: chuẩn bị và chạy lại bằng `.venv_source`

```python
# ◄ `script` là `__file__` của công cụ, cần để chạy lại chính tệp đó
def run(main: Callable[[], int], script: str) -> None:
    """
    Chạy `main()` của tệp `script` rồi thoát với mã nó trả về (0 = thành công).
    Đang chạy bằng Python khác .venv_source thì chạy lại chính tệp đó bằng .venv_source.
    Chờ nhấn Enter trước khi đóng cửa sổ, trừ khi có --no-pause hoặc không có bàn phím.
    """
    for stream in (sys.stdout, sys.stderr):    # ◄ hai luồng ra: kết quả và lỗi
        # ◄ có thể là None (chạy bằng `pythonw`) hoặc là đối tượng giả trong kiểm thử
        if stream is not None and hasattr(stream, "reconfigure"):
            # In tiếng Việt ra tệp/pipe không bị lỗi bảng mã cp1252
            stream.reconfigure(encoding="utf-8", errors="replace")    # ◄ tiếng Việt không gây lỗi khi kết quả được chuyển vào tệp
    # ◄ chỉ chờ Enter khi có người ngồi trước bàn phím; `isatty()` = đầu vào là cửa sổ dòng lệnh thật
    pause = NO_PAUSE_FLAG not in sys.argv[1:] and sys.stdin is not None and sys.stdin.isatty()
    if needs_project_python():
        try:    # ◄ trong lúc đợi, người dùng có thể nhấn Ctrl+C
            code = subprocess.call([str(VENV_PYTHON), script, NO_PAUSE_FLAG],
                                   env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        except KeyboardInterrupt:    # ◄ Windows gửi Ctrl+C cho mọi tiến trình trong cùng cửa sổ
            # Ctrl+C tới cả tiến trình con lẫn tiến trình này; tiến trình con đã tự in "Đã hủy."
            code = 1    # ◄ bị hủy tính là không thành công; phần giữ cửa sổ bên dưới vẫn chạy
```


Tham số dòng lệnh khác mà người dùng gõ không được chuyển cho tiến trình con. Điều này không ảnh hưởng gì vì hai công cụ
không đọc tham số nào; mọi lựa chọn nằm trong khối THÔNG SỐ.

**Ctrl+C trong lúc đợi.** Công cụ đang hỏi mật khẩu ở tiến trình con thì người dùng nhấn Ctrl+C: cả hai tiến trình cùng nhận.
Tiến trình con in "Đã hủy."; tiến trình cha đang đứng trong `subprocess.call()` nên phải tự bắt `KeyboardInterrupt`, nếu
không nó in thêm một đoạn traceback làm người dùng tưởng công cụ hỏng.

### Dòng 56–78 — `run()`: chạy `main()`, xử lý lỗi, giữ cửa sổ

```python
    else:    # ◄ đang đúng Python (hoặc không có môi trường ảo)
        if str(SRC) not in sys.path:
            sys.path.insert(0, str(SRC))    # ◄ để `main()` import được các gói trong `src`
        try:
            code = main()    # ◄ `main` trả 0 khi thành công
        # ◄ `SystemExit` không phải lỗi hỏng: các công cụ dùng nó để dừng kèm lời giải thích
        except SystemExit as exc:
            code = exc.code    # ◄ có thể là số, chuỗi hoặc None
            if isinstance(code, str):       # raise SystemExit("lời giải thích") = dừng kèm thông báo
                print(code, file=sys.stderr)    # ◄ in lời giải thích ra luồng lỗi, không kèm chi tiết kỹ thuật
                code = 1    # ◄ Windows cần mã thoát là số
        except KeyboardInterrupt:    # ◄ người dùng nhấn Ctrl+C khi đang được hỏi mật khẩu
            print("\nĐã hủy.")
            code = 1
        except Exception:  # pylint: disable=broad-except    # ◄ lưới an toàn cuối cùng
            # Lỗi ngoài dự kiến: in ra rồi vẫn chờ Enter, nếu không cửa sổ nhấp đúp đóng ngay, không kịp đọc lỗi
            traceback.print_exc()    # ◄ in đủ tệp và dòng gây lỗi
            code = 1
    if pause:    # ◄ chạy từ trình soạn thảo hoặc từ tiến trình cha thì bỏ qua
        try:
            input("\nNhấn Enter để đóng...")    # ◄ cửa sổ nhấp đúp đứng yên cho tới khi nhấn Enter
        except EOFError:
            pass        # stdin là NUL: Windows vẫn coi là bàn phím
    # ◄ trả mã cho nơi gọi; `None` được Python hiểu là 0
    sys.exit(code)
```

**Tóm tắt luồng chạy**

- Nhấp đúp `embed_secrets.py`: Windows mở bằng Python mặc định → `run()` thấy khác `.venv_source`.
- Tiến trình cha gọi `.venv_source\Scripts\python.exe embed_secrets.py --no-pause` rồi đợi.
- Tiến trình con vào nhánh `else`, thêm `src` vào đường tìm, chạy `main()`, thoát với mã kết quả.
- Tiến trình cha nhận mã đó, chờ Enter, rồi thoát với cùng mã.

**Lưu ý khi sửa tệp này**

- Không import thư viện ngoài hay module trong `src` ở đầu tệp: Python đang chạy có thể chưa cài chúng.
- Bỏ `NO_PAUSE_FLAG` ở dòng 51 thì người dùng phải nhấn Enter hai lần.

---

## `tools/embed_secrets.py`

**Vai trò.** Công cụ chạy trên máy lập trình trước khi đóng gói exe: lấy giá trị của các khóa trong `SECRET_NAMES`, mã hóa,
rồi ghi `src/core/_embedded_secrets.py`. Người dùng sửa khối THÔNG SỐ rồi chạy tệp; không có tham số dòng lệnh. Phần việc
thật nằm ở `src/services/secret_store.py` (`create_embedded_secrets()`, `embedded_names()`, `describe()`,
`remove_embedded_secrets()`); phần khởi động do `tools/_runner.py` lo. Các bước dùng kèm ví dụ: mục 5.3 và mục 7 của
[`HUONG_DAN_KHOA_BI_MAT.md`](../HUONG_DAN_KHOA_BI_MAT.md).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import | 1–25 | Công dụng và giới hạn |
| Khối THÔNG SỐ | 27–71 | `ACTION`, `SECRET_NAMES`, `OPTIONAL_NAMES`, `USE_ENV_VALUES`, `VISIBLE_NAMES` |
| `collect_values()` | 76–103 | Lấy giá trị từ `.env` hoặc hỏi người chạy |
| `check_settings()` | 106–120 | Kiểm tra khối THÔNG SỐ |
| `show()`, `create()`, `remove()` | 123–169 | Ba việc tương ứng với `ACTION` |
| `main()` và điểm vào | 172–183 | Chọn việc theo `ACTION` |

### Dòng 1–25 — Docstring và import

```python
# ◄ mô tả này dành cho người mở tệp để sửa thông số
"""
Nhúng các KHÓA BÍ MẬT (mật khẩu hộp thư gửi mail, tài khoản dịch vụ, API key...) vào exe để người dùng cuối
không cần biết: SỬA KHỐI THÔNG SỐ bên dưới rồi CHẠY tệp này (nhấp đúp, hoặc nút Run của trình soạn thảo)
TRƯỚC khi đóng gói exe. Không phải gõ tham số dòng lệnh.

Với ACTION = "create", tệp này:
  1. Lấy GIÁ TRỊ của từng khóa trong SECRET_NAMES: từ biến môi trường / tệp .env của máy lập trình nếu có,
     còn thiếu thì hỏi. Giá trị KHÔNG bao giờ được ghi vào tệp này, nên tệp này đưa lên git được.
  2. Mã hóa tất cả bằng một khóa ngẫu nhiên mới rồi ghi src/core/_embedded_secrets.py (đã nằm trong .gitignore).
  3. Lần đóng gói exe kế tiếp, PyInstaller tự đưa tệp đó vào exe. Trong phần mềm, lấy giá trị bằng:
         from services.secret_store import get_secret
         password = get_secret("PASSWORD_EMAIL_SENDER")

GIỚI HẠN — ĐỌC KỸ: khóa giải mã buộc phải nằm trong exe, nên đây là LÀM RỐI chứ không phải bí mật tuyệt đối.
Người dùng thường, công cụ tìm chuỗi và kho git không thấy giá trị, nhưng người biết dịch ngược exe Python
vẫn lấy được. Chỉ nhúng khóa của tài khoản có QUYỀN TỐI THIỂU (hộp thư chỉ để gửi, tài khoản dịch vụ riêng),
và khi nghi bị lộ thì đổi khóa ở nơi cấp, chạy lại tệp này rồi phát hành bản mới.
Hướng dẫn đầy đủ, kể cả cách thêm một khóa mới: docs/HUONG_DAN_KHOA_BI_MAT.md.
"""
from __future__ import annotations

import getpass    # ◄ hỏi giá trị mà không hiện khi gõ
from typing import Callable, Dict, Iterable, List, Optional

# ◄ import được vì Python tự đưa thư mục chứa tệp đang chạy (`tools/`) vào đường tìm module
from _runner import run
```


Không có dòng `from services...` nào ở đầu tệp. Các import đó nằm trong từng hàm, vì chỉ sau khi `run()` đã chuyển sang
đúng Python và thêm `src` vào đường tìm thì chúng mới chạy được.

### Dòng 27–71 — Khối THÔNG SỐ

```python
# ╔════════════════════════════════════════════════════════════════════════════════════════════════════╗
# ║  THÔNG SỐ — sửa ở đây rồi chạy tệp                                                                  ║
# ╚════════════════════════════════════════════════════════════════════════════════════════════════════╝

# Việc cần làm:
#   "create"  mã hóa các khóa trong SECRET_NAMES rồi ghi tệp nhúng (ghi đè tệp cũ)
#   "show"    xem TÊN các khóa đang nhúng và nguồn đang cung cấp từng khóa trên máy này (không hiện giá trị)
#   "remove"  xóa tệp nhúng: bản exe đóng gói sau đó không mang khóa nào
# ◄ mỗi lần chạy làm đúng một việc; `main()` đọc giá trị này
ACTION = "create"

# TÊN các khóa cần nhúng: chữ IN HOA, số và gạch dưới, giống tên biến trong .env.
# Đây phải là TOÀN BỘ danh sách, vì mỗi lần chạy tệp nhúng được tạo lại từ đầu.
# Chỉ ghi TÊN ở đây, KHÔNG ghi giá trị.
# ◄ chỉ là TÊN; danh sách này đưa lên git được. Xóa một tên khỏi đây thì lần chạy sau khóa đó biến mất khỏi tệp nhúng
SECRET_NAMES = [
    # --- Gửi email: services/email_service.py tự đọc các tên này từ kho khóa ---
    "EMAIL_SERVICES",           # gmail | outlook | internal
    "EMAIL_SENDER",             # địa chỉ hộp thư gửi
    "PASSWORD_EMAIL_SENDER",    # Gmail: "Mật khẩu ứng dụng" 16 ký tự, không phải mật khẩu đăng nhập
    # --- Khóa băm mã OTP: phải giống nhau trên mọi máy dùng chung một CSDL ---
    "OTP_HMAC_KEY",    # ◄ thiếu khóa này thì `database_service.py` dùng khóa mặc định và ghi cảnh báo
    # --- Máy chủ thông báo (services/notification_service.py): bỏ dấu # nếu dùng ---
    # ◄ bốn khóa này do `NotificationServerSettings.load()` trong `notification_service.py` đọc
    # "NOTIFICATION_API_URL",
    # "NOTIFICATION_WS_URL",
    # "NOTIFICATION_USERNAME",
    # "NOTIFICATION_PASSWORD",
    # --- Khóa của bạn: thêm tên vào đây, rồi gọi get_secret("TEN_KHOA") ở nơi cần dùng ---
]

# Khóa không bắt buộc: chưa có giá trị (nhấn Enter khi được hỏi) thì bỏ qua khóa đó thay vì dừng lại.
# ◄ tên nằm ở cả `SECRET_NAMES` lẫn đây: được hỏi, nhưng được phép bỏ trống
OPTIONAL_NAMES = [
    "OTP_HMAC_KEY",
]

# True  = khóa nào đã có trong biến môi trường / tệp .env thì dùng luôn giá trị đó, chỉ hỏi những khóa còn thiếu.
# False = luôn hỏi từng khóa (dùng khi giá trị phát hành khác giá trị đang thử nghiệm trong .env).
# ◄ áp dụng cho mọi khóa trong danh sách, không chọn riêng từng khóa
USE_ENV_VALUES = True

# Tên các khóa KHÔNG nhạy cảm: khi hỏi, giá trị hiện ra lúc gõ cho dễ kiểm tra (địa chỉ máy chủ, hộp thư gửi...).
# Mọi khóa khác được hỏi kiểu mật khẩu: không hiện khi gõ.
# ◄ có tên thừa không sao: chỉ những tên cũng nằm trong `SECRET_NAMES` mới được hỏi
VISIBLE_NAMES = [
    "EMAIL_SERVICES", "EMAIL_SENDER", "SMTP_HOST", "SMTP_PORT", "SMTP_SECURITY", "SMTP_USERNAME",
    "NOTIFICATION_API_URL", "NOTIFICATION_WS_URL", "NOTIFICATION_USERNAME",
]

# ══════════════════════════════════ Hết phần thông số ══════════════════════════════════
```

### Dòng 73–103 — `collect_values()`: lấy giá trị từng khóa

```python
ACTIONS = ("create", "show", "remove")    # ◄ để kiểm tra `ACTION` gõ đúng


# ◄ các tham số sau `*` phải gọi bằng tên
def collect_values(names: Iterable[str], *, use_env: bool, optional: Iterable[str] = (),
                   # ◄ `from_env` là hàm nhận tên khóa, trả giá trị hoặc None
                   visible: Iterable[str] = (), from_env: Optional[Callable[[str], Optional[str]]] = None,
                   ask_hidden: Callable[[str], str] = getpass.getpass,    # ◄ mặc định hỏi kiểu mật khẩu
                   ask_visible: Callable[[str], str] = input) -> Dict[str, str]:    # ◄ hỏi kiểu thường, ký tự hiện ra khi gõ
    """
    Giá trị của từng khóa: lấy từ biến môi trường / .env (khi use_env), còn thiếu thì hỏi.
    Khóa bắt buộc mà để trống -> dừng kèm lời giải thích; khóa trong `optional` để trống -> bỏ qua.
    Các tham số from_env / ask_* để kiểm thử thay bằng hàm giả.
    """
    optional, visible = set(optional), set(visible)    # ◄ đổi sang tập hợp để kiểm tra "có nằm trong" nhanh và bỏ trùng
    values: Dict[str, str] = {}
    for name in names:
        # ◄ không dùng `.env` hoặc `.env` không có thì `value` là "" và sẽ được hỏi
        value = (from_env(name) or "") if (use_env and from_env is not None) else ""
        if value:
            # ◄ báo số ký tự để người chạy phát hiện giá trị bị cắt cụt mà không lộ giá trị
            print(f"  {name}: lấy từ biến môi trường / .env ({len(value)} ký tự)")
        else:
            if name in visible:
                value = ask_visible(f"  {name}: ").strip()    # ◄ bỏ khoảng trắng thừa ở hai đầu
            else:
                # ◄ không cắt khoảng trắng: dấu cách có thể là một phần của mật khẩu
                value = ask_hidden(f"  {name} (không hiện khi gõ): ")
        if value:    # ◄ có giá trị thì nhận
            values[name] = value
        elif name in optional:    # ◄ để trống mà không bắt buộc: khóa không có mặt trong tệp nhúng
            print(f"  {name}: để trống -> bỏ qua (khóa không bắt buộc)")
        else:
            # ◄ `raise SystemExit("...")`: dừng ngay kèm lời giải thích, `_runner.run()` in câu này và thoát mã 1
            raise SystemExit(f"Khóa {name} chưa có giá trị. Nhập giá trị, hoặc bỏ tên này khỏi SECRET_NAMES, "
                             "hoặc thêm nó vào OPTIONAL_NAMES.")
    return values    # ◄ chưa có gì được ghi ra đĩa ở bước này
```

### Dòng 106–133 — `check_settings()` và `show()`

```python
def check_settings() -> List[str]:    # ◄ chạy trước mọi việc, kể cả "show" và "remove"
    """Kiểm tra khối THÔNG SỐ; trả danh sách tên khóa (đã bỏ trùng, giữ thứ tự)."""
    # ◄ import muộn, sau khi `run()` đã chuẩn bị đường tìm module
    from services.secret_store import SecretStoreError, check_name  # pylint: disable=import-outside-toplevel

    if ACTION not in ACTIONS:    # ◄ gõ sai chữ thì nêu các lựa chọn đúng
        raise SystemExit(f"ACTION = {ACTION!r} không hợp lệ. Chọn một trong: {', '.join(ACTIONS)}.")
    names: List[str] = []
    for name in SECRET_NAMES:
        try:
            check_name(name)    # ◄ cùng quy tắc tên với lúc phần mềm đọc khóa
        except SecretStoreError as exc:
            raise SystemExit(f"SECRET_NAMES: {exc}") from exc    # ◄ nêu rõ sai ở `SECRET_NAMES`; `from exc` giữ lỗi gốc
        # ◄ bỏ tên trùng nhưng vẫn giữ thứ tự khai báo, để không hỏi hai lần
        if name not in names:
            names.append(name)
    return names


# ◄ việc của `ACTION = "show"`, không thay đổi gì trên đĩa
def show(names: List[str]) -> int:
    """In tên các khóa đang nhúng và nguồn đang cung cấp từng khóa trên máy này. Không in giá trị."""
    from services import secret_store  # pylint: disable=import-outside-toplevel

    embedded = secret_store.embedded_names()    # ◄ chỉ là danh sách tên
    print(f"Tệp nhúng: {secret_store.EMBEDDED_FILE}")
    print("  " + (", ".join(embedded) if embedded else "(chưa có: bản exe đóng gói lúc này không mang khóa nào)"))
    print("\nTrên máy này, phần mềm đang lấy từng khóa từ đâu:")
    # ◄ `dict.fromkeys` gộp hai danh sách, bỏ trùng, giữ thứ tự: thấy cả khóa đã nhúng nhưng không còn khai báo
    for name, source in secret_store.describe(dict.fromkeys(names + embedded)):
        print(f"  {name:<28} {source}")    # ◄ `:<28` canh trái, rộng 28 ký tự để các cột thẳng hàng
    return 0
```


Nguồn hiện ra ở `show()` là của máy lập trình. Khóa vừa nhúng nhưng cũng có trong `.env` sẽ hiện "biến môi trường / tệp
.env", vì `.env` được ưu tiên hơn. Trên máy người dùng không có `.env` thì khóa nhúng mới được dùng.

### Dòng 136–169 — `create()` và `remove()`

```python
def create(names: List[str]) -> int:    # ◄ việc của `ACTION = "create"`
    """Hỏi/lấy giá trị, mã hóa và ghi tệp nhúng."""
    from core.env import env_secret  # pylint: disable=import-outside-toplevel    # ◄ đọc `.env` và tự giải mã dạng "dpapi:..."
    from services import secret_store  # pylint: disable=import-outside-toplevel

    if not names:    # ◄ danh sách trống thì không có gì để làm
        raise SystemExit("SECRET_NAMES đang trống: chưa có khóa nào để nhúng.")
    before = secret_store.embedded_names()    # ◄ nhớ danh sách cũ trước khi ghi đè
    print("Nhập giá trị cho từng khóa:")
    # ◄ có thể dừng giữa chừng ở đây; tệp nhúng cũ vẫn còn nguyên
    values = collect_values(names, use_env=USE_ENV_VALUES, optional=OPTIONAL_NAMES, visible=VISIBLE_NAMES,
                            from_env=env_secret)
    try:
        path = secret_store.create_embedded_secrets(values)    # ◄ mã hóa, tự kiểm tra rồi ghi đè tệp nhúng
    except secret_store.SecretStoreError as exc:    # ◄ ví dụ mọi khóa đều bị bỏ trống
        raise SystemExit(f"LỖI: {exc}") from exc    # ◄ đổi thành lời dừng gọn thay vì in chi tiết kỹ thuật
    print(f"\nĐã tạo {path} (đã mã hóa, nằm trong .gitignore).")
    print("Các khóa đã nhúng: " + ", ".join(sorted(values)))    # ◄ chỉ in tên
    dropped = sorted(set(before) - set(values))    # ◄ khóa có ở lần trước nhưng lần này không còn
    # ◄ giúp phát hiện việc lỡ xóa hay lỡ bỏ trống một khóa đang được dùng
    if dropped:
        print("Không còn trong tệp nhúng so với lần trước: " + ", ".join(dropped))
    # ◄ báo trước để người phát hành không hoảng khi `update_app/tools/audit.py` in cảnh báo
    print("Bước tiếp theo: đóng gói exe như bình thường rồi phát hành. Khi phát hành, công cụ sẽ in một CẢNH BÁO "
          "nhắc rằng exe đang mang khóa đã làm rối: đó là điều mong đợi.")
    return 0


def remove() -> int:    # ◄ việc của `ACTION = "remove"`
    """Xóa tệp nhúng."""
    from services import secret_store  # pylint: disable=import-outside-toplevel

    if secret_store.remove_embedded_secrets():    # ◄ trả True nếu có tệp để xóa
        # ◄ exe đã phát hành trước đó vẫn mang khóa cũ
        print(f"Đã xóa {secret_store.EMBEDDED_FILE}. Bản exe đóng gói sau này không mang khóa nào.")
    else:
        print("Chưa có tệp nhúng nào để xóa.")
    return 0
```

### Dòng 172–183 — `main()` và điểm vào

```python
def main() -> int:
    """Làm theo ACTION ở đầu tệp."""
    names = check_settings()    # ◄ thông số sai thì dừng tại đây
    if ACTION == "show":
        return show(names)
    if ACTION == "remove":
        return remove()
    return create(names)    # ◄ chỉ còn "create" vì `check_settings()` đã loại giá trị lạ


if __name__ == "__main__":
    # ◄ không gọi `main()` trực tiếp: `run()` lo chọn Python, in lỗi và giữ cửa sổ
    run(main, __file__)
```

**Tóm tắt luồng chạy**

- Chạy tệp → `_runner.run()` chuyển sang `.venv_source` nếu cần → `main()`.
- `check_settings()` kiểm tra `ACTION` và từng tên khóa.
- `create()`: `collect_values()` lấy giá trị từ `.env`, thiếu thì hỏi.
- `create_embedded_secrets()` mã hóa bằng khóa mới, ghi `src/core/_embedded_secrets.py`.
- In danh sách khóa đã nhúng và các khóa vừa biến mất so với lần trước.

**Lưu ý khi sửa tệp này**

- Không ghi giá trị khóa vào tệp này, kể cả tạm thời: tệp nằm trong git.
- Mỗi lần chạy "create" tạo lại tệp nhúng từ đầu, không thêm vào tệp cũ. Muốn thêm một khóa thì giữ nguyên các tên cũ.
- Đừng đưa `from services...` lên đầu tệp: lệnh import chạy trước khi `src` có trong đường tìm và sẽ lỗi.

---

## `tools/embed_db_config.py`

**Vai trò.** Công cụ cùng kiểu với `embed_secrets.py`, dành cho thông số kết nối SQL Server: đọc khối THÔNG SỐ, hỏi mật
khẩu, kiểm tra, rồi ghi `src/core/_embedded_db.py`. Người dùng sửa thông số và chạy tệp trước khi đóng gói. Việc kiểm tra
dùng `settings_from_mapping()` của `src/services/db_config.py`; việc mã hóa, ghi và đọc dùng
`src/services/db_embedded_config.py`. Chọn tài khoản SQL thế nào cho an toàn: mục 4 của
[`HUONG_DAN_KHOA_BI_MAT.md`](../HUONG_DAN_KHOA_BI_MAT.md).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import | 1–26 | Công dụng và giới hạn |
| Khối THÔNG SỐ | 28–68 | Máy chủ, CSDL, cách đăng nhập, khóa cấu hình, các mục nâng cao |
| `settings_values()` | 75–85 | Gom khối THÔNG SỐ thành dict |
| `checked_values()` | 88–116 | Thêm mật khẩu và kiểm tra |
| `create()`, `show()`, `remove()` | 119–163 | Ba việc tương ứng với `ACTION` |
| `main()` và điểm vào | 166–178 | Chọn việc theo `ACTION` |

### Dòng 1–26 — Docstring và import

```python
# ◄ đọc kỹ phần GIỚI HẠN trước khi nhúng một tài khoản SQL
"""
Nhúng CẤU HÌNH KẾT NỐI CƠ SỞ DỮ LIỆU (máy chủ SQL Server, tên CSDL, tài khoản và mật khẩu) vào exe để người
dùng cuối không phải nhập gì: SỬA KHỐI THÔNG SỐ bên dưới rồi CHẠY tệp này (nhấp đúp, hoặc nút Run của trình
soạn thảo) TRƯỚC khi đóng gói exe. Không phải gõ tham số dòng lệnh.

Với ACTION = "create", tệp này hỏi mật khẩu của tài khoản SQL (không hiện khi gõ), kiểm tra thông số giống
hệt lúc phần mềm khởi động, mã hóa rồi ghi src/core/_embedded_db.py (đã nằm trong .gitignore). Lần đóng gói
exe kế tiếp, PyInstaller tự đưa tệp đó vào exe: người dùng tải exe về là phần mềm tự kết nối.
Mật khẩu KHÔNG bao giờ được ghi vào tệp này, nên tệp này đưa lên git được.

GIỚI HẠN — ĐỌC KỸ: khóa giải mã buộc phải nằm trong exe, nên đây là LÀM RỐI chứ không phải bí mật tuyệt đối:
người biết dịch ngược exe Python vẫn lấy được. Vì vậy tài khoản SQL nhúng vào exe phải có QUYỀN TỐI THIỂU
(chỉ EXECUTE các thủ tục cần dùng; không bao giờ là sa hay db_owner). Máy thuộc domain thì nên đặt
AUTH_MODE = "windows": không có mật khẩu nào trong exe.

Tệp này là lớp vỏ "sửa thông số rồi chạy" của services/db_embedded_config.py.
Hướng dẫn đầy đủ: docs/HUONG_DAN_KHOA_BI_MAT.md.
"""
from __future__ import annotations

import getpass    # ◄ hỏi mật khẩu mà không hiện khi gõ
import json    # ◄ in cấu hình cho dễ đọc
import os    # ◄ đọc biến môi trường chứa mật khẩu khi chạy tự động
from typing import Any, Callable, Dict, Mapping, Optional

from _runner import run    # ◄ phần chung: chọn Python, giữ cửa sổ
```

### Dòng 28–56 — Khối THÔNG SỐ: các mục chính

```python
# ╔════════════════════════════════════════════════════════════════════════════════════════════════════╗
# ║  THÔNG SỐ — sửa ở đây rồi chạy tệp                                                                  ║
# ╚════════════════════════════════════════════════════════════════════════════════════════════════════╝

# Việc cần làm:
#   "create"  kiểm tra thông số, hỏi mật khẩu, mã hóa rồi ghi tệp nhúng (ghi đè tệp cũ)
#   "show"    xem cấu hình đang nhúng (mật khẩu được che)
#   "remove"  xóa tệp nhúng: bản exe đóng gói sau đó sẽ hỏi người dùng cấu hình kết nối ở lần chạy đầu
# ◄ "create", "show" hoặc "remove"; mỗi lần chạy một việc
ACTION = "create"

# Máy chủ SQL Server: "TENMAY", "TENMAY\\TEN_INSTANCE", "192.168.1.10" hoặc "192.168.1.10,1433".
# Trong Python, mỗi dấu "\" phải viết thành "\\".
# ◄ để trống trong mã nguồn; chưa điền thì công cụ dừng và nhắc
SERVER = ""

# Tên cơ sở dữ liệu.
DATABASE = "DucQuanApp"    # ◄ tên CSDL của phần mềm

# Cách đăng nhập:
#   "sql"      tài khoản SQL Server (USERNAME + mật khẩu được hỏi khi chạy)
#   "windows"  dùng tài khoản Windows của người đang mở phần mềm: không có mật khẩu nào trong exe
AUTH_MODE = "sql"    # ◄ quyết định có hỏi mật khẩu hay không

# Tài khoản SQL dành riêng cho phần mềm, chỉ có quyền tối thiểu. Bỏ qua khi AUTH_MODE = "windows".
# ◄ chỉ ghi tên; mật khẩu không có chỗ nào để ghi trong tệp này, và đó là chủ ý
USERNAME = ""

# True  = KHÓA: phần mềm bỏ qua cấu hình người dùng tự nhập (%APPDATA%) và biến DB_* trong .env, đồng thời ẩn
#         liên kết "⚙ Cấu hình kết nối CSDL" ở màn hình đăng nhập.
# False = người dùng vẫn tự nhập được một cấu hình khác để ghi đè.
# ◄ ghi thành hằng `LOCKED` trong tệp nhúng; `configuration_locked()` của `db_config.py` đọc lại
LOCKED = True
```

### Dòng 58–72 — Khối THÔNG SỐ: các mục ít khi sửa, hằng số

```python
# ────────────────────────────────────── Ít khi phải sửa ──────────────────────────────────────
# Để None thì phần mềm dùng giá trị mặc định của nó (xem services/db_config.py).
# ◄ None: tự chọn ODBC Driver mới nhất trên máy người dùng
DRIVER = None                       # ví dụ "ODBC Driver 18 for SQL Server"
TRUST_SERVER_CERTIFICATE = None     # True = chấp nhận chứng chỉ tự ký của SQL Server    # ◄ mặc định hiện nay: True
CONNECT_TIMEOUT = None              # giây chờ khi mở kết nối    # ◄ mặc định: 5
QUERY_TIMEOUT = None                # giây chờ một câu truy vấn    # ◄ mặc định: 15
MAX_CONCURRENT_CONNECTIONS = None   # số kết nối đồng thời tối đa của một phần mềm    # ◄ mặc định: 4
ACQUIRE_TIMEOUT = None              # giây chờ tới lượt khi các kết nối đều đang bận    # ◄ mặc định: 10
# ◄ giúp quản trị CSDL nhận ra kết nối của phần mềm
APPLICATION_NAME = None             # tên hiện trong sys.dm_exec_sessions của SQL Server

# ══════════════════════════════════ Hết phần thông số ══════════════════════════════════

ACTIONS = ("create", "show", "remove")    # ◄ để kiểm tra `ACTION`
# Biến môi trường chứa mật khẩu khi chạy tự động, không có người gõ (giống services/db_embedded_config.py)
# ◄ chỉ đọc biến môi trường thật; công cụ không nạp tệp `.env`
PASSWORD_VARIABLE = "DB_PROVISION_PASSWORD"
```


Giá trị mặc định được lấy ngay lúc chạy công cụ và ghi luôn vào tệp nhúng (trừ `DRIVER`, để None thì không ghi). Nếu sau này
đổi mặc định trong `DatabaseSettings`, phải chạy lại công cụ thì bản exe mới mới theo.

### Dòng 75–85 — `settings_values()`

```python
# ◄ tách riêng để kiểm thử đổi thông số rồi gọi mà không cần chạy cả công cụ
def settings_values() -> Dict[str, Any]:
    """Khối THÔNG SỐ dưới dạng dict theo tên trường của cấu hình CSDL (bỏ các mục để None/trống)."""
    # ◄ tên bên trái là tên trường của `DatabaseSettings`, không phải tên hằng ở đầu tệp
    values = {
        "server": SERVER, "database": DATABASE, "auth_mode": AUTH_MODE, "username": USERNAME,
        "driver": DRIVER, "trust_server_certificate": TRUST_SERVER_CERTIFICATE,
        "connect_timeout": CONNECT_TIMEOUT, "query_timeout": QUERY_TIMEOUT,
        "max_concurrent_connections": MAX_CONCURRENT_CONNECTIONS, "acquire_timeout": ACQUIRE_TIMEOUT,
        "application_name": APPLICATION_NAME,
    }
    # ◄ bỏ khoảng trắng thừa hay gặp khi dán địa chỉ máy chủ
    return {name: value.strip() if isinstance(value, str) else value
            # ◄ bỏ mục None/trống; số 0 và False vẫn được giữ vì là giá trị có nghĩa
            for name, value in values.items() if value is not None and value != ""}
```

### Dòng 88–116 — `checked_values()`: mật khẩu và kiểm tra

```python
# ◄ `environ` và `ask_password` được kiểm thử thay bằng dữ liệu giả
def checked_values(values: Mapping[str, Any], *, environ: Optional[Mapping[str, str]] = None,
                   ask_password: Callable[[str], str] = getpass.getpass) -> Dict[str, Any]:
    """
    Thêm mật khẩu (biến môi trường DB_PROVISION_PASSWORD, không có thì hỏi) rồi kiểm tra bằng đúng bộ kiểm tra
    của phần mềm. Trả về dict đủ các trường được phép nhúng. Sai/thiếu -> dừng kèm lời giải thích.
    """
    # ◄ import muộn: chỉ chạy được sau khi `run()` thêm `src` vào đường tìm
    from services.db_config import DatabaseConfigError, settings_from_mapping  # pylint: disable=import-outside-toplevel
    from services.db_embedded_config import ALLOWED_FIELDS  # pylint: disable=import-outside-toplevel

    environ = os.environ if environ is None else environ
    values = dict(values)    # ◄ bản sao, không sửa dict của nơi gọi
    # ◄ hai mục bắt buộc; kiểm tra ở đây để câu báo nêu đúng tên hằng cần điền
    for name, label in (("server", "SERVER"), ("database", "DATABASE")):
        if not values.get(name):
            raise SystemExit(f"Chưa điền {label} ở đầu tệp embed_db_config.py.")
    mode = str(values.get("auth_mode", "sql")).lower()    # ◄ chấp nhận "SQL", "Windows" viết hoa
    if mode not in ("sql", "windows"):    # ◄ gõ sai kiểu đăng nhập
        raise SystemExit(f"AUTH_MODE = {values.get('auth_mode')!r} không hợp lệ: chọn \"sql\" hoặc \"windows\".")
    if mode == "sql":    # ◄ đăng nhập Windows thì bỏ qua hết phần mật khẩu
        if not values.get("username"):    # ◄ không có tên tài khoản thì chưa hỏi mật khẩu vội
            raise SystemExit("AUTH_MODE = \"sql\" thì phải điền USERNAME (tài khoản SQL dành riêng cho phần mềm).")
        # ◄ biến môi trường trước, không có thì hỏi; lời hỏi nêu tên tài khoản để tránh gõ nhầm mật khẩu
        values["password"] = environ.get(PASSWORD_VARIABLE) or ask_password(
            f"Mật khẩu của tài khoản SQL '{values['username']}' (không hiện khi gõ): ")
        if not values["password"]:    # ◄ nhấn Enter mà không gõ gì
            raise SystemExit("Chưa nhập mật khẩu của tài khoản SQL.")
    try:
        # ◄ kiểm tra kiểu và giá trị bằng đúng mã mà phần mềm dùng khi khởi động
        settings = settings_from_mapping(values)
    except DatabaseConfigError as exc:    # ◄ ví dụ thời gian chờ bằng 0 hoặc là chữ
        raise SystemExit(f"Thông số chưa hợp lệ: {exc}") from exc
    return {name: getattr(settings, name) for name in ALLOWED_FIELDS}    # ◄ đủ 12 trường, đã ép đúng kiểu
```


Công cụ chỉ kiểm tra thông số có hợp lệ hay không, không thử kết nối tới SQL Server. Sai mật khẩu hay sai tên máy chủ vẫn
tạo được tệp nhúng, nên cần chạy thử phần mềm trước khi phát hành.

### Dòng 119–133 — `create()`: ghi tệp nhúng

```python
def create() -> int:    # ◄ việc của `ACTION = "create"`
    """Kiểm tra thông số, hỏi mật khẩu, ghi tệp nhúng."""
    from services import db_embedded_config  # pylint: disable=import-outside-toplevel

    values = checked_values(settings_values())    # ◄ gom, hỏi mật khẩu, kiểm tra; sai thì dừng trước khi ghi
    # ◄ mã hóa và ghi đè `src/core/_embedded_db.py`
    path = db_embedded_config.create_embedded_config(values, locked=bool(LOCKED))
    # ◄ bản sao để in, mật khẩu đã che; bản gốc `values` không bị sửa
    shown = dict(values, password="********") if values.get("password") else dict(values)
    print(f"Đã tạo {path} (đã mã hóa, nằm trong .gitignore).")
    print(json.dumps({name: value for name, value in shown.items() if value is not None},    # ◄ bỏ các mục None cho gọn
                     ensure_ascii=False, indent=2))
    print("ĐÃ KHÓA: người dùng không tự cấu hình đè được." if LOCKED    # ◄ nhắc lại hậu quả của `LOCKED`
          else "Không khóa: người dùng vẫn tự nhập được cấu hình khác.")
    # ◄ cảnh báo đó do `update_app/tools/audit.py` in khi thấy module `core._embedded_db`
    print("Bước tiếp theo: đóng gói exe như bình thường rồi phát hành. Khi phát hành, công cụ sẽ in một CẢNH BÁO "
          "nhắc rằng exe đang mang mật khẩu SQL đã làm rối: đó là điều mong đợi.")
    return 0
```

### Dòng 136–163 — `show()` và `remove()`

```python
def show() -> int:    # ◄ việc của `ACTION = "show"`
    """In cấu hình đang nhúng, che mật khẩu."""
    from services import db_embedded_config  # pylint: disable=import-outside-toplevel

    try:
        values = db_embedded_config.load_embedded_config()    # ◄ giải mã trong bộ nhớ
    except db_embedded_config.EmbeddedConfigError as exc:    # ◄ tệp nhúng hỏng hoặc bị sửa tay
        raise SystemExit(f"LỖI: {exc}") from exc
    if not values:    # ◄ `{}`: chưa nhúng gì
        print("Chưa có cấu hình nhúng: bản exe đóng gói lúc này sẽ hỏi người dùng ở lần chạy đầu.")
        return 0
    if values.get("password"):    # ◄ che trước khi in
        values["password"] = "********"
    print(f"Tệp nhúng: {db_embedded_config.EMBEDDED_FILE}")
    print(json.dumps(values, ensure_ascii=False, indent=2))    # ◄ gồm cả mục `locked`
    return 0


def remove() -> int:    # ◄ việc của `ACTION = "remove"`
    """Xóa tệp nhúng."""
    from services import db_embedded_config  # pylint: disable=import-outside-toplevel

    if db_embedded_config.EMBEDDED_FILE.exists():    # ◄ có tệp mới xóa
        db_embedded_config.EMBEDDED_FILE.unlink()    # ◄ exe đã phát hành không bị ảnh hưởng
        print(f"Đã xóa {db_embedded_config.EMBEDDED_FILE}. Bản exe đóng gói sau này sẽ hỏi người dùng cấu hình.")
    else:
        print("Chưa có cấu hình nhúng nào để xóa.")
    return 0
```

### Dòng 166–178 — `main()` và điểm vào

```python
def main() -> int:
    """Làm theo ACTION ở đầu tệp."""
    if ACTION not in ACTIONS:    # ◄ gõ sai `ACTION` thì nêu các lựa chọn đúng
        raise SystemExit(f"ACTION = {ACTION!r} không hợp lệ. Chọn một trong: {', '.join(ACTIONS)}.")
    if ACTION == "show":
        return show()
    if ACTION == "remove":
        return remove()
    return create()    # ◄ trường hợp còn lại là "create"


if __name__ == "__main__":
    run(main, __file__)    # ◄ chọn đúng Python, in lỗi gọn, giữ cửa sổ
```

**Tóm tắt luồng chạy**

- Chạy tệp → `_runner.run()` → `main()` xem `ACTION`.
- `settings_values()` gom thông số; `checked_values()` lấy mật khẩu từ `DB_PROVISION_PASSWORD` hoặc hỏi, rồi kiểm tra.
- `create_embedded_config()` mã hóa, ghi `src/core/_embedded_db.py`.
- In cấu hình đã che mật khẩu và trạng thái khóa.
- Đóng gói exe; lúc chạy, `db_config.py` đọc lại cấu hình này.

**Lưu ý khi sửa tệp này**

- Thêm một thông số mới: thêm hằng ở khối THÔNG SỐ và một mục trong `settings_values()`; trường đó cũng phải có trong
  `ALLOWED_FIELDS` của `db_embedded_config.py`, nếu không nó bị bỏ qua mà không báo gì.
- Trong Python, máy chủ có tên instance phải viết hai dấu gạch chéo ngược: `"TENMAY\\SQL2022"`.
- Không thêm hằng chứa mật khẩu: tệp này nằm trong git.
