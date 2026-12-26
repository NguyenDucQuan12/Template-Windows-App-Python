# Công cụ tài liệu, cấu hình đóng gói và mã ví dụ

Nhóm này gồm những tệp không chạy trong phần mềm trên máy người dùng, nhưng giúp bạn bảo trì và phát hành nó. `kiem_tra_tai_lieu.py` báo khi bộ tài liệu này không còn khớp với mã nguồn. Hai tệp JSON là cấu hình đóng gói `DucQuan.exe` và `Updater.exe`. Hai tệp Python cuối là mã mẫu của bài hướng dẫn thêm trang, để chép vào dự án rồi sửa.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py`](kiem_tra_tai_lieu.py) | 226 | Đối chiếu các khối mã trong tài liệu với mã nguồn |
| [`assets/pyinstaller/exe_config.json`](../../assets/pyinstaller/exe_config.json) | 97 | Cấu hình auto-py-to-exe để đóng gói phần mềm chính |
| [`assets/pyinstaller/exe_config_updater.json`](../../assets/pyinstaller/exe_config_updater.json) | 73 | Cấu hình auto-py-to-exe để đóng gói `Updater.exe` |
| [`docs/vi_du/them_trang/report_window.py`](../vi_du/them_trang/report_window.py) | 108 | Trang "Báo cáo" mẫu |
| [`docs/vi_du/them_trang/test_gui_report.py`](../vi_du/them_trang/test_gui_report.py) | 73 | Kiểm thử của trang "Báo cáo" mẫu |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-26. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

Quy ước đọc: phần sau dấu `# ◄` (Python) hoặc `// ◄` (JSON) là lời giải thích của tài liệu, không có trong tệp nguồn. Tệp JSON thật không được chứa chú thích, nên đừng chép khối JSON có `// ◄` vào tệp cấu hình.

---

## `docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py`

**Vai trò.** Tài liệu trong thư mục này chép lại từng đoạn mã. Khi mã đổi, đoạn chép sẽ cũ. Tệp này đọc các tài liệu `.md`, bỏ phần chú thích `◄`, rồi so từng khối với đúng khoảng dòng của tệp nguồn. Bạn chạy nó bằng tay; `run_checks.py` của skill cũng gọi nó, nhưng ở đó tài liệu lệch chỉ được **nhắc**, không làm hỏng kết quả kiểm tra. Nó chỉ dùng thư viện chuẩn, nên không cần cài thêm gì.

**Cách dùng sau khi sửa mã** (chạy ở thư mục gốc dự án):

```powershell
.\.venv_source\Scripts\python.exe docs\giai_thich_ma_nguon\kiem_tra_tai_lieu.py              # mọi tài liệu
.\.venv_source\Scripts\python.exe docs\giai_thich_ma_nguon\kiem_tra_tai_lieu.py 02_core.md   # một tài liệu
```

| Dòng in ra | Nghĩa | Việc cần làm |
|---|---|---|
| `KHỚP HẾT.` | Không có vấn đề nào | Không cần làm gì |
| `[LỆCH SỐ DÒNG]` | Đoạn mã còn nguyên, nhưng đã dời chỗ | Đặt `TU_SUA_SO_DONG = True`, chạy một lần, rồi trả về `False` |
| `[KHÁC NỘI DUNG]` | Chính đoạn đó đã bị sửa | Chép lại đoạn mã mới vào tài liệu và viết lại chú thích |
| `[THIẾU TỆP]` | Tiêu đề cấp 2 nêu một tệp không còn trong dự án | Sửa đường dẫn ở tiêu đề, hoặc bỏ phần đó khỏi tài liệu |
| `[CHƯA GIẢI THÍCH]` | Có dòng mã không nằm trong khối nào | Thêm một khối mới cho các dòng được liệt kê |
| `[GHI CHÚ]` | Tài liệu không có khối `Dòng A–B` nào | Thường không cần làm gì; không tính là lỗi |
| `Không thấy tệp` | Gõ sai tên tài liệu | Truyền đúng tên tệp trong thư mục này |

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–20 | Cách chạy, quy ước của tài liệu, mã thoát |
| Import và ba công tắc | 21–37 | Thư viện; `TU_SUA_SO_DONG`, `KIEM_TRA_DO_PHU`, `TEP_KHONG_DOC` |
| Đường dẫn và biểu thức chính quy | 39–47 | Gốc dự án; năm mẫu nhận dạng dòng trong tài liệu |
| `Block` | 50–57 | Một khối mã đọc được từ tài liệu |
| `strip_annotations()` | 60–68 | Bỏ chú thích `◄` |
| `parse_document()` | 71–109 | Tách tài liệu thành danh sách `Block` |
| `locate()` | 112–118 | Tìm xem đoạn mã đã dời tới dòng nào |
| `first_difference()` | 121–126 | Mô tả chỗ khác nhau đầu tiên |
| `ranges()` | 129–137 | Viết gọn danh sách số dòng |
| `check()` | 140–204 | So khớp, báo tệp đã mất, tự sửa số dòng, kiểm tra độ phủ |
| `main()` | 207–222 | Đọc tham số, in kết quả, trả mã thoát |

### Dòng 1–20 — Docstring: cách chạy và quy ước của tài liệu

````python
# ◄ Docstring đầu tệp: lý do tồn tại, hai cách chạy, định dạng mà tài liệu phải theo, ý nghĩa mã thoát.
"""
Kiểm tra bộ tài liệu "giải thích mã nguồn" (các tệp .md cạnh tệp này) có còn KHỚP với mã nguồn không.

Vì sao cần: tài liệu chép lại từng đoạn mã kèm chú thích `# ◄ ...`. Khi bạn sửa mã, đoạn chép trong tài liệu
sẽ cũ đi. Chạy tệp này để biết đoạn nào đã lệch:

    python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py              kiểm tra mọi tệp .md
    python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py 01_core.md   chỉ kiểm tra một tệp

Quy ước mà tài liệu phải theo (xem README.md cùng thư mục):

    ## `src/core/env.py`                 <- tiêu đề cấp 2 có đường dẫn tệp (tính từ gốc dự án) trong dấu `
    ### Dòng 12–40 — `load_env_files()`   <- tiêu đề cấp 3 trở xuống, bắt đầu bằng "Dòng A–B"
    ```python                             <- khối mã ngay sau đó phải đúng là các dòng A..B của tệp
    value = os.environ.get(name)          # ◄ phần sau dấu "# ◄" là chú thích, được bỏ đi trước khi so
    # ◄ một dòng chỉ có chú thích cũng được bỏ đi
    ```

Kết quả: mã thoát 0 = khớp hết; 1 = có đoạn lệch (in ra tệp, dòng và chỗ khác nhau đầu tiên).
"""
````

Các dòng 4, 15 và 16 ở trên chứa sẵn dấu `◄` trong tệp nguồn: đó là ví dụ về quy ước, không phải lời giải thích của tài liệu này.

Quy ước gồm ba phần. Tiêu đề cấp 2 cho biết đang nói về **tệp nào**. Tiêu đề `Dòng A–B` cho biết **khoảng dòng nào**. Khối mã ngay sau phải đúng là các dòng đó.

Docstring nêu mã thoát 0 và 1. Chương trình còn trả mã 2 khi không thấy tài liệu được nêu tên (dòng 217). Tên `01_core.md` trong ví dụ chỉ để minh họa; tài liệu về `src/core` hiện là `02_core.md`.

### Dòng 21–37 — Import và ba công tắc ở đầu tệp

```python
from __future__ import annotations          # ◄ hoãn tính chú thích kiểu: Python không phải thực thi chúng lúc nạp tệp

import re                                   # ◄ biểu thức chính quy, để nhận ra tiêu đề, hàng rào mã và chú thích
import sys                                  # ◄ đọc tham số dòng lệnh, đặt mã thoát, đổi mã hóa của màn hình
from dataclasses import dataclass, field    # ◄ dataclass tự sinh hàm khởi tạo cho lớp chỉ chứa dữ liệu
from pathlib import Path                    # ◄ kiểu đường dẫn hướng đối tượng
from typing import Dict, List, Optional, Set, Tuple  # ◄ các kiểu dùng trong chú thích, giúp trình soạn thảo báo lỗi sớm

# ===================== THÔNG SỐ - sửa ở đây rồi chạy tệp =====================
# True: đoạn mã còn nguyên nội dung nhưng đã lệch số dòng (do bạn thêm/bớt dòng ở chỗ khác)
#       -> tự ghi lại số dòng mới vào tiêu đề "Dòng A–B" trong tài liệu.
TU_SUA_SO_DONG = False                      # ◄ công tắc 1: False = chỉ báo lệch; True = ghi thẳng số dòng mới vào tài liệu
# True: báo cả những dòng mã chưa được đoạn nào trong tài liệu giải thích.
KIEM_TRA_DO_PHU = True                      # ◄ công tắc 2: True = báo cả dòng mã chưa được giải thích
# Không mở các tệp này (tài liệu vẫn được viết về chúng, chỉ là không so tự động).
TEP_KHONG_DOC = ("src/services/email_service.py",)  # ◄ công tắc 3: các tệp nguồn không bao giờ được mở
# ==============================================================================
```

**Ba công tắc**

- **`TU_SUA_SO_DONG`**. Dùng khi bạn thêm hoặc bớt vài dòng ở đầu tệp, làm mọi khối phía sau lệch số. Đặt `True`, chạy một lần, công cụ sửa các tiêu đề `Dòng A–B`. Nó **không** sửa nội dung khối mã, không sửa bảng "Bản đồ tệp", không sửa số dòng nhắc trong đoạn văn. Xong thì trả về `False` để lần chạy sau chỉ kiểm tra, không ghi tệp.
- **`KIEM_TRA_DO_PHU`**. Để `True` thì một hàm mới thêm vào mã sẽ bị báo `[CHƯA GIẢI THÍCH]`. Đặt `False` nếu bạn chỉ muốn biết các khối đang có còn đúng không.
- **`TEP_KHONG_DOC`**. Khối thuộc các tệp này bị bỏ qua hoàn toàn: không so nội dung, không kiểm tra độ phủ. Vì vậy `KHỚP HẾT.` không nói gì về `src/services/email_service.py`; bạn phải tự đối chiếu tài liệu của tệp đó. Dấu phẩy cuối cùng bên trong ngoặc là bắt buộc: nó làm giá trị thành một tuple có một phần tử. Bỏ dấu phẩy thì giá trị chỉ còn là chuỗi, và phép `in` ở dòng 152 thành so chuỗi con.

### Dòng 39–47 — Đường dẫn gốc và năm biểu thức chính quy

```python
HERE = Path(__file__).resolve().parent      # ◄ thư mục chứa chính tệp này, cũng là nơi chứa các tài liệu .md
PROJECT_ROOT = HERE.parents[1]              # ◄ lùi hai cấp (giai_thich_ma_nguon -> docs -> gốc), nên chạy từ thư mục nào cũng đúng

FILE_HEADING = re.compile(r"^##\s+(?!#).*?`([^`\n]+)`")  # ◄ tiêu đề cấp 2; nhóm 1 là chữ nằm giữa hai dấu backtick đầu tiên
# Chữ trong dấu ` trông như đường dẫn tệp (có thư mục và đuôi tệp), dùng để nhận ra tệp đã bị đổi tên/xóa
LOOKS_LIKE_PATH = re.compile(r"^[\w.\-]+(?:/[\w.\- ]+)+\.\w+$")    # ◄ ví dụ khớp: src/core/env.py; không khớp: env.py, load_env()
# ◄ tiêu đề cấp 3-6 bắt đầu bằng "Dòng"; phần "–B" có thể thiếu khi chỉ có một dòng
BLOCK_HEADING = re.compile(r"^(#{3,6}\s+Dòng\s+)(\d+)(?:(\s*[–-]\s*)(\d+))?")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")  # ◄ hàng rào mã: từ 3 dấu backtick hoặc 3 dấu ngã trở lên
ANNOTATION = re.compile(r"\s*(?:#|--|//)\s?◄.*$")
```

`LOOKS_LIKE_PATH` đòi có ít nhất một thư mục và có đuôi tệp. Nhờ vậy, tiêu đề cấp 2 nêu một tệp đã đổi tên hoặc đã xóa vẫn được nhận ra là nói về một tệp, còn tiêu đề có tên hàm trong dấu backtick thì không.

Dòng 47, `ANNOTATION`, là mẫu nhận ra lời giải thích. Nó gồm bốn phần: khoảng trắng đứng trước; một trong ba dấu chú thích `#` (Python), `--` (SQL), `//` (JSON, JavaScript); tối đa một khoảng trắng rồi dấu `◄`; và mọi thứ còn lại tới hết dòng. Chú thích gốc không có `◄` nên không bị đụng tới.

`BLOCK_HEADING` chia tiêu đề thành bốn nhóm để dòng 185 ghép lại được khi tự sửa số. Với `### Dòng 12–40 — ...`: nhóm 1 là `### Dòng `, nhóm 2 là `12`, nhóm 3 là dấu gạch, nhóm 4 là `40`. Nhóm 3 và 4 là `None` khi tiêu đề chỉ ghi một dòng. Mẫu chấp nhận cả dấu gạch dài `–` lẫn dấu trừ `-`.

### Dòng 50–57 — `Block`: một khối mã đọc từ tài liệu

```python
@dataclass                                  # ◄ decorator: tự sinh __init__ từ các trường khai báo bên dưới
class Block:
    """Một khối mã trong tài liệu, kèm khoảng dòng mà tiêu đề của nó khai báo."""
    source: str             # Đường dẫn tệp mã nguồn (tính từ gốc dự án)
    start: int                              # ◄ dòng đầu mà tiêu đề khai báo (đếm từ 1)
    end: int                                # ◄ dòng cuối mà tiêu đề khai báo (tính cả dòng này)
    heading_index: int      # Vị trí dòng tiêu đề trong tài liệu (để sửa số dòng)
    code: List[str] = field(default_factory=list)  # ◄ các dòng mã trong khối; mỗi Block có một danh sách riêng
```

`field(default_factory=list)` tạo danh sách mới cho từng đối tượng. `@dataclass` không cho viết `code: List[str] = []`, vì khi đó mọi đối tượng sẽ dùng chung một danh sách.

### Dòng 60–68 — `strip_annotations()`: bỏ chú thích của tài liệu

```python
def strip_annotations(lines: List[str]) -> List[str]:
    """Bỏ chú thích `# ◄ ...`; dòng chỉ gồm chú thích thì bỏ cả dòng."""
    result = []                             # ◄ các dòng còn lại sau khi bỏ chú thích
    for line in lines:
        cleaned = ANNOTATION.sub("", line).rstrip()  # ◄ cắt từ dấu chú thích tới hết dòng, rồi bỏ khoảng trắng cuối dòng
        if cleaned == "" and ANNOTATION.search(line):  # ◄ cắt xong thì rỗng, mà dòng gốc có chú thích: đây là dòng chỉ để giải thích
            continue                        # ◄ bỏ hẳn, vì dòng này không có trong tệp nguồn
        result.append(cleaned)              # ◄ dòng mã thật; dòng trống có sẵn cũng được giữ để số dòng không lệch
    return result
```

Dòng 61 là docstring, tự nó có dấu `◄` để nêu ví dụ. Ví dụ đầu vào và đầu ra: `x = 1    # ◄ giải thích` thành `x = 1`; dòng `    # ◄ nói chung cho cả đoạn` biến mất; dòng trống vẫn là dòng trống.

### Dòng 71–109 — `parse_document()`: tách tài liệu thành các khối

```python
def parse_document(lines: List[str]) -> List[Block]:
    """Tìm các khối mã có tiêu đề "Dòng A–B" đứng trước, theo tệp đang được nói tới."""
    blocks: List[Block] = []                # ◄ kết quả: các khối đọc được, theo thứ tự trong tài liệu
    source: Optional[str] = None            # ◄ tệp nguồn đang được nói tới, lấy từ tiêu đề cấp 2 gần nhất
    # ◄ khoảng dòng vừa đọc ở tiêu đề "Dòng A–B", đang chờ khối mã đi theo
    pending: Optional[Tuple[int, int, int]] = None      # (start, end, vị trí tiêu đề)
    index = 0                               # ◄ vị trí đang đọc; dùng while vì khối mã làm vị trí nhảy nhiều dòng
    while index < len(lines):
        line = lines[index].rstrip("\r\n")  # ◄ bỏ ký tự xuống dòng (danh sách vào còn giữ chúng để ghi lại tệp)
        fence = FENCE.match(line)           # ◄ dòng này có mở một khối mã không?
        if fence:
            marker = fence.group(1)         # ◄ đúng chuỗi mở khối, ví dụ ba hay bốn dấu backtick
            body: List[str] = []            # ◄ nội dung bên trong khối
            index += 1                      # ◄ bước qua dòng mở khối
            while index < len(lines):       # ◄ đọc tới khi gặp hàng rào đóng, hoặc hết tài liệu
                inner = lines[index].rstrip("\r\n")
                stripped = inner.strip()
                # ◄ hàng rào đóng: chỉ gồm đúng ký tự đã mở, và dài ít nhất bằng hàng rào mở
                if stripped and set(stripped) == {marker[0]} and len(stripped) >= len(marker):
                    break                   # ◄ ra khỏi vòng trong; index đang ở dòng đóng khối
                body.append(inner)
                index += 1
            if pending and source:          # ◄ chỉ nhận khối có tiêu đề "Dòng A–B" và đã biết thuộc tệp nào
                blocks.append(Block(source, pending[0], pending[1], pending[2], body))
            pending = None                  # ◄ một tiêu đề chỉ dùng cho một khối; khối kế tiếp là ví dụ tự do
        elif line.startswith("#"):          # ◄ một tiêu đề Markdown (dòng # nằm trong khối mã đã được xử lý ở trên)
            pending = None                  # ◄ gặp tiêu đề mới thì khoảng dòng đang chờ hết hiệu lực
            file_match = FILE_HEADING.match(line)
            block_match = BLOCK_HEADING.match(line)
            if file_match:
                # ◄ chấp nhận cả đường dẫn viết bằng dấu \
                candidate = file_match.group(1).strip().replace("\\", "/")
                # Đường dẫn không còn tệp (đã đổi tên/xóa) vẫn được ghi nhận, để check() báo [THIẾU TỆP]. Bỏ qua nó
                # thì các khối bên dưới bị so nhầm với tệp đứng trước, hoặc bị bỏ qua mà không có lời báo nào.
                # ◄ Đổi tệp nguồn khi đường dẫn có thật, hoặc ít nhất trông như một đường dẫn tệp.
                if (PROJECT_ROOT / candidate).is_file() or LOOKS_LIKE_PATH.match(candidate):
                    source = candidate
            elif block_match:
                start = int(block_match.group(2))
                end = int(block_match.group(4) or start)  # ◄ tiêu đề chỉ ghi một dòng: dòng cuối bằng dòng đầu
                pending = (start, end, index)  # ◄ nhớ lại, chờ khối mã ngay sau
        index += 1                          # ◄ sang dòng kế; nếu vừa đọc xong khối thì bước qua hàng rào đóng
    return blocks
```

**Vì sao so độ dài hàng rào.** Docstring ở dòng 14 và 17 của chính tệp này chứa ba dấu backtick. Tài liệu bọc đoạn đó bằng bốn dấu, nên ba dấu bên trong không bị hiểu nhầm là dấu đóng khối.

**Đường dẫn không tồn tại.** Nếu bạn đổi tên hoặc xóa một tệp nguồn, vế sau của điều kiện ở dòng 102 vẫn nhận đường dẫn cũ làm `source`. Các khối bên dưới được gắn với đúng tệp đã mất, và `check()` in `[THIẾU TỆP]`. Đổi tên tệp nguồn thì hãy sửa luôn tiêu đề cấp 2 trong tài liệu.

Giới hạn còn lại: tệp nằm ngay ở gốc dự án (không có thư mục, ví dụ `setup.py`) không khớp `LOOKS_LIKE_PATH`. Nếu tệp như vậy bị xóa, `source` giữ nguyên tệp trước đó và các khối bị so nhầm.

### Dòng 112–118 — `locate()`: đoạn mã đã dời đi đâu

```python
def locate(code: List[str], source_lines: List[str], expected_start: int) -> Optional[int]:
    """Tìm đoạn `code` trong tệp nguồn; trả dòng bắt đầu (từ 1) gần `expected_start` nhất, không có thì None."""
    size = len(code)                        # ◄ số dòng của đoạn cần tìm
    if size == 0:                           # ◄ khối rỗng thì chỗ nào cũng "khớp", nên không tìm
        return None
    # ◄ thử mọi vị trí bắt đầu, giữ những chỗ trùng cả đoạn; pos đếm từ 0 nên cộng 1
    found = [pos + 1 for pos in range(len(source_lines) - size + 1) if source_lines[pos:pos + size] == code]
    # ◄ có nhiều chỗ giống nhau thì chọn chỗ gần số dòng cũ nhất
    return min(found, key=lambda value: abs(value - expected_start)) if found else None
```

Ví dụ: tiêu đề ghi `Dòng 20–25`, bạn thêm 3 dòng ở đầu tệp. Đoạn mã không đổi, hàm trả 23, và công cụ báo `[LỆCH SỐ DÒNG]` với khoảng 23–28. Đoạn càng ngắn càng dễ trùng ở nhiều nơi, nên sau khi tự sửa số dòng hãy xem lại các khối chỉ có một, hai dòng.

### Dòng 121–126 — `first_difference()`: chỗ khác nhau đầu tiên

```python
def first_difference(code: List[str], expected: List[str]) -> str:
    """Mô tả chỗ khác nhau đầu tiên giữa đoạn trong tài liệu và đoạn trong tệp nguồn."""
    for offset, (doc_line, src_line) in enumerate(zip(code, expected)):  # ◄ đi song song hai danh sách; zip dừng ở danh sách ngắn hơn
        if doc_line != src_line:            # ◄ tìm thấy cặp dòng đầu tiên không giống nhau
            # ◄ {!r} in cả dấu nháy và ký tự đặc biệt, nhờ vậy thấy được khác biệt về khoảng trắng
            return f"lệch ở dòng thứ {offset + 1} của khối:\n      tài liệu: {doc_line!r}\n      mã nguồn: {src_line!r}"
    # ◄ phần chung giống hệt nhau: chỉ còn khả năng thừa hoặc thiếu dòng
    return f"khối trong tài liệu có {len(code)} dòng, khoảng dòng khai báo có {len(expected)} dòng"
```

### Dòng 129–137 — `ranges()`: viết gọn danh sách số dòng

```python
def ranges(numbers: List[int]) -> str:
    """[1, 2, 3, 7, 8] -> '1–3, 7–8'."""
    parts: List[str] = []                   # ◄ mỗi phần tử là một cặp [đầu, cuối]
    for number in numbers:
        if parts and parts[-1][1] == number - 1:  # ◄ số này nối tiếp ngay sau khoảng cuối cùng
            parts[-1][1] = number           # ◄ kéo dài khoảng đó thêm một dòng
        else:
            parts.append([number, number])  # ◄ bị ngắt quãng: mở khoảng mới
    # ◄ khoảng một dòng in "7", khoảng nhiều dòng in "1–3"
    return ", ".join(f"{a}" if a == b else f"{a}–{b}" for a, b in parts)
```

Hàm chỉ để thông báo dễ đọc: một hàm 40 dòng chưa giải thích hiện là `120–159` thay vì 40 con số. Danh sách vào phải xếp tăng dần; nơi gọi duy nhất (dòng 203) bảo đảm điều đó.

### Dòng 140–172 — `check()`: đọc tài liệu và so từng khối

```python
def check(documents: List[Path]) -> int:
    """Kiểm tra các tài liệu; trả số lỗi."""
    problems = 0                            # ◄ tổng số vấn đề; 0 nghĩa là khớp hết
    covered: Dict[str, Set[int]] = {}       # ◄ tệp nguồn -> tập số dòng đã được giải thích, gộp từ mọi tài liệu
    sources: Dict[str, List[str]] = {}      # ◄ tệp nguồn -> các dòng của nó; mỗi tệp chỉ đọc đĩa một lần
    absent: Set[Tuple[str, str]] = set()        # (tài liệu, tệp nguồn không còn) đã báo
    for document in documents:
        raw = document.read_text(encoding="utf-8")
        lines = raw.splitlines(keepends=True)  # ◄ keepends=True giữ ký tự xuống dòng để ghép lại được nguyên tài liệu
        changed = False                     # ◄ tài liệu này có bị sửa số dòng không
        blocks = parse_document(lines)
        for block in blocks:
            if block.source in TEP_KHONG_DOC:  # ◄ tệp nằm trong danh sách không mở (công tắc 3)
                continue
            if block.source not in sources:  # ◄ lần đầu gặp tệp nguồn này
                if not (PROJECT_ROOT / block.source).is_file():    # ◄ tiêu đề cấp 2 nêu một tệp không còn trên đĩa
                    if (document.name, block.source) not in absent:    # ◄ cặp này chưa được báo lần nào
                        absent.add((document.name, block.source))    # ◄ nhớ lại, để tài liệu có nhiều khối cho tệp đó cũng chỉ báo một lần
                        problems += 1    # ◄ tính là một vấn đề, nên mã thoát thành 1
                        print(f"[THIẾU TỆP] {document.name}: `{block.source}` không còn trong dự án (đã đổi tên "
                              "hoặc xóa?) -> sửa đường dẫn ở tiêu đề cấp 2, hoặc bỏ phần này khỏi tài liệu")
                    continue    # ◄ không có gì để so; bỏ qua khối này
                # ◄ utf-8-sig đọc được cả tệp có BOM (ba byte đánh dấu ở đầu tệp) lẫn không có
                text = (PROJECT_ROOT / block.source).read_text(encoding="utf-8-sig")
                # ◄ bỏ khoảng trắng cuối dòng, vì phía tài liệu cũng bị bỏ
                sources[block.source] = [item.rstrip() for item in text.splitlines()]
            source_lines = sources[block.source]
            code = strip_annotations(block.code)  # ◄ đoạn trong tài liệu, đã bỏ chú thích
            expected = source_lines[block.start - 1:block.end]  # ◄ đoạn trong tệp nguồn; trừ 1 vì danh sách đếm từ 0
            # ◄ phần mở đầu dùng chung cho mọi thông báo của khối này
            where = f"{document.name}: `{block.source}` dòng {block.start}–{block.end}"
            # Vế sau dành cho tệp mà CHÍNH MÃ NGUỒN có chứa dấu "◄" (ví dụ tệp này, ở phần docstring nêu ví dụ):
            # dòng đó trong tài liệu cũng bị coi là chú thích và bị bỏ, nên so với mã nguồn đã bỏ theo cùng cách
            if code == expected or code == strip_annotations(expected):  # ◄ khớp trực tiếp, hoặc khớp sau khi bỏ dấu "◄" ở cả hai phía
                # ◄ ghi nhận các dòng này đã được giải thích
                covered.setdefault(block.source, set()).update(range(block.start, block.end + 1))
                continue                    # ◄ khối đạt, sang khối kế
```

**Tệp nguồn đã mất (dòng 155–161).** Mỗi cặp tài liệu và tệp chỉ báo một lần, dù tài liệu có hàng chục khối cho tệp đó. Tệp đã mất không được đưa vào `sources`, nên bước kiểm tra độ phủ bên dưới cũng không xét nó. Chỉ những tệp có ít nhất một khối `Dòng A–B` mới được phát hiện theo cách này.

**Vế sau của điều kiện ở dòng 170.** Dòng 168–169 là chú thích gốc nói về trường hợp này. Tệp bạn đang đọc có những dòng nguồn chứa `# ◄` (dòng 4, 15, 16 và 61). Khi đọc tài liệu, `strip_annotations()` cắt luôn phần đó, nên đoạn trong tài liệu không còn bằng nguyên văn nguồn. Bỏ dấu theo cùng cách ở phía nguồn thì hai bên lại bằng nhau. Các dòng 47 và 168 cũng có `◄`, nhưng không đứng ngay sau dấu chú thích nên không bị cắt.

Hệ quả nhỏ: phần sau `# ◄` trong các dòng đặc biệt ấy không được so. `locate()` cũng tìm trong nguồn chưa bỏ dấu, nên khi các khối đó dời chỗ, công cụ báo `[KHÁC NỘI DUNG]` chứ không báo `[LỆCH SỐ DÒNG]`.

### Dòng 173–195 — `check()`: khối không khớp, tự sửa số dòng

```python
            actual = locate(code, source_lines, block.start)  # ◄ khối không khớp: thử tìm nó ở chỗ khác trong tệp
            if actual is None:              # ◄ không còn ở đâu cả: mã đã bị sửa thật
                problems += 1
                print(f"[KHÁC NỘI DUNG] {where}\n    {first_difference(code, expected)}")
                continue                    # ◄ không ghi nhận độ phủ, nên các dòng này có thể còn bị báo lần nữa ở bước sau
            actual_end = actual + len(code) - 1  # ◄ dòng cuối mới của đoạn đã dời chỗ
            # ◄ nội dung vẫn đúng, nên các dòng ở vị trí mới được tính là đã giải thích
            covered.setdefault(block.source, set()).update(range(actual, actual_end + 1))
            if TU_SUA_SO_DONG:              # ◄ công tắc 1 đang bật: sửa thẳng tiêu đề
                heading = lines[block.heading_index]  # ◄ dòng tiêu đề trong tài liệu
                match = BLOCK_HEADING.match(heading)  # ◄ tách lại để giữ nguyên phần đầu và phần mô tả
                separator = match.group(3) or "–"  # ◄ giữ kiểu dấu gạch tác giả đã dùng; tiêu đề một dòng thì dùng "–"
                # ◄ tiêu đề vốn chỉ ghi một dòng, và nay vẫn một dòng, thì không thêm "–B"
                new_range = f"{actual}" if actual == actual_end and not match.group(4) else f"{actual}{separator}{actual_end}"
                # ◄ phần đầu + khoảng dòng mới + phần mô tả cũ (kể cả ký tự xuống dòng)
                lines[block.heading_index] = match.group(1) + new_range + heading[match.end():]
                changed = True              # ◄ đánh dấu để ghi tệp sau khi xét hết các khối
                print(f"[ĐÃ SỬA SỐ DÒNG] {where} -> {actual}–{actual_end}")
            else:
                problems += 1               # ◄ công tắc tắt: lệch số dòng được tính là một vấn đề
                print(f"[LỆCH SỐ DÒNG] {where}: nội dung đúng nhưng nay nằm ở dòng {actual}–{actual_end} "
                      "(đặt TU_SUA_SO_DONG = True để tự sửa)")
        if changed:                         # ◄ ghi một lần cho cả tài liệu, không ghi theo từng khối
            # ◄ newline="" để Python không đổi ký tự xuống dòng khi ghi
            document.write_text("".join(lines), encoding="utf-8", newline="")
        if not blocks:                      # ◄ tài liệu không theo quy ước, hoặc chỉ là bài viết: nhắc, không tính lỗi
            print(f"[GHI CHÚ] {document.name}: không có khối mã nào gắn với tiêu đề 'Dòng A–B'")
```

Khi tự sửa, khối được sửa không cộng vào `problems`. Nếu mọi thứ khác đều ổn, lần chạy đó in luôn `KHỚP HẾT.`. `read_text()` đổi `\r\n` thành `\n` lúc đọc, nên tài liệu được tự sửa sẽ được ghi lại với `\n`. Nếu tài liệu vốn dùng `\r\n`, git có thể hiện cả tệp là đã đổi.

### Dòng 197–204 — `check()`: kiểm tra độ phủ

```python
    if KIEM_TRA_DO_PHU:                     # ◄ công tắc 2
        for source, source_lines in sorted(sources.items()):  # ◄ chỉ xét những tệp nguồn có ít nhất một khối trong các tài liệu vừa đọc
            # ◄ số thứ tự các dòng có chữ mà chưa nằm trong khối nào; dòng trống được miễn
            missing = [number for number, text in enumerate(source_lines, start=1)
                       if text.strip() and number not in covered.get(source, set())]
            if missing:
                problems += 1               # ◄ tính một vấn đề cho mỗi tệp nguồn, không phải cho mỗi dòng
                print(f"[CHƯA GIẢI THÍCH] `{source}`: {len(missing)} dòng chưa có trong tài liệu: {ranges(missing)}")
    return problems                         # ◄ main() dùng số này để in kết luận và chọn mã thoát
```

Hai giới hạn cần nhớ. Một tệp nguồn **chưa có tài liệu nào nhắc tới** thì không bị báo, vì nó không có trong `sources`. Và nếu một tệp nguồn được giải thích ở hai tài liệu mà bạn chỉ kiểm tra một, phần nằm ở tài liệu kia sẽ bị báo là chưa giải thích; khi đó hãy chạy không tham số.

### Dòng 207–226 — `main()`: tham số, kết luận và mã thoát

```python
def main() -> int:
    """Điểm vào: không tham số = mọi tài liệu .md trong thư mục này; có tham số = chỉ các tệp được nêu."""
    for stream in (sys.stdout, sys.stderr):  # ◄ hai luồng in ra màn hình: kết quả và lỗi
        if stream is not None:              # ◄ có thể là None khi chạy bằng pythonw (không có cửa sổ dòng lệnh)
            stream.reconfigure(encoding="utf-8", errors="replace")  # ◄ in được tiếng Việt cả khi bảng mã của console không phải UTF-8
    names = sys.argv[1:]                    # ◄ các tham số sau tên tệp: tên tài liệu cần kiểm tra
    # README.md là trang mục lục, không chép mã nguồn nên không có gì để so
    everything = sorted(path for path in HERE.glob("*.md") if path.name != "README.md")  # ◄ mọi tài liệu .md theo thứ tự tên, trừ trang mục lục
    # ◄ có tên thì chỉ lấy các tệp đó trong thư mục này; không có thì lấy danh sách vừa lập
    documents = [HERE / name for name in names] if names else everything
    missing = [str(path) for path in documents if not path.is_file()]  # ◄ tên gõ sai, hoặc tệp đã bị đổi tên
    if missing:
        print("Không thấy tệp: " + ", ".join(missing))
        return 2                            # ◄ mã 2: gọi sai, khác với mã 1 (tài liệu lệch)
    problems = check(documents)
    # ◄ dòng kết luận mà bạn cần nhìn đầu tiên
    print(f"\nĐã kiểm tra {len(documents)} tài liệu: " + ("KHỚP HẾT." if problems == 0 else f"{problems} vấn đề."))
    return 0 if problems == 0 else 1        # ◄ 0 = đạt, 1 = có vấn đề; run_checks.py dựa vào mã này


if __name__ == "__main__":                  # ◄ chỉ chạy khi tệp được gọi trực tiếp, không chạy khi bị import
    sys.exit(main())                        # ◄ chuyển giá trị trả về thành mã thoát của tiến trình
```

**Tóm tắt luồng chạy**
- `main()` chọn danh sách tài liệu (mọi tệp `.md` trừ trang mục lục `README.md`, hoặc các tên được nêu), dừng với mã 2 nếu có tên không tồn tại.
- `check()` đọc từng tài liệu; `parse_document()` tách ra các `Block`.
- Tệp nguồn của khối không còn thì in `[THIẾU TỆP]` một lần và bỏ qua khối.
- Mỗi khối được bỏ chú thích rồi so với đúng khoảng dòng trong tệp nguồn.
- Không khớp thì `locate()` tìm chỗ mới: thấy là lệch số dòng, không thấy là khác nội dung.
- Sau cùng, `check()` liệt kê các dòng chưa có khối nào giải thích.
- `main()` in kết luận và trả mã thoát 0 hoặc 1.

**Lưu ý khi sửa tệp này**
- Đổi dấu `◄` hoặc `ANNOTATION` thì phải đổi trong mọi tài liệu cùng lúc, nếu không mọi khối đều báo khác.
- Đổi `BLOCK_HEADING` thì giữ đủ bốn nhóm; dòng 183–185 dùng chúng để ghi lại tiêu đề.
- Tham số `newline` của `Path.write_text()` có từ Python 3.10. Trên bản cũ hơn, chế độ tự sửa sẽ lỗi ở dòng 193.
- Trước khi bật `TU_SUA_SO_DONG`, hãy lưu các tài liệu đang mở trong trình soạn thảo để không bị ghi đè lẫn nhau.

---

## `assets/pyinstaller/exe_config.json`

**Vai trò.** PyInstaller gom mã Python, trình thông dịch và thư viện thành tệp `.exe` chạy được trên máy không cài Python. auto-py-to-exe là giao diện bấm nút cho PyInstaller; tệp này lưu sẵn các lựa chọn của nó. Bạn nạp tệp ở mục nhập cấu hình của auto-py-to-exe, chọn thư mục xuất là `output` của dự án, rồi bấm đóng gói. Kết quả là `DucQuan.exe`. Phần mềm không đọc tệp này lúc chạy. Các bước đầy đủ: [`HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md`](../HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md), mục 3.1.

Mỗi lựa chọn là một cặp: `optionDest` là tên lựa chọn, `value` là giá trị. auto-py-to-exe đổi các cặp thành dòng lệnh. Công tắc mang `false` thường không sinh ra tham số nào, trừ `console` (thành `--windowed`). Cấu hình này tương đương lệnh sau (rút gọn đường dẫn, `<gốc>` là thư mục dự án):

```text
pyinstaller --noconfirm --onefile --windowed --icon "<gốc>/assets/images/ico/ico.ico" --name "DucQuan"
            --add-data "<gốc>/assets/images;assets/images/"
            --add-data "<gốc>/data/update_information.json;data/"
            --add-data "<gốc>/.venv_source/Lib/site-packages/customtkinter;customtkinter/"
            --hidden-import "tkinter" ... --hidden-import "pyodbc"
            "<gốc>/src/main.py"
```

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Phiên bản, tệp vào | 1–11 | Định dạng cấu hình, `src/main.py` |
| Kiểu exe, biểu tượng, tên | 12–27 | Một tệp, không console, `DucQuan` |
| Các công tắc ít đổi | 28–59 | Dọn bộ đệm, nén, quyền quản trị... |
| Dữ liệu và thư viện đi kèm | 60–91 | `datas`, `hiddenimports` |
| Lựa chọn riêng của auto-py-to-exe | 92–97 | Giới hạn đệ quy, tham số thêm tay |

### Dòng 1–11 — Định dạng cấu hình và tệp khởi động

```json
{
 "version": "auto-py-to-exe-configuration_v1",  // ◄ nhãn định dạng do auto-py-to-exe ghi khi xuất cấu hình; giữ nguyên
 "pyinstallerOptions": [                    // ◄ danh sách lựa chọn sẽ thành tham số của PyInstaller
  {
   "optionDest": "noconfirm",               // ◄ --noconfirm: ghi đè kết quả cũ mà không hỏi lại
   "value": true                            // ◄ auto-py-to-exe luôn tự bật lựa chọn này
  },
  {
   "optionDest": "filenames",               // ◄ tệp Python chạy đầu tiên; PyInstaller lần theo import từ đây
   "value": "D:/Project/Window_App_Template/src/main.py"  // ◄ đường dẫn tuyệt đối trên máy đóng gói
  },
```

Năm đường dẫn trong tệp (dòng 10, 22, 62, 66, 90) đều là đường dẫn tuyệt đối tới `D:/Project/Window_App_Template`. Chép dự án sang thư mục hoặc máy khác thì phải sửa cả năm. `new_app.py` của skill chỉ đổi giá trị `name`, rồi in lời nhắc sửa các đường dẫn này.

### Dòng 12–27 — Một tệp, không console, biểu tượng và tên

```json
  {
   "optionDest": "onefile",                 // ◄ --onefile: gói mọi thứ vào đúng một tệp .exe
   "value": true                            // ◄ false thì ra một thư mục gồm exe và nhiều tệp đi kèm
  },
  {
   "optionDest": "console",                 // ◄ có mở cửa sổ dòng lệnh đen khi chạy hay không
   "value": false                           // ◄ false = --windowed, hợp với phần mềm giao diện
  },
  {
   "optionDest": "icon_file",               // ◄ --icon: biểu tượng của tệp .exe trong Windows Explorer
   "value": "D:/Project/Window_App_Template/assets/images/ico/ico.ico"  // ◄ phải là tệp .ico có thật trên máy đóng gói
  },
  {
   "optionDest": "name",                    // ◄ --name: tên tệp kết quả, không ghi đuôi .exe
   "value": "DucQuan"                       // ◄ cho ra DucQuan.exe
  },
```

- **`onefile`**. Khi chạy, exe giải nén nội dung vào một thư mục tạm; chương trình biết thư mục đó qua `sys._MEIPASS`. `bundle_dir()` trong `src/core/paths.py` dựa vào đúng giá trị này. Thư mục tạm không phải nơi lưu dữ liệu, nên mọi thứ cần giữ được ghi vào `%APPDATA%`. Quy trình phát hành và Updater trong tài liệu của dự án đều mô tả bản một tệp; đừng đổi sang `false` nếu chưa thử lại cả quy trình đó.
- **`console`**. Không có cửa sổ dòng lệnh thì lệnh `print()` không hiện ở đâu cho người dùng thấy. `src/logger/logger.py` chuyển `print` và lỗi vào tệp nhật ký. Khi cần tìm lỗi lúc khởi động, bạn có thể tạm đổi thành `true` để đóng gói một bản thử, nhưng đừng phát hành bản đó.
- **`name`**. Phải khớp với `exe_name` trong `data/update_information.json` (`name` thêm đuôi `.exe`). Lệch nhau thì `publish.py` dừng với thông báo `Không thấy ... trong ...`.

### Dòng 28–59 — Các công tắc thường để nguyên

```json
  {
   "optionDest": "clean_build",             // ◄ --clean: xóa bộ đệm của PyInstaller trước khi đóng gói
   "value": false                           // ◄ false = dùng lại bộ đệm, đóng gói nhanh hơn
  },
  {
   "optionDest": "strip",                   // ◄ --strip: cắt bảng ký hiệu khỏi exe và thư viện
   "value": false                           // ◄ PyInstaller ghi rõ là không nên dùng trên Windows
  },
  {
   "optionDest": "noupx",                   // ◄ --noupx: cấm nén bằng công cụ UPX
   "value": false                           // ◄ false = được nén, nhưng chỉ khi máy đóng gói có UPX
  },
  {
   "optionDest": "disable_windowed_traceback",  // ◄ tắt hộp thoại chi tiết lỗi khi bản không console bị lỗi chưa bắt
   "value": false                           // ◄ false = vẫn hiện chi tiết, dễ tìm nguyên nhân hơn
  },
  {
   "optionDest": "uac_admin",               // ◄ --uac-admin: đòi quyền quản trị mỗi lần mở
   "value": false                           // ◄ false = chạy bằng quyền người dùng thường
  },
  {
   "optionDest": "uac_uiaccess",            // ◄ --uac-uiaccess: cho ứng dụng nâng quyền làm việc với Remote Desktop
   "value": false                           // ◄ phần mềm không cần
  },
  {
   "optionDest": "argv_emulation",          // ◄ lựa chọn riêng của macOS
   "value": false                           // ◄ không liên quan tới bản Windows
  },
  {
   "optionDest": "bootloader_ignore_signals",  // ◄ bỏ qua tín hiệu hệ thống thay vì chuyển cho tiến trình con
   "value": false                           // ◄ giữ mặc định
  },
```

- **`clean_build`**. Nếu bản đóng gói có vẻ còn dùng mã hoặc thư viện cũ, đổi tạm thành `true` rồi đóng gói lại. Cấu hình của Updater luôn để `true`.
- **`noupx`**. Tên lựa chọn mang nghĩa phủ định: `false` nghĩa là **không cấm** UPX. Máy không có UPX thì không có gì được nén. Muốn mọi máy cho ra kết quả giống nhau, đặt `true`.
- **`uac_admin`**. Đổi thành `true` thì Windows hỏi quyền quản trị mỗi lần mở phần mềm. Những lệnh cần quyền này, như `DucQuan.exe --provision-db`, được chạy riêng bằng "Run as administrator", nên không cần nâng quyền cho cả phần mềm.

### Dòng 60–91 — Dữ liệu đi kèm và thư viện phải ép đóng gói

```json
  {
   "optionDest": "datas",                   // ◄ --add-data: chép tệp hoặc thư mục không phải mã Python vào exe
   // ◄ "nguồn;đích": cả thư mục ảnh, đặt lại đúng chỗ assets/images trong gói
   "value": "D:/Project/Window_App_Template/assets/images;assets/images/"
  },
  {
   "optionDest": "datas",                   // ◄ mục dữ liệu thứ hai; mỗi mục là một cặp riêng
   // ◄ chỉ MỘT tệp trong data, không lấy cả thư mục
   "value": "D:/Project/Window_App_Template/data/update_information.json;data/"
  },
  {
   "optionDest": "hiddenimports",           // ◄ --hidden-import: ép đóng gói một module dù PyInstaller không thấy import
   "value": "tkinter"                       // ◄ thư viện giao diện chuẩn của Python
  },
  {
   "optionDest": "hiddenimports",
   "value": "tkinter.ttk"                   // ◄ bảng Treeview, thanh cuộn
  },
  {
   "optionDest": "hiddenimports",
   "value": "tkinter.messagebox"            // ◄ hộp thoại thông báo mà BasePage dùng
  },
  {
   "optionDest": "hiddenimports",
   "value": "pandas"                        // ◄ thư viện xử lý bảng dữ liệu (xem ghi chú dưới)
  },
  {
   "optionDest": "hiddenimports",
   "value": "pyodbc"                        // ◄ kết nối SQL Server; đây là module nhị phân
  },
  {
   "optionDest": "datas",                   // ◄ dữ liệu của thư viện CustomTkinter
   // ◄ lấy nguyên thư mục thư viện từ môi trường ảo .venv_source, gồm cả tệp giao diện màu
   "value": "D:/Project/Window_App_Template/.venv_source/Lib/site-packages/customtkinter;customtkinter/"
  }
```

**`datas`: phần trước dấu `;` là nguồn, phần sau là thư mục đích trong gói.** Đích phải trùng đường dẫn tương đối mà mã dùng. `IMAGE` trong `src/utils/constants.py` ghi `assets\images\...`, nên đích phải là `assets/images/`. Ảnh mới đặt trong `assets/images` tự được mang theo. Tệp ở thư mục khác cần thêm một mục `datas` nữa, ví dụ:

```json
{
 "optionDest": "datas",
 "value": "D:/Project/Window_App_Template/assets/mau_excel;assets/mau_excel/"
}
```

**Vì sao chỉ lấy `update_information.json`.** Thư mục `data` có thể chứa `db_provision.json` và `backup/scheduler.json`, là các tệp có mật khẩu. Ai có tệp exe cũng lấy được dữ liệu nhúng bên trong. Đừng đổi mục này thành cả thư mục `data/`. Nếu lỡ, `update_app/tools/audit.py` sẽ dừng việc phát hành với `DỪNG PHÁT HÀNH - bản build chứa thông tin nhạy cảm`. Mục 6.5 trong `README.md` ở gốc dự án vẫn viết rằng cả thư mục `data` được đóng gói; câu đó không còn đúng với cấu hình này.

**`hiddenimports`.** PyInstaller tự tìm các lệnh `import` trong mã. Chỉ thư viện nạp động mới cần khai báo tay. Các mục ở đây là lớp bảo hiểm, thừa cũng không sai. Riêng `pandas`: tìm trong `src` không thấy lệnh import nào, nên nó được đóng gói chỉ vì dòng 82. Nếu phần mềm của bạn không dùng `pandas`, bỏ mục này (dòng 80–83) có thể làm exe nhỏ đi; đóng gói xong hãy chạy `--update-self-test` để chắc không thiếu gì.

**CustomTkinter.** Thư viện này đọc các tệp không phải mã Python (tệp giao diện màu, phông chữ) lúc chạy, nên cần được chép kèm. Đường dẫn trỏ vào `.venv_source`: đổi tên môi trường ảo thì phải sửa dòng 90.

### Dòng 92–97 — Lựa chọn riêng của auto-py-to-exe

```json
 ],                                         // ◄ hết danh sách tham số của PyInstaller
 "nonPyinstallerOptions": {                 // ◄ phần này do auto-py-to-exe tự dùng
  "increaseRecursionLimit": true,           // ◄ nâng giới hạn đệ quy lên 5000 khi phân tích cây import lớn
  "manualArguments": ""                     // ◄ tham số gõ thêm vào dòng lệnh; hiện để trống
 }
}
```

auto-py-to-exe **không lưu thư mục xuất** trong tệp cấu hình. Mỗi lần nạp, hãy xem lại ô *Output Directory*. Mặc định là thư mục `output` nằm trong thư mục mà bạn đứng khi mở auto-py-to-exe. Mở nó từ gốc dự án thì kết quả vào đúng `output`, nơi `run_publish.py` tìm (`BUILD_DIR = "../output"`).

**Tóm tắt luồng chạy**
- Mở auto-py-to-exe trong `.venv_source`, nạp tệp này, kiểm tra thư mục xuất.
- auto-py-to-exe dựng dòng lệnh rồi gọi PyInstaller với `src/main.py`.
- PyInstaller lần theo import, thêm `hiddenimports`, `datas`, biểu tượng, rồi tạo `DucQuan.exe`.
- Bạn chạy `.\output\DucQuan.exe --update-self-test`; mã thoát 0 là đủ ảnh và nạp được các trang.
- `run_publish.py` soi lại bản này rồi mới đưa lên nơi phát hành.

**Lưu ý khi sửa tệp này**
- JSON không cho phép dấu phẩy thừa sau phần tử cuối và không cho phép chú thích.
- Đường dẫn dùng dấu `/`. Muốn dùng `\` thì phải viết đôi thành `\\`.
- Đổi `name` thì đổi cả `exe_name` trong `data/update_information.json`.
- Không đưa tệp chứa mật khẩu vào `datas`. `audit.py` chặn theo tên tệp (ví dụ `email.json`, `scheduler.json`, `*client_secret*.json`) và theo các khóa có giá trị như `password`.

---

## `assets/pyinstaller/exe_config_updater.json`

**Vai trò.** Cùng định dạng với tệp trên, nhưng dùng để đóng gói `Updater.exe`: chương trình nhỏ đi kèm phần mềm, tự tải và cài bản mới. Đây là cách thứ hai. Cách thường dùng là chạy `update_app/build_exe.py` với `TARGET = "updater"`; tệp đó truyền các tham số tương đương ngay trong mã và không cần sửa đường dẫn. Dùng tệp JSON này khi bạn muốn đóng gói bằng auto-py-to-exe, với *Output Directory* đặt là `update_app\dist`, nơi công cụ phát hành tìm `Updater.exe`.

| Điểm khác với `exe_config.json` | Phần mềm chính | Updater |
|---|---|---|
| Tệp vào | `src/main.py` | `update_app/updater_entry.py` |
| `name` | `DucQuan` | `Updater` |
| `clean_build` | `false` | `true` |
| `datas` | Ảnh, cấu hình cập nhật, CustomTkinter | Không có |
| `pathex` | Không có | `update_app` |
| `hiddenimports` | `tkinter`, `pandas`, `pyodbc`... | `Crypto.Signature.eddsa` |

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Phiên bản, tệp vào | 1–11 | `update_app/updater_entry.py` |
| Kiểu exe, biểu tượng, tên | 12–27 | Một tệp, không console, `Updater` |
| Các công tắc ít đổi | 28–59 | Như tệp trên, riêng `clean_build` là `true` |
| Nơi tìm mã và thư viện chữ ký | 60–68 | `pathex`, `hiddenimports` |
| Lựa chọn riêng của auto-py-to-exe | 69–73 | Như tệp trên |

### Dòng 1–11 — Định dạng cấu hình và tệp khởi động

```json
{
 "version": "auto-py-to-exe-configuration_v1",  // ◄ cùng nhãn định dạng với exe_config.json
 "pyinstallerOptions": [                    // ◄ danh sách tham số cho PyInstaller
  {
   "optionDest": "noconfirm",               // ◄ ghi đè kết quả cũ mà không hỏi lại
   "value": true                            // ◄ luôn bật
  },
  {
   "optionDest": "filenames",               // ◄ tệp Python chạy đầu tiên của Updater
   "value": "D:/Project/Window_App_Template/update_app/updater_entry.py"  // ◄ tệp ngắn, chỉ gọi main() của updater/cli.py
  },
```

### Dòng 12–27 — Một tệp, không console, biểu tượng và tên

```json
  {
   "optionDest": "onefile",                 // ◄ gói thành đúng một tệp
   "value": true                            // ◄ nhờ vậy chỉ phải đặt một tệp cạnh DucQuan.exe
  },
  {
   "optionDest": "console",                 // ◄ có mở cửa sổ dòng lệnh hay không
   "value": false                           // ◄ false: Updater chạy ngầm, người dùng không thấy cửa sổ đen
  },
  {
   "optionDest": "icon_file",               // ◄ biểu tượng của tệp .exe
   "value": "D:/Project/Window_App_Template/assets/images/ico/ico.ico"  // ◄ dùng chung biểu tượng với phần mềm chính
  },
  {
   "optionDest": "name",                    // ◄ tên tệp kết quả
   "value": "Updater"                       // ◄ cho ra Updater.exe; phần mềm chính tìm đúng tên này
  },
```

Không nên đổi `name`. `UpdateService` trong `src/services/update_service.py` mặc định tìm `Updater.exe` trong thư mục cài đặt; không thấy thì cập nhật tự động **tắt**. Công cụ phát hành cũng lấy mặc định `dist/Updater.exe`.

### Dòng 28–59 — Các công tắc thường để nguyên

```json
  {
   "optionDest": "clean_build",             // ◄ xóa bộ đệm của PyInstaller trước khi đóng gói
   "value": true                            // ◄ true: chậm hơn một chút, chắc chắn không dính kết quả cũ
  },
  {
   "optionDest": "strip",                   // ◄ cắt bảng ký hiệu
   "value": false                           // ◄ không nên dùng trên Windows
  },
  {
   "optionDest": "noupx",                   // ◄ cấm nén bằng UPX
   "value": false                           // ◄ false = được nén nếu máy đóng gói có UPX
  },
  {
   "optionDest": "disable_windowed_traceback",  // ◄ tắt hộp thoại chi tiết lỗi của bản không console
   "value": false                           // ◄ false = vẫn hiện chi tiết
  },
  {
   "optionDest": "uac_admin",               // ◄ đòi quyền quản trị khi mở
   "value": false                           // ◄ false = chạy bằng quyền người dùng thường
  },
  {
   "optionDest": "uac_uiaccess",            // ◄ cho ứng dụng nâng quyền làm việc với Remote Desktop
   "value": false                           // ◄ Updater không cần
  },
  {
   "optionDest": "argv_emulation",          // ◄ lựa chọn riêng của macOS
   "value": false                           // ◄ không liên quan tới Windows
  },
  {
   "optionDest": "bootloader_ignore_signals",  // ◄ bỏ qua tín hiệu thay vì chuyển cho tiến trình con
   "value": false                           // ◄ giữ mặc định
  },
```

`clean_build = true` tương ứng với `--clean` trong `build_exe.py`. Vì `uac_admin` là `false`, Updater chỉ thay được tệp ở thư mục mà người dùng hiện tại có quyền ghi.

### Dòng 60–68 — Nơi tìm mã nguồn và thư viện kiểm chữ ký

```json
  {
   "optionDest": "pathex",                  // ◄ --paths: thêm thư mục để tìm module khi phân tích import
   "value": "D:/Project/Window_App_Template/update_app"  // ◄ để thấy gói updater/ mà updater_entry.py import
  },
  {
   "optionDest": "hiddenimports",           // ◄ ép đóng gói module mà PyInstaller có thể bỏ sót
   "value": "Crypto.Signature.eddsa"        // ◄ phần kiểm chữ ký Ed25519 của thư viện pycryptodome
  }
 ],
```

**Vì sao không được bỏ `Crypto.Signature.eddsa`.** `update_app/updater/signing.py` dùng module này để kiểm chữ ký của `latest.json` trước khi tin một bản mới. Chú thích trong `build_exe.py` ghi rõ: thiếu module này thì exe không kiểm được chữ ký.

### Dòng 69–73 — Lựa chọn riêng của auto-py-to-exe

```json
 "nonPyinstallerOptions": {                 // ◄ phần do auto-py-to-exe tự dùng
  "increaseRecursionLimit": true,           // ◄ nâng giới hạn đệ quy lên 5000
  "manualArguments": ""                     // ◄ không có tham số gõ thêm
 }
}
```

**Tóm tắt luồng chạy**
- Nạp tệp trong auto-py-to-exe, đặt *Output Directory* là `update_app\dist`, rồi đóng gói.
- PyInstaller đi từ `updater_entry.py`, tìm gói `updater` nhờ `pathex`, thêm module chữ ký, tạo `Updater.exe`.
- `publish.py` lấy tệp này đưa vào gói phát hành.
- Trên máy người dùng, phần mềm chính gọi `Updater.exe` để tải và cài bản mới.

**Lưu ý khi sửa tệp này**
- Ba đường dẫn tuyệt đối (dòng 10, 22, 62) phải sửa khi dự án nằm ở thư mục khác.
- Thêm thư viện nạp động cho Updater thì thêm cả ở đây lẫn trong `_pyinstaller()` của `build_exe.py`, để hai cách đóng gói cho kết quả như nhau.
- Tệp này không đóng gói `<app_name>-Setup.exe`. Việc đó chỉ `build_exe.py` làm được, vì nó phải đóng sẵn nơi tải và khóa công khai.

---

## `docs/vi_du/them_trang/report_window.py`

**Vai trò.** Trang mẫu của bài [`HUONG_DAN_THEM_TRANG_DIEU_HUONG.md`](../HUONG_DAN_THEM_TRANG_DIEU_HUONG.md): đếm số tài khoản theo quyền hạn. Bản trong `docs` không được phần mềm nạp. Bạn chép nó vào `src/gui/report_window.py`, rồi khai báo một `NavItem` trong `src/gui/navigation.py`. `tests/test_gui_doc_examples.py` chạy thử chính tệp này để ví dụ luôn hợp với mã hiện tại. Trang dựa vào `BasePage` (`src/gui/base_page.py`) và hai hàm bảng trong `src/gui/widgets.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, hằng số | 1–23 | Giới thiệu, thư viện, `NO_ROLE_TEXT` |
| `count_by_role()` | 26–40 | Phép đếm, không đụng giao diện |
| `ReportPage.__init__()` | 43–75 | Dựng thanh công cụ và bảng |
| `on_show()`, `reload()` | 77–91 | Khi nào tải và tải thế nào |
| `_show_result()`, `_show_failure()` | 93–108 | Nhận kết quả hoặc lỗi |

### Dòng 1–23 — Docstring, import và hằng số

```python
# ◄ Docstring: trang làm gì, bốn quy ước mà nó minh họa và cách chép vào dự án.
"""
Trang "Báo cáo" - VÍ DỤ MẪU của tài liệu docs/HUONG_DAN_THEM_TRANG_DIEU_HUONG.md.

Trang thống kê số tài khoản theo quyền hạn. Nó đủ nhỏ để đọc trong vài phút nhưng dùng đúng các quy ước
mà mọi trang thật cần:
  - kế thừa gui.base_page.BasePage;
  - gọi cơ sở dữ liệu ở LUỒNG NỀN bằng self.run_async(), nhận kết quả trên luồng giao diện;
  - bảng tạo bằng gui.widgets.create_table(), đổ dữ liệu bằng replace_rows();
  - hộp thoại dùng self.show_error() thay cho tkinter.messagebox.

Cách dùng: chép tệp này vào src/gui/report_window.py rồi làm theo tài liệu.
"""
import logging                              # ◄ ghi nhật ký
from collections import Counter             # ◄ từ điển chuyên để đếm: khóa chưa có thì coi như 0

import customtkinter as ctk                 # ◄ thư viện giao diện của toàn dự án

from gui.base_page import BasePage          # ◄ lớp cơ sở của mọi trang: chạy nền, hộp thoại, dọn dẹp
from gui.widgets import create_table, replace_rows  # ◄ tạo bảng và đổ dữ liệu vào bảng theo kiểu chung

logger = logging.getLogger(__name__)        # ◄ tên logger là gui.report_window sau khi chép vào src/gui

NO_ROLE_TEXT = "(chưa có quyền)"            # ◄ chữ hiện thay cho quyền rỗng; đặt tên để kiểm thử dùng lại
```

Import tính từ thư mục `src`: viết `gui.base_page`, không viết `src.gui.base_page`.

### Dòng 26–40 — `count_by_role()`: đếm tài khoản theo quyền

```python
def count_by_role(rows):
    # ◄ Docstring nêu đúng thứ tự cột của dữ liệu vào và hình dạng của kết quả.
    """
    Đếm tài khoản theo quyền hạn.

    rows: các dòng `data` của MyDatabase.get_information_all_user(), mỗi dòng là một tuple theo thứ tự
          (UserId, UserName, Email, IsActivate, ActivatedAt, Privilege, AuthVersion).
    Trả về danh sách (quyền, tổng số, số đang hoạt động), xếp theo tên quyền.
    """
    total, active = Counter(), Counter()    # ◄ hai bộ đếm riêng: tất cả tài khoản, và tài khoản đang hoạt động
    # ◄ tách từng tuple theo vị trí; tên có dấu _ ở đầu là cột không dùng, *_rest gom mọi cột còn lại
    for _user_id, _name, _email, is_active, _activated_at, role, *_rest in rows:
        role = role or NO_ROLE_TEXT         # ◄ None hoặc chuỗi rỗng thì đổi thành "(chưa có quyền)"
        total[role] += 1
        if is_active:                       # ◄ cột IsActivate
            active[role] += 1
    # ◄ xếp theo tên quyền; quyền không có ai hoạt động thì active[role] trả 0, không báo lỗi
    return [(role, total[role], active[role]) for role in sorted(total)]
```

Thứ tự cột khớp với danh sách `cols` trong `get_information_all_user()` (`src/services/database_service.py`). Thêm cột mới vào **cuối** thì `*_rest` nhận nó và hàm vẫn chạy. Chèn hoặc đổi chỗ cột ở giữa thì hàm đếm sai mà không báo lỗi.

Phép tính nằm ngoài lớp giao diện để kiểm thử được bằng một danh sách tuple, không cần mở cửa sổ.

### Dòng 43–62 — `ReportPage.__init__()`: lưới và thanh công cụ

```python
class ReportPage(BasePage):                 # ◄ BasePage là một CTkFrame, nên trang chính là một khung
    """Trang báo cáo: số tài khoản theo quyền hạn."""

    # ◄ chữ ký này khớp với create_page() trong gui/navigation.py, nơi tạo trang
    def __init__(self, parent, database_service, app_context=None):
        # ◄ tạo khung, đặt self.db, self.context và công cụ chạy nền
        super().__init__(parent, database_service, app_context=app_context)
        self._loaded = False                # ◄ đã từng tải thành công chưa; on_show() dựa vào cờ này

        # Trang chiếm trọn vùng bên phải: cột 0 giãn ngang, hàng 1 (bảng) giãn dọc
        self.grid_columnconfigure(0, weight=1)  # ◄ grid chia khung thành hàng, cột; weight=1 là phần được nhận chỗ thừa
        self.grid_rowconfigure(1, weight=1)  # ◄ chỉ hàng của bảng cao thêm khi kéo cửa sổ, thanh công cụ giữ nguyên

        # Hàng 0: tiêu đề, dòng trạng thái và nút tải lại
        toolbar = ctk.CTkFrame(self, fg_color="transparent")  # ◄ thanh công cụ không có màu nền riêng
        # ◄ "ew": kéo dài từ trái sang phải; pady=(trên, dưới)
        toolbar.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))
        ctk.CTkLabel(toolbar, text="Số tài khoản theo quyền hạn",  # ◄ tiêu đề nằm bên trái
                     font=ctk.CTkFont(size=18, weight="bold")).pack(side="left")
        # ◄ bấm nút thì gọi reload()
        self.reload_button = ctk.CTkButton(toolbar, text="Tải lại", width=100, command=self.reload)
        self.reload_button.pack(side="right")  # ◄ đặt trước nên nằm sát mép phải
        # ◄ cặp màu (giao diện sáng, giao diện tối)
        self.status_label = ctk.CTkLabel(toolbar, text="", text_color=("gray40", "gray65"))
        self.status_label.pack(side="right", padx=12)  # ◄ đặt sau nên nằm bên trái nút "Tải lại"
```

`create_page()` xem `__init__` có tham số `app_context` không rồi mới truyền. Tên ba tham số phải giữ nguyên vì chúng được truyền theo tên. `reload_button` và `status_label` được lưu vào `self` vì các hàm sau còn đổi chúng; nhãn tiêu đề thì không cần.

Trong một khung cha chỉ dùng một kiểu sắp xếp. Ở đây trang dùng `grid`, còn bên trong `toolbar` dùng `pack`; hai khung khác nhau nên không xung đột.

### Dòng 64–75 — `ReportPage.__init__()`: bảng kết quả

```python
        # Hàng 1: bảng kết quả
        table_frame = ctk.CTkFrame(self)    # ◄ khung bao quanh bảng và thanh cuộn
        # ◄ "nsew": lấp đầy cả bốn phía
        table_frame.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 16))
        table_frame.grid_columnconfigure(0, weight=1)  # ◄ cột 0 (bảng) giãn ngang, cột 1 (thanh cuộn) giữ nguyên
        table_frame.grid_rowconfigure(0, weight=1)
        self.tree, scrollbar = create_table(table_frame, [  # ◄ hàm trả bảng và thanh cuộn đã nối với nhau, chưa đặt vào khung
            ("role", "Quyền hạn", 260, "w"),  # ◄ (mã cột, tiêu đề, độ rộng, căn lề); "w" = căn trái
            ("total", "Số tài khoản", 160, "e"),  # ◄ "e" = căn phải, hợp với cột số
            ("active", "Đang hoạt động", 160, "e"),
        ])
        # ◄ nơi gọi tự đặt bảng vào lưới
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=8)
        # ◄ thanh cuộn cao bằng bảng, nằm sát bên phải
        scrollbar.grid(row=0, column=1, sticky="ns", padx=(0, 8), pady=8)
```

Độ rộng cột ghi ở tỉ lệ màn hình 100%. `create_table()` tự nhân theo tỉ lệ thật (DPI) và tự cập nhật khi cửa sổ sang màn hình khác. Hàm khởi tạo không truy vấn cơ sở dữ liệu, nên trang hiện ra ngay khi bấm nút điều hướng.

### Dòng 77–91 — `on_show()` và `reload()`: tải ở luồng nền

```python
    def on_show(self) -> None:              # ◄ App gọi hàm này mỗi lần trang được đưa ra hiển thị
        """Mỗi lần người dùng mở trang: lần đầu thì tải dữ liệu, các lần sau giữ nguyên bảng."""
        if not self._loaded:                # ◄ chưa có dữ liệu thì mới tự tải
            self.reload()

    def reload(self) -> None:
        """Tải lại dữ liệu. Truy vấn chạy ở luồng nền nên cửa sổ không bị đứng."""
        self.reload_button.configure(state="disabled")  # ◄ khóa nút để người dùng không bấm liên tiếp
        self.status_label.configure(text="Đang tải...")
        self.run_async(                     # ◄ chạy hàm ở luồng nền, rồi gọi các hàm on_... trên luồng giao diện
            # ◄ truyền chính hàm, không có dấu ngoặc: chưa gọi ở đây
            self.db.get_information_all_user,       # chạy trong luồng nền
            # ◄ nhận giá trị mà truy vấn trả về
            on_success=self._show_result,           # ba hàm dưới chạy trên luồng giao diện
            on_error=self._show_failure,    # ◄ chỉ gọi khi truy vấn ném ngoại lệ
            # ◄ luôn chạy sau cùng, nên nút không bị khóa mãi
            on_done=lambda: self.reload_button.configure(state="normal"),
        )
```

Viết `self.db.get_information_all_user()` có dấu ngoặc là sai: truy vấn chạy ngay trên luồng giao diện, cửa sổ đứng, và `run_async` nhận kết quả thay vì nhận hàm.

`_loaded` chỉ thành `True` khi tải xong. Tải lỗi thì lần mở trang sau tự thử lại. Nếu người dùng rời trang rồi quay lại **trong lúc** lần đầu còn đang tải, `on_show()` gửi thêm một truy vấn nữa. Kết quả vẫn đúng, chỉ thừa một lượt đọc. Nút bị khóa không ngăn được việc này, vì `on_show()` gọi thẳng `reload()`.

### Dòng 93–108 — Nhận kết quả hoặc lỗi

```python
    def _show_result(self, result: dict) -> None:
        """Nhận dict chuẩn của services.database_service ({'success', 'message', 'data', ...})."""
        if not result.get("success"):       # ◄ lỗi CSDL đã dự kiến: không ném ngoại lệ mà trả success=False
            self.status_label.configure(text="")  # ◄ xóa chữ "Đang tải..."
            # ◄ hộp thoại gắn với cửa sổ chính; dùng câu có sẵn trong message, thiếu thì dùng câu chung
            self.show_error("Báo cáo", result.get("message") or "Không tải được dữ liệu.")
            return                          # ◄ giữ nguyên dữ liệu cũ trong bảng
        rows = count_by_role(result.get("data") or [])  # ◄ data là None thì coi như danh sách rỗng
        replace_rows(self.tree, rows)       # ◄ xóa các dòng cũ rồi chèn dòng mới
        self._loaded = True                 # ◄ từ nay mở lại trang không tự tải nữa
        # ◄ row[1] là cột tổng số; cộng lại thành số tài khoản
        self.status_label.configure(text=f"{sum(row[1] for row in rows)} tài khoản")

    def _show_failure(self, error: BaseException) -> None:  # ◄ lỗi không lường trước, ví dụ sai trong mã của hàm chạy nền
        """Lỗi ngoài dự kiến ở luồng nền (đã được ghi nhật ký kèm traceback)."""
        # ◄ chỉ ghi tên loại lỗi; chi tiết đã được luồng nền ghi kèm traceback
        logger.error("Không tải được báo cáo: %s", type(error).__name__)
        self.status_label.configure(text="")
        # ◄ người dùng thấy câu chung, không thấy chi tiết kỹ thuật
        self.show_error("Báo cáo", "Không tải được dữ liệu. Hãy thử lại sau.")
```

Có hai đường lỗi khác nhau. `MyDatabase` tự bắt lỗi kết nối và trả `success=False`: đường này vào `_show_result()`. Ngoại lệ thoát ra khỏi hàm chạy nền thì vào `_show_failure()`. Trang phải xử lý cả hai. Nếu trang đã bị hủy, chẳng hạn khi đăng xuất, thì không hàm nào trong số này được gọi.

**Tóm tắt luồng chạy**
- Người dùng bấm mục "Báo cáo"; `create_page()` tạo `ReportPage`, rồi `App` gọi `on_show()`.
- Lần đầu, `on_show()` gọi `reload()`: khóa nút, hiện "Đang tải...", gửi truy vấn sang luồng nền.
- Luồng nền gọi `get_information_all_user()`; kết quả được chuyển về luồng giao diện.
- `_show_result()` đếm bằng `count_by_role()`, đổ bảng, hiện tổng số.
- `on_done` mở lại nút "Tải lại".

**Lưu ý khi sửa tệp này**
- Sửa tệp trong `docs/vi_du` thì sửa cả các đoạn trích trong `HUONG_DAN_THEM_TRANG_DIEU_HUONG.md`.
- Khi đã có `src/gui/report_window.py`, `test_gui_doc_examples.py` không chạy thử bản ví dụ nữa.
- Đừng gọi widget từ hàm chạy ở luồng nền; chỉ chạm vào widget trong các hàm `on_...`.

---

## `docs/vi_du/them_trang/test_gui_report.py`

**Vai trò.** Kiểm thử cho trang trên: thử phép đếm, thử đường tải thành công và thử đường lỗi. Bạn chép nó vào `tests/test_gui_report.py`. Khi chưa chép, `tests/test_gui_doc_examples.py` nạp thẳng tệp này để chạy. Kiểm thử không cần SQL Server vì dùng `FakeDatabase`, nhưng cần màn hình vì có dựng cửa sổ thật. Bài hướng dẫn: [`HUONG_DAN_THEM_TRANG_DIEU_HUONG.md`](../HUONG_DAN_THEM_TRANG_DIEU_HUONG.md), mục 10.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import | 1–15 | Cách chạy; thứ tự import bắt buộc |
| `CountByRoleTests` | 18–29 | Thử phép đếm |
| `make_page()`, `rows()` | 32–45 | Hàm phụ: dựng trang, đọc bảng |
| Kiểm thử tải lần đầu | 47–60 | Đường thành công |
| Kiểm thử lỗi CSDL | 62–73 | Đường lỗi |

### Dòng 1–15 — Docstring và import theo đúng thứ tự

```python
# ◄ Docstring: chép tệp vào đâu, vì sao tên phải có chữ "gui", lệnh chạy.
"""
Kiểm thử trang "Báo cáo" - VÍ DỤ MẪU của tài liệu docs/HUONG_DAN_THEM_TRANG_DIEU_HUONG.md.

Cách dùng: chép tệp này vào tests/test_gui_report.py (tên có chữ "gui" để run_checks.py xếp vào nhóm
kiểm thử cần màn hình), rồi chạy:

    python -m unittest tests.test_gui_report -v
"""
import unittest                             # ◄ khung kiểm thử có sẵn của Python

# Nhập tests.test_gui_smoke trước: tệp đó thêm src vào sys.path và giữ cửa sổ gốc dùng chung
from tests.test_gui_smoke import FakeDatabase, GuiTestCase  # ◄ CSDL giả lập và lớp nền có sẵn cửa sổ dùng chung

# ◄ báo pylint bỏ qua cảnh báo thứ tự import, vì thứ tự này là cố ý
# pylint: disable=wrong-import-position,wrong-import-order
from gui.report_window import NO_ROLE_TEXT, ReportPage, count_by_role  # ◄ chỉ import được sau khi dòng 12 đã thêm src vào sys.path
```

Đảo dòng 12 và 15 thì chạy riêng tệp này sẽ lỗi `ModuleNotFoundError: No module named 'gui'`. Chữ `gui` trong tên tệp làm `run_checks.py` xếp nó vào mức `full`, tức nhóm cần màn hình.

### Dòng 18–29 — `CountByRoleTests`: thử phép đếm

```python
class CountByRoleTests(unittest.TestCase):  # ◄ lớp kiểm thử thường, không mở cửa sổ
    """Phần tính toán tách khỏi giao diện nên thử được như một hàm thường, không cần cửa sổ."""

    def test_counts_total_and_active_per_role(self):  # ◄ unittest tự chạy mọi hàm có tên bắt đầu bằng test_
        rows = [                            # ◄ dữ liệu mẫu đủ bốn tình huống
            ("U1", "An", "an@example.com", True, None, "Admin", 1),  # ◄ Admin đang hoạt động
            ("U2", "Bình", "binh@example.com", False, None, "User", 1),  # ◄ User đã bị khóa: tính vào tổng, không tính vào cột hoạt động
            ("U3", "Cường", "cuong@example.com", True, None, "User", 1),  # ◄ User đang hoạt động
            ("U4", "Dung", "dung@example.com", True, None, None, 1),  # ◄ không có quyền: phải thành NO_ROLE_TEXT
        ]
        # ◄ mỗi dòng kết quả là (quyền, tổng số, đang hoạt động); "(" đứng trước chữ cái nên dòng chưa có quyền lên đầu
        self.assertEqual(count_by_role(rows), [(NO_ROLE_TEXT, 1, 1), ("Admin", 1, 1), ("User", 2, 1)])
        self.assertEqual(count_by_role([]), [])  # ◄ không có tài khoản nào thì trả danh sách rỗng, không lỗi
```

### Dòng 32–45 — `ReportPageTests`: dựng trang và đọc bảng

```python
class ReportPageTests(GuiTestCase):         # ◄ GuiTestCase cho sẵn self.root, pump(), settle()
    """Dựng trang thật trên cửa sổ dùng chung, với CSDL giả lập."""

    def make_page(self, database):          # ◄ hàm phụ dùng cho cả hai kiểm thử bên dưới
        page = ReportPage(self.root, database)  # ◄ dựng trang thật, chỉ thay phần CSDL
        page.pack(fill="both", expand=True)  # ◄ hiện trang trong cửa sổ kiểm thử
        self.addCleanup(page.destroy)       # ◄ luôn hủy trang khi kiểm thử xong, kể cả khi thất bại
        # Không bật hộp thoại thật trong lúc kiểm thử: ghi lại để kiểm tra
        self.dialogs = []                   # ◄ nơi ghi lại các hộp thoại mà trang định mở
        # ◄ thay show_error của riêng đối tượng này; hộp thoại thật sẽ chờ người bấm OK và làm kiểm thử đứng
        page.show_error = lambda title, message: self.dialogs.append((title, message))
        return page

    def rows(self, page):                   # ◄ nội dung bảng dưới dạng danh sách dòng
        # ◄ get_children() trả mã các dòng; item(..., "values") trả các ô của một dòng
        return [page.tree.item(item, "values") for item in page.tree.get_children()]
```

Trang được tạo không có `app_context`. Tham số này mặc định là `None`, và trang mẫu không dùng tới `self.context`.

### Dòng 47–60 — Mở trang lần đầu thì tải bảng ở luồng nền

```python
    def test_first_show_loads_the_table_in_the_background(self):
        database = FakeDatabase()           # ◄ có sẵn hai tài khoản: Admin đang hoạt động, User bị khóa
        page = self.make_page(database)
        page.on_show()                      # ◄ làm đúng việc App làm khi người dùng mở trang
        # ◄ kiểm tra ngay, trước khi kết quả kịp về; câu cuối hiện ra nếu thất bại
        self.assertEqual(str(page.reload_button.cget("state")), "disabled", "đang tải thì khóa nút")
        self.assertTrue(self.pump(lambda: len(self.rows(page)) == 2))  # ◄ cho giao diện chạy tới khi bảng có 2 dòng, tối đa 5 giây
        # ◄ ô đọc lại từ bảng được so dưới dạng chuỗi
        self.assertEqual(self.rows(page), [("Admin", "1", "1"), ("User", "1", "0")])
        # ◄ on_done chạy sau on_success, nên chờ riêng
        self.assertTrue(self.pump(lambda: str(page.reload_button.cget("state")) == "normal"))
        self.assertEqual(page.status_label.cget("text"), "2 tài khoản")  # ◄ nhãn trạng thái hiện tổng số

        page.on_show()      # mở lại trang: không tải lần nữa
        self.settle(0.2)                    # ◄ chờ thêm 0,2 giây, để nếu có tải thừa thì nó kịp xảy ra
        # ◄ cả hai lần mở chỉ có đúng một truy vấn
        self.assertEqual(database.calls.count("get_information_all_user"), 1)
        self.assert_no_tk_errors()          # ◄ không có lỗi nào bị Tk nuốt mất trong lúc chạy
```

**Vì sao phải dùng `pump()`.** Kiểm thử không gọi `mainloop()`, nên giao diện chỉ xử lý sự kiện khi có người gọi `root.update()`. `pump()` làm việc đó lặp lại cho tới khi điều kiện đúng, và trả `False` nếu hết giờ. Nếu dùng `time.sleep()`, kết quả từ luồng nền sẽ nằm chờ mãi trong hàng đợi.

`FakeDatabase` ngủ 0,05 giây để giả độ trễ mạng. Dòng 51 không phụ thuộc vào khoảng đó: kết quả chỉ được giao khi giao diện chạy, mà lúc ấy chưa ai gọi `pump()`.

### Dòng 62–73 — Lỗi CSDL phải tới được người dùng

```python
    def test_database_error_is_shown_to_the_user(self):
        database = FakeDatabase()
        # ◄ thay hàm truy vấn bằng hàm luôn trả lỗi, đúng dạng dict của MyDatabase thật
        database.get_information_all_user = lambda: {
            "success": False, "code": "DB_ERROR", "message": "Không kết nối được cơ sở dữ liệu.",
            "data": [], "columns": [], "records": [], "result_sets": []}
        page = self.make_page(database)     # ◄ trang nhận CSDL đã bị thay hàm
        page.reload()                       # ◄ như khi người dùng bấm "Tải lại"
        self.assertTrue(self.pump(lambda: bool(self.dialogs)))  # ◄ chờ tới khi trang mở hộp thoại
        # ◄ đúng một hộp thoại, đúng tiêu đề và đúng câu lấy từ message
        self.assertEqual(self.dialogs, [("Báo cáo", "Không kết nối được cơ sở dữ liệu.")])
        self.assertEqual(self.rows(page), [])  # ◄ bảng vẫn rỗng
        # ◄ gặp lỗi thì nút vẫn phải bấm lại được
        self.assertTrue(self.pump(lambda: str(page.reload_button.cget("state")) == "normal"))
        self.assert_no_tk_errors()          # ◄ đường lỗi cũng không được gây lỗi Tk nào
```

Kiểm thử này đi qua nhánh `success=False` của `_show_result()`. Nhánh `_show_failure()` (truy vấn ném ngoại lệ) chưa được thử. Muốn thử, thay hàm truy vấn bằng một hàm `raise RuntimeError(...)`, rồi so câu `Không tải được dữ liệu. Hãy thử lại sau.`

**Tóm tắt luồng chạy**
- Import `tests.test_gui_smoke` thêm `src` vào `sys.path`, rồi mới import trang.
- `setUpClass()` của `GuiTestCase` lấy cửa sổ gốc dùng chung; `setUp()` xóa danh sách lỗi Tk.
- Mỗi kiểm thử tạo `FakeDatabase`, dựng trang, gọi `on_show()` hoặc `reload()`.
- `pump()` chờ kết quả từ luồng nền; sau đó so bảng, nút, nhãn và hộp thoại.
- `addCleanup()` hủy trang.

**Lưu ý khi sửa tệp này**
- Trang gọi thêm `show_info` hoặc `ask_yes_no` thì cũng phải thay chúng trong `make_page()`, nếu không kiểm thử sẽ đứng chờ người bấm.
- Trang dùng hàm CSDL khác thì thêm hàm đó vào `FakeDatabase`, hoặc gán riêng như dòng 64.
- Đổi người dùng mẫu trong `FakeDatabase` thì phải sửa số liệu ở dòng 52–55.
