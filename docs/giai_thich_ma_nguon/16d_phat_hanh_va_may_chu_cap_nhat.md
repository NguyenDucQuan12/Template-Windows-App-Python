# Phát hành phiên bản và máy chủ cập nhật (update_app, update_server)

Nhóm tệp này chạy ở **phía người phát hành**, không chạy trên máy người dùng: tạo khóa ký, đóng gói `Updater.exe` và
trình cài đặt, rà bản build, ký và chép bản mới ra nơi phát hành, và (tùy chọn) phục vụ nơi đó qua HTTP. Máy người dùng
chỉ **đọc** kết quả: `latest.json` cùng chữ ký `latest.json.sig` (Ed25519), rồi tải gói zip.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`update_app/run_keygen.py`](../../update_app/run_keygen.py) | 57 | Sửa thông số rồi chạy: tạo cặp khóa ký |
| [`update_app/run_audit.py`](../../update_app/run_audit.py) | 48 | Sửa thông số rồi chạy: rà thư mục bản build |
| [`update_app/run_publish.py`](../../update_app/run_publish.py) | 96 | Sửa thông số rồi chạy: phát hành một phiên bản |
| [`update_app/launcher.py`](../../update_app/launcher.py) | 40 | Phần dùng chung: gọi `.venv_update`, giữ cửa sổ |
| [`update_app/build_exe.py`](../../update_app/build_exe.py) | 93 | Đóng gói `Updater.exe` và `<app>-Setup.exe` |
| [`update_app/tools/keygen.py`](../../update_app/tools/keygen.py) | 59 | Bộ máy tạo khóa Ed25519 |
| [`update_app/tools/publish.py`](../../update_app/tools/publish.py) | 336 | Bộ máy phát hành: kiểm tra, ký, chép |
| [`update_server/server.py`](../../update_server/server.py) | 295 | Máy chủ HTTP chỉ cho tải bản phát hành |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

**Ranh giới giữa tệp `run_*.py` và thư mục `tools/`**

| | `run_*.py`, `build_exe.py` | `tools/*.py` |
|---|---|---|
| Ai chạy | Bạn (nhấp đúp hoặc nút Run) | Được `run_*.py` gọi |
| Cấu hình | Khối `THÔNG SỐ` đầu tệp | Tham số dòng lệnh (`argparse`) |
| Python dùng | Bất kỳ Python nào trên máy | Python của `update_app/.venv_update` |
| Thư viện ngoài | Không cần | `pycryptodome`, `packaging`, `pyinstaller`... |

Tệp `run_*.py` chỉ *dịch* thông số thành danh sách tham số, rồi mở **một tiến trình Python khác** bằng `.venv_update`
để chạy bộ máy thật. Nhờ vậy bạn không phải kích hoạt môi trường ảo, cũng không phải gõ tham số.

**Thứ tự dùng:** `run_keygen.py` (một lần) → `build_exe.py` → build phần mềm chính → (`run_audit.py` nếu muốn) →
`run_publish.py`. `server.py` chỉ cần khi phát hành theo cách B.

- **Cách A:** thư mục chia sẻ (UNC), ví dụ `//may-chu/Chung/Releases`. Máy người dùng đọc tệp trực tiếp.
- **Cách B:** `update_server/server.py` phục vụ đúng thư mục đó qua `http://...`.

Tài liệu liên quan: [16a](16a_updater_loi.md) (chữ ký, bản kê khai, tệp), [16b](16b_updater_tai_cai_dat.md) (tải và áp bản
mới), [16c](16c_updater_cli_cai_dat_kiem_tra.md) (dòng lệnh Updater, cài đặt, `tools/audit.py`),
[14b](14b_update_service.md) (phần cập nhật bên trong phần mềm).

---

## `update_app/run_keygen.py`

**Vai trò.** Điểm chạy để tạo cặp khóa ký. Bạn chạy nó bằng tay, không có mã nào khác trong phần mềm gọi (chỉ bộ test
`update_app/tests/test_run_scripts.py`). Nó dựa vào `launcher.py` và gọi `tools/keygen.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Khối thông số | 20–36 | `USE_PASSPHRASE`, `OVERWRITE_EXISTING_KEY`, `KEY_FILE` |
| `build_arguments()` | 39–48 | Đổi thông số thành tham số dòng lệnh |
| `main()` | 51–53 | Gọi `tools/keygen.py` |

### Dòng 1–19 — Docstring và import

```python
# ◄ docstring: hướng dẫn dùng, nơi ra kết quả và cảnh báo giữ khóa
"""
Tạo cặp khóa ký phát hành: xem lại KHỐI THÔNG SỐ bên dưới rồi CHẠY tệp này (nhấp đúp, hoặc nút Run của trình
soạn thảo). Làm MỘT lần cho cả vòng đời của mỗi phần mềm.

Kết quả nằm trong update_app/keys:
- private_key.pem : khóa BÍ MẬT, dùng để ký mỗi bản phát hành. Sao lưu ra nơi an toàn, không đưa lên git,
                    không gửi cho ai. Mất khóa này thì các máy đã cài không nhận bản mới nữa.
- public_key.txt  : khóa công khai, tools/publish.py tự ghi vào gói; không phải chép tay.

Tệp chạy được bằng bất kỳ Python nào trên máy (tự dùng .venv_update để gọi tools/keygen.py).
Khóa dùng để làm gì: docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md mục 1.3; giữ khóa, mất hoặc lộ khóa thì sao: mục 10.
"""
from __future__ import annotations    # ◄ cho phép viết kiểu dữ liệu mà Python chưa cần tính ngay lúc nạp tệp

import os    # ◄ để ghép và chuẩn hóa đường dẫn
from typing import List, Sequence    # ◄ kiểu dùng trong chữ ký hàm

# ◄ ba thứ dùng chung: thư mục update_app, hàm gọi .venv_update, hàm chạy có chờ Enter
from launcher import ROOT, call_venv, run

```

`from launcher import ...` chạy được vì Python tự thêm thư mục chứa tệp đang chạy (`update_app`) vào đường tìm module.

### Dòng 20–36 — Khối thông số tạo khóa

```python
# ╔════════════════════════════════════════════════════════════════════════════════════════════════════╗
# ║  THÔNG SỐ TẠO KHÓA — sửa ở đây rồi chạy tệp                                                         ║
# ╚════════════════════════════════════════════════════════════════════════════════════════════════════╝

# True = hỏi một mật khẩu để bảo vệ tệp khóa bí mật (khuyên dùng). Mỗi lần phát hành sẽ phải nhập lại mật khẩu này.
# False = khóa không có mật khẩu: ai chép được tệp private_key.pem là ký được bản phát hành.
USE_PASSPHRASE = True    # ◄ True thì tools/keygen.py hỏi mật khẩu hai lần

# True = GHI ĐÈ khóa đang có. NGUY HIỂM: mọi máy đã cài chỉ tin khóa cũ, nên sẽ không nhận bản mới nữa và phải
# cài lại từng máy bằng Setup.exe. Chỉ bật khi mất khóa, lộ khóa hoặc chưa máy nào cài; xong đặt lại False.
OVERWRITE_EXISTING_KEY = False    # ◄ để False; True là thay khóa, các máy đã cài sẽ không tin bản mới

# Nơi ghi khóa bí mật. "" = update_app/keys/private_key.pem (public_key.txt nằm cùng thư mục).
# Đường dẫn tương đối được tính từ thư mục update_app.
KEY_FILE = ""    # ◄ chuỗi rỗng = dùng vị trí mặc định keys/private_key.pem

# ══════════════════════════════════ Hết phần thông số ══════════════════════════════════
```

**Cảnh báo.** Nếu `USE_PASSPHRASE = True` nhưng bạn chỉ nhấn Enter ở cả hai lần hỏi, khóa được lưu **không mật khẩu** mà
không có thông báo nào (xem phần `tools/keygen.py`).

Nếu đổi `KEY_FILE`, `run_publish.py` cũng phải trỏ `KEY_FILE` tới đó. Riêng `build_exe.py` luôn đọc
`keys/public_key.txt`, nên bạn phải chép `public_key.txt` mới về thư mục `keys`.

### Dòng 39–57 — `build_arguments()`, `main()` và điểm chạy

```python
def build_arguments() -> List[str]:
    """Đổi các thông số ở đầu tệp thành tham số cho tools/keygen.py."""
    arguments = []    # ◄ danh sách tham số sẽ truyền cho tools/keygen.py
    if USE_PASSPHRASE:
        arguments.append("--passphrase")    # ◄ cờ yêu cầu hỏi mật khẩu
    if OVERWRITE_EXISTING_KEY:
        arguments.append("--force")    # ◄ cờ cho phép ghi đè khóa cũ
    if KEY_FILE.strip():    # ◄ chỉ truyền --out khi bạn có ghi đường dẫn khác
        # ◄ đường dẫn tương đối tính từ update_app; đường dẫn tuyệt đối được giữ nguyên (đặc tính của os.path.join)
        arguments += ["--out", os.path.normpath(os.path.join(str(ROOT), KEY_FILE.strip()))]
    return arguments


def main(argv: Sequence[str]) -> int:
    """Gọi tools/keygen.py bằng .venv_update. Tham số gõ thêm trên dòng lệnh (nếu có) được chuyển tiếp nguyên văn."""
    # ◄ argv (gõ thêm trên dòng lệnh) đứng sau nên thắng giá trị cùng tên đứng trước; trả mã thoát của keygen.py
    return call_venv(str(ROOT / "tools" / "keygen.py"), *build_arguments(), *argv)


if __name__ == "__main__":    # ◄ chỉ chạy khi mở trực tiếp tệp, không chạy khi test import
    run(main)    # ◄ run() lo việc thoát và chờ Enter
```

**Tóm tắt luồng chạy**
- `run(main)` → `main()` → `build_arguments()` → `call_venv()` mở `.venv_update\Scripts\python.exe tools/keygen.py ...`
- `keygen.py` hỏi mật khẩu (nếu bật), ghi `private_key.pem` và `public_key.txt`.
- Nhấp đúp thì cửa sổ chờ Enter rồi đóng.

**Lưu ý khi sửa tệp này**
- Dùng xong `OVERWRITE_EXISTING_KEY = True` thì đặt lại `False` ngay.

## `update_app/run_audit.py`

**Vai trò.** Cho phép rà riêng một thư mục build để tìm mật khẩu hoặc khóa bị đóng gói nhầm. Bộ rà thật là
`tools/audit.py` (giải thích ở [16c](16c_updater_cli_cai_dat_kiem_tra.md)). `tools/publish.py` cũng tự gọi bộ rà này
trước khi phát hành, nên tệp này chỉ để kiểm tra sớm.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| `BUILD_DIR` | 27 | Thư mục cần soi |
| `build_arguments()` | 32–39 | Kiểm tra thư mục tồn tại |
| `main()` | 42–44 | Gọi `tools/audit.py` |

### Dòng 1–20 — Docstring và import

```python
# ◄ docstring: mục đích và ý nghĩa hai mức LỖI / CẢNH BÁO
"""
Soi bản build xem có lỡ đóng gói mật khẩu, khóa hay tệp cấu hình nhạy cảm không: sửa BUILD_DIR bên dưới rồi
CHẠY tệp này (nhấp đúp, hoặc nút Run của trình soạn thảo).

run_publish.py luôn tự làm bước này trước khi phát hành; tệp này dành cho lúc muốn kiểm tra riêng, ví dụ ngay
sau khi build, hoặc sau khi nhúng cấu hình CSDL / khóa bí mật vào exe.

- "LỖI"      : tệp/giá trị không được phép nằm trong gói -> run_publish.py sẽ DỪNG phát hành.
- "CẢNH BÁO" : exe có nhúng cấu hình đã làm rối (mật khẩu SQL, khóa bí mật của ứng dụng). Vẫn phát hành được,
               nhưng người dịch ngược exe lấy được giá trị, nên tài khoản tương ứng phải có quyền tối thiểu.

Tệp chạy được bằng bất kỳ Python nào trên máy (tự dùng .venv_update để gọi tools/audit.py).
"""
from __future__ import annotations    # ◄ hoãn việc tính kiểu dữ liệu

import os    # ◄ để ghép đường dẫn và kiểm tra thư mục
from typing import List, Sequence

from launcher import ROOT, call_venv, run    # ◄ phần dùng chung của các tệp run_*

```

### Dòng 21–48 — Thông số, `build_arguments()`, `main()`

```python
# ╔════════════════════════════════════════════════════════════════════════════════════════════════════╗
# ║  THÔNG SỐ — sửa ở đây rồi chạy tệp                                                                  ║
# ╚════════════════════════════════════════════════════════════════════════════════════════════════════╝

# Thư mục chứa bản build cần soi (cùng giá trị với BUILD_DIR trong run_publish.py).
# Đường dẫn tương đối được tính từ thư mục update_app.
BUILD_DIR = "../output"    # ◄ mặc định là thư mục output cạnh update_app

# ══════════════════════════════════ Hết phần thông số ══════════════════════════════════


def build_arguments() -> List[str]:
    """Đổi thông số ở đầu tệp thành tham số cho tools/audit.py."""
    if not BUILD_DIR.strip():    # ◄ để trống thì dừng ngay với lời nhắc rõ ràng
        # ◄ SystemExit mang chuỗi: run() in chuỗi ra và thoát mã 1
        raise SystemExit("Chưa điền BUILD_DIR ở đầu tệp run_audit.py.")
    # ◄ đổi thành đường dẫn đầy đủ, gọn
    build_dir = os.path.normpath(os.path.join(str(ROOT), BUILD_DIR.strip()))
    if not os.path.isdir(build_dir):    # ◄ kiểm tra sớm, tránh rà một thư mục không có (dễ tưởng là "sạch")
        raise SystemExit(f"Không thấy thư mục build {build_dir}. Build phần mềm trước, hoặc sửa BUILD_DIR.")
    return [build_dir]    # ◄ tools/audit.py chỉ cần một tham số là thư mục


def main(_argv: Sequence[str]) -> int:
    """Gọi tools/audit.py bằng .venv_update; mã thoát 1 nếu có lỗi."""
    # ◄ không chuyển tiếp argv (tham số tên _argv nghĩa là cố ý bỏ qua)
    return call_venv(str(ROOT / "tools" / "audit.py"), *build_arguments())


if __name__ == "__main__":
    run(main)    # ◄ chạy, rồi thoát với mã của audit.py
```

**Tóm tắt luồng chạy**
- `run(main)` → `build_arguments()` kiểm tra `BUILD_DIR` → `call_venv()` chạy `tools/audit.py <thư mục>`.
- Mã thoát khác 0 nghĩa là có LỖI, hoặc bộ rà không chạy được.

**Lưu ý khi sửa tệp này**
- Giữ `BUILD_DIR` giống `run_publish.py`, nếu không bạn rà một thư mục rồi phát hành thư mục khác.

## `update_app/run_publish.py`

**Vai trò.** Tệp bạn sửa và chạy mỗi lần ra bản mới. Nó đổi khối thông số thành tham số cho `tools/publish.py`. Chỉ
người chạy bằng tay (hoặc máy tự động) và bộ test dùng nó.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Khối thông số | 15–62 | Phiên bản, nơi build, nơi phát hành, các công tắc |
| `_path()` | 65–67 | Đường dẫn tương đối → đầy đủ |
| `build_arguments()` | 70–87 | Dịch thông số thành tham số |
| `main()` | 90–92 | Gọi `tools/publish.py` |

### Dòng 1–14 — Docstring và import

```python
# ◄ docstring: cách dùng
"""
Phát hành phiên bản mới: SỬA KHỐI THÔNG SỐ ngay bên dưới rồi CHẠY tệp này (nhấp đúp, hoặc nút Run của trình
soạn thảo). Không phải gõ tham số dòng lệnh.

Tệp chạy được bằng bất kỳ Python nào trên máy: nó tự gọi công cụ thật (tools/publish.py) bằng môi trường ảo
.venv_update. Hướng dẫn từng bước: docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md và docs/HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md.
"""
from __future__ import annotations    # ◄ hoãn việc tính kiểu dữ liệu

import os    # ◄ để ghép đường dẫn
from typing import List, Sequence

from launcher import ROOT, call_venv, run    # ◄ phần dùng chung: thư mục gốc, gọi .venv_update, chạy có chờ Enter

```

### Dòng 15–43 — Thông số hay phải sửa

```python
# ╔════════════════════════════════════════════════════════════════════════════════════════════════════╗
# ║  THÔNG SỐ PHÁT HÀNH — sửa ở đây rồi chạy tệp                                                        ║
# ╚════════════════════════════════════════════════════════════════════════════════════════════════════╝

# Số phiên bản. "" = tự tăng số cuối của bản đang phát hành (0.0.20 -> 0.0.21).
# Ghi rõ khi muốn nhảy số ("1.0.0") hoặc ra bản thử ("1.1.0b1"). Số mới luôn phải LỚN HƠN bản đang phát hành.
VERSION = ""    # ◄ rỗng = tự tăng số cuối

# Thư mục chứa bản build của phần mềm chính (trong đó phải có <exe_name>, ví dụ DucQuan.exe).
# Đường dẫn tương đối được tính từ thư mục update_app. Dùng dấu "/" để khỏi phải viết "\\".
BUILD_DIR = "../output"    # ◄ kết quả build của phần mềm chính

# Nơi phát hành NHÌN TỪ MÁY NÀY, tức nơi công cụ GHI tệp vào. Ví dụ:
#   "//MAYCHU/releases"            thư mục chung trên máy chủ tệp (cách A)
#   "D:/update_server/releases"    thư mục của máy chủ cập nhật khi nó chạy ngay trên máy này (cách B)
# Máy người dùng ĐỌC cùng thư mục đó qua địa chỉ "server" trong data/update_information.json.
# ◄ nơi công cụ GHI tệp; máy người dùng đọc cùng nơi đó theo "server" trong cấu hình
RELEASE_ROOT = "//172.16.33.123/Quan_AIX/Releases"

# Ghi chú phát hành (người dùng không thấy; hiện trong latest.json và trang chủ của máy chủ cập nhật).
# "" = được hỏi khi chạy.
NOTES = ""    # ◄ rỗng = hỏi khi chạy (chỉ hỏi được khi có bàn phím)

# True = bản vá khẩn: phần mềm đang mở báo trước 2 phút rồi tự khởi động lại để cài.
# Phát hành xong nhớ đặt lại False, nếu không bản sau cũng bắt mọi máy khởi động lại.
FORCE_RESTART = False    # ◄ bản vá khẩn; dùng xong đặt lại False

# True = in bảng tóm tắt rồi hỏi "Phát hành? [y/N]". Đặt False khi chạy tự động, không có người trông.
CONFIRM = True    # ◄ hỏi xác nhận trước khi phát hành

```

`RELEASE_ROOT` đang ghi một thư mục chia sẻ thật trong mạng nội bộ (`//<máy chủ>/<thư mục>`); phần mềm mới phải đổi nó.
`RELEASE_ROOT` (nơi **ghi**) và `server` trong `data/update_information.json` (nơi **đọc**) phải cùng chỉ một thư mục.

**Cảnh báo về `CONFIRM`.** Câu hỏi "Phát hành?" chỉ hiện khi chương trình có bàn phím (`stdin.isatty()`). Nếu trình soạn
thảo chạy tệp trong khung không nhận bàn phím, `tools/publish.py` phát hành **luôn** dù `CONFIRM = True`.

### Dòng 44–64 — Thông số ít khi sửa

```python
# ────────────────────────────────────── Ít khi phải sửa ──────────────────────────────────────

# True = chạy thử "<exe_name> --update-self-test" trước khi phát hành, và yêu cầu Updater trên máy người dùng
# chạy thử lại sau khi thay tệp. Chỉ đặt False cho bản build cũ chưa hỗ trợ cờ này.
SELF_TEST = True    # ◄ thử bản build ở máy này và yêu cầu Updater thử lại ở máy người dùng

# True = kèm Updater.exe vào gói, nên Updater trên máy người dùng cũng được cập nhật.
INCLUDE_UPDATER = True    # ◄ kèm Updater.exe để chính Updater cũng được cập nhật

# True = chép <app_name>-Setup.exe ra nơi phát hành để cài cho máy mới.
COPY_SETUP = True    # ◄ chép trình cài đặt ra nơi phát hành cho máy mới

# Để "" thì dùng vị trí mặc định ghi trong chú thích. Đường dẫn tương đối được tính từ thư mục update_app.
CONFIG_FILE = ""        # mặc định: ../data/update_information.json    # ◄ nơi tải, tên app, tên exe
KEY_FILE = ""           # mặc định: keys/private_key.pem    # ◄ khóa bí mật dùng để ký
UPDATER_EXE = ""        # mặc định: dist/Updater.exe    # ◄ bộ cập nhật đã đóng gói
SETUP_EXE = ""          # mặc định: dist/<app_name>-Setup.exe    # ◄ trình cài đặt đã đóng gói

# ══════════════════════════════════ Hết phần thông số ══════════════════════════════════


```

### Dòng 65–88 — `_path()` và `build_arguments()`

```python
def _path(value: str) -> str:
    """Đường dẫn tuyệt đối; đường dẫn tương đối được tính từ thư mục update_app."""
    # ◄ tương đối thì ghép sau update_app; tuyệt đối hoặc UNC (//máy/thư mục) thì join giữ nguyên phần sau
    return os.path.normpath(os.path.join(str(ROOT), value.strip()))


def build_arguments() -> List[str]:
    """Đổi các thông số ở đầu tệp thành tham số cho tools/publish.py."""
    for value, name in ((BUILD_DIR, "BUILD_DIR"), (RELEASE_ROOT, "RELEASE_ROOT")):    # ◄ hai thông số bắt buộc
        if not value.strip():
            # ◄ dừng sớm với tên thông số còn thiếu
            raise SystemExit(f"Chưa điền {name} ở đầu tệp run_publish.py.")
    # ◄ hai tham số luôn có
    arguments = ["--build-dir", _path(BUILD_DIR), "--release-root", _path(RELEASE_ROOT)]
    if VERSION.strip():    # ◄ chỉ truyền phiên bản khi bạn ghi rõ
        arguments += ["--version", VERSION.strip()]
    if NOTES.strip():    # ◄ không truyền --notes thì publish.py sẽ hỏi
        arguments += ["--notes", NOTES.strip()]
    # ◄ bốn đường dẫn tùy chọn, ghép cặp (giá trị, tên tham số)
    for value, option in ((CONFIG_FILE, "--config"), (KEY_FILE, "--key"),
                          (UPDATER_EXE, "--updater"), (SETUP_EXE, "--setup")):
        if value.strip():    # ◄ rỗng thì để publish.py dùng mặc định
            arguments += [option, _path(value)]
    # ◄ bảng (điều kiện, cờ); chú ý các cờ --no-... bật khi công tắc bằng False
    flags = ((FORCE_RESTART, "--force-restart"), (not SELF_TEST, "--no-self-test"),
             (not INCLUDE_UPDATER, "--no-updater"), (not COPY_SETUP, "--no-setup"),
             # ◄ luôn có đúng một trong hai: --confirm hoặc --yes
             (CONFIRM, "--confirm"), (not CONFIRM, "--yes"))
    return arguments + [option for enabled, option in flags if enabled]    # ◄ nối thêm những cờ có điều kiện đúng

```

Ví dụ với giá trị mặc định: `--build-dir <dự án>\output --release-root \\<máy chủ>\...\Releases --confirm`.

### Dòng 90–96 — `main()` và điểm chạy

```python
def main(argv: Sequence[str]) -> int:
    """Gọi tools/publish.py bằng .venv_update. Tham số gõ thêm trên dòng lệnh (nếu có) thắng thông số ở đầu tệp."""
    # ◄ tham số gõ tay đứng sau nên argparse lấy giá trị sau cùng
    return call_venv(str(ROOT / "tools" / "publish.py"), *build_arguments(), *argv)


if __name__ == "__main__":
    run(main)    # ◄ chạy, rồi thoát với mã của publish.py
```

**Tóm tắt luồng chạy**
- `run(main)` → `build_arguments()` kiểm tra `BUILD_DIR`, `RELEASE_ROOT` và dịch thông số.
- `call_venv()` chạy `tools/publish.py` trong `.venv_update`; mọi việc thật nằm ở đó.
- Mã thoát 0 là đã phát hành; 1 là bị hủy hoặc lỗi.

**Lưu ý khi sửa tệp này**
- Thêm thông số mới thì phải thêm cả vào `build_arguments()` và `argparse` của `tools/publish.py`.
- Chạy tự động: đặt `CONFIRM = False` **và** truyền `--no-pause` trên dòng lệnh (xem `launcher.py`).

## `update_app/launcher.py`

**Vai trò.** Hai hàm dùng chung. `call_venv()` chạy lệnh bằng Python của `.venv_update`; `run()` bọc hàm `main` để báo lỗi
gọn và giữ cửa sổ khi nhấp đúp. Được import bởi `run_keygen.py`, `run_audit.py`, `run_publish.py` và `build_exe.py`. Chỉ
dùng thư viện chuẩn, vì nó chạy bằng Python bất kỳ.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| `ROOT`, `VENV_PYTHON` | 10–11 | Vị trí `update_app` và Python của môi trường ảo |
| `call_venv()` | 14–21 | Chạy tiến trình con |
| `run()` | 24–40 | Chạy `main`, đổi lỗi thành mã thoát, chờ Enter |

### Dòng 1–13 — Docstring, import, hai hằng đường dẫn

```python
# ◄ docstring: mục đích của tệp
"""Dùng chung cho build_exe.py và run_publish.py: tìm Python của .venv_update, giữ cửa sổ khi nhấp đúp."""
from __future__ import annotations

import os
import subprocess    # ◄ để mở tiến trình con
import sys    # ◄ argv, stdin, mã thoát
import traceback    # ◄ in đầy đủ dấu vết của một lỗi chưa lường trước
from pathlib import Path
from typing import Callable, Sequence

ROOT = Path(__file__).resolve().parent    # ◄ thư mục update_app, không phụ thuộc bạn đang đứng ở thư mục nào
# ◄ python.exe của môi trường ảo (bố trí kiểu Windows)
VENV_PYTHON = ROOT / ".venv_update" / "Scripts" / "python.exe"

```

### Dòng 15–22 — `call_venv()`: chạy bằng `.venv_update`

```python
def call_venv(*args: str) -> int:
    """Chạy `python <args>` bằng môi trường ảo .venv_update, trả mã thoát."""
    if not VENV_PYTHON.is_file():    # ◄ chưa tạo môi trường ảo
        # ◄ dừng kèm ba lệnh để tự tạo
        raise SystemExit("Chưa có môi trường ảo .venv_update. Mở PowerShell trong thư mục update_app rồi chạy:\n"
                         "    py -3 -m venv .venv_update\n"
                         r"    .venv_update\Scripts\python -m pip install -r requirements.txt")
    # Thiếu PYTHONIOENCODING thì in tiếng Việt ra tệp/pipe sẽ lỗi cp1252
    # ◄ env = biến môi trường hiện tại, thêm PYTHONIOENCODING; subprocess.call chờ tiến trình con xong và trả mã thoát
    return subprocess.call([str(VENV_PYTHON), *args], env={**os.environ, "PYTHONIOENCODING": "utf-8"})
```

`{**os.environ, ...}` tạo một từ điển mới gồm mọi biến hiện có cộng biến thêm, nên môi trường của tiến trình cha không bị
đổi. Truyền lệnh dạng danh sách (không qua shell) nên đường dẫn có dấu cách không cần tự thêm nháy.

### Dòng 25–46 — `run()`: chạy `main` rồi thoát

```python
def run(main: Callable[[Sequence[str]], int]) -> None:
    """Chạy `main(tham số)` rồi thoát; chờ nhấn Enter để kịp đọc kết quả, trừ khi có -y hoặc --no-pause."""
    # ◄ bỏ cờ --no-pause trước khi chuyển tham số cho main
    argv = [arg for arg in sys.argv[1:] if arg != "--no-pause"]
    # ◄ chỉ chờ Enter khi: có stdin, là bàn phím, không có -y, và không có --no-pause (độ dài không bị giảm)
    wait = sys.stdin is not None and sys.stdin.isatty() and "-y" not in argv and len(argv) == len(sys.argv) - 1
    try:
        code = main(argv)
    except SystemExit as exc:    # ◄ main trả mã thoát
        code = exc.code    # ◄ bắt lỗi kiểu "dừng kèm lời nhắn"
        if isinstance(code, str):    # ◄ mã có thể là số, None hoặc chuỗi
            print(code, file=sys.stderr)    # ◄ chuỗi là lời giải thích: in ra stderr
            code = 1    # ◄ rồi coi là thất bại
    except Exception:  # pylint: disable=broad-except    # ◄ mọi lỗi khác (FileNotFoundError, KeyError...)
        # Lỗi chưa lường trước (thiếu tệp, cấu hình sai...): in ra rồi VẪN dừng chờ Enter bên dưới,
        # nếu không cửa sổ mở bằng nhấp đúp sẽ đóng ngay và không ai đọc được lỗi.
        traceback.print_exc()    # ◄ in loại lỗi, lời nhắn và các dòng mã dẫn tới lỗi ra stderr
        code = 1    # ◄ coi là thất bại
    if wait:    # ◄ nhấp đúp: giữ cửa sổ để kịp đọc
        try:
            input("\nNhấn Enter để đóng...")    # ◄ chờ người dùng
        except EOFError:
            pass        # stdin là NUL: Windows vẫn coi là bàn phím    # ◄ không đọc được thì thôi
    sys.exit(code)    # ◄ None được hiểu là 0 (thành công)
```

Điểm cần biết:
- `SystemExit` kèm chuỗi là cách các tệp `run_*.py` báo "thông số sai": chỉ in lời nhắn, không in dấu vết lỗi.
  Mọi lỗi khác (ví dụ `KeyError` khi `build_exe.py` đọc cấu hình thiếu khóa) được in đầy đủ bằng
  `traceback.print_exc()`. Cả hai trường hợp đều đi tiếp tới bước chờ Enter, nên cửa sổ nhấp đúp không đóng ngay.
- Việc chờ Enter không nhìn vào `CONFIRM` hay `--yes`, chỉ nhìn `-y` và `--no-pause`. Tác vụ tự động có console có thể
  đứng chờ mãi nếu không truyền một trong hai.

**Tóm tắt luồng chạy**
- Tệp `run_*.py` gọi `run(main)`.
- `run` gọi `main(argv)`; `main` gọi `call_venv(...)`.
- Tiến trình con chạy xong, mã thoát đi ngược về `sys.exit(code)`.

## `update_app/build_exe.py`

**Vai trò.** Đóng gói hai chương trình của phần cập nhật vào `update_app/dist` bằng PyInstaller (công cụ gói mã Python
thành `.exe`). `Updater.exe` lấy điểm vào `updater_entry.py` (gọi `updater/cli.py`); `<app>-Setup.exe` lấy
`setup_entry.py` (gọi `updater/install.py`). Bạn chạy tệp bằng tay.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| `TARGET` | 30 | Đóng gói tệp nào |
| Hằng đường dẫn | 34–39 | Cấu hình, khóa công khai, icon, thư mục tạm |
| `_pyinstaller()` | 42–53 | Lệnh PyInstaller chung |
| `build_updater()` | 56–58 | Tạo `Updater.exe` |
| `build_setup()` | 61–73 | Tạo trình cài đặt kèm cấu hình |
| `main()` | 76–87 | Chọn theo `TARGET` hoặc tham số |

### Dòng 1–20 — Docstring và import

```python
# ◄ docstring: tạo ra gì, làm khi nào
"""
Đóng gói các exe của phần cập nhật vào update_app/dist: sửa TARGET bên dưới (thường để nguyên "all") rồi CHẠY
tệp này (nhấp đúp, hoặc nút Run của trình soạn thảo). Không phải gõ tham số dòng lệnh.

Tệp tạo ra:
- dist/Updater.exe          đi kèm phần mềm, tự tải và cài bản mới trên máy người dùng
- dist/<app_name>-Setup.exe cài phần mềm lên máy mới (đóng sẵn nơi tải và khóa công khai)

Làm sau khi đã có khóa ký (run_keygen.py) và đã điền "server" trong data/update_information.json.
Chạy được bằng bất kỳ Python nào trên máy (tự dùng .venv_update).
"""
from __future__ import annotations

import argparse    # ◄ đọc tham số `updater`/`setup` nếu có
import json    # ◄ đọc và ghi cấu hình
import sys
from typing import Sequence

from launcher import ROOT, call_venv, run    # ◄ phần dùng chung với các tệp run_*

```

### Dòng 21–40 — Thông số và các hằng đường dẫn

```python
# ╔════════════════════════════════════════════════════════════════════════════════════════════════════╗
# ║  THÔNG SỐ ĐÓNG GÓI — sửa ở đây rồi chạy tệp                                                         ║
# ╚════════════════════════════════════════════════════════════════════════════════════════════════════╝

# Đóng gói tệp nào:
#   "all"      cả hai tệp (dùng cho lần đầu, hoặc khi không chắc)
#   "updater"  chỉ Updater.exe: làm lại khi sửa mã trong updater/
#   "setup"    chỉ <app_name>-Setup.exe: làm lại khi sửa mã trong updater/, hoặc khi đổi
#              server / app_name / exe_name / khóa ký
TARGET = "all"    # ◄ mặc định đóng gói cả hai

# ══════════════════════════════════ Hết phần thông số ══════════════════════════════════

TARGETS = ("all", "updater", "setup")    # ◄ các giá trị TARGET được chấp nhận
PROJECT_ROOT = ROOT.parent    # ◄ gốc dự án = cha của update_app
CONFIG_FILE = PROJECT_ROOT / "data" / "update_information.json"    # ◄ cấu hình cập nhật của phần mềm
PUBLIC_KEY_FILE = ROOT / "keys" / "public_key.txt"    # ◄ khóa công khai do run_keygen.py tạo
ICON = PROJECT_ROOT / "assets" / "images" / "ico" / "ico.ico"    # ◄ biểu tượng cho hai exe
BUILD_DIR = ROOT / "build"    # ◄ nơi PyInstaller để tệp trung gian

```

### Dòng 42–54 — `_pyinstaller()`: tạo một exe

```python
def _pyinstaller(name: str, entry: str, *options: str) -> None:
    """Gọi PyInstaller tạo một tệp dist/<name>.exe."""
    # ◄ chạy PyInstaller trong .venv_update; --onefile gói thành một exe; --noconfirm, --clean: ghi đè, bỏ bộ đệm cũ
    code = call_venv("-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--log-level", "WARN",
                     "--name", name, "--icon", str(ICON),    # ◄ tên exe và icon
                     # ◄ exe ra dist/, tệp tạm và .spec vào build/
                     "--distpath", str(ROOT / "dist"), "--workpath", str(BUILD_DIR), "--specpath", str(BUILD_DIR),
                     "--paths", str(ROOT),    # ◄ cho PyInstaller tìm được gói `updater`
                     # Thiếu module này thì exe không kiểm được chữ ký
                     # ◄ khai báo module mà PyInstaller có thể không tự phát hiện
                     "--hidden-import", "Crypto.Signature.eddsa",
                     *options, str(ROOT / entry))    # ◄ cờ riêng của từng exe, cuối cùng là tệp điểm vào
    if code != 0:    # ◄ khác 0 là đóng gói hỏng
        raise SystemExit(f"PyInstaller lỗi (mã {code}) khi đóng gói {name}.exe")
    # ◄ flush=True: in ngay, đúng thứ tự với đầu ra của tiến trình con
    print(f"Đã tạo {ROOT / 'dist' / name}.exe", flush=True)

```

### Dòng 56–73 — `build_updater()` và `build_setup()`

```python
def build_updater() -> None:
    """Updater.exe chạy ngầm nên không có cửa sổ console."""
    # ◄ --noconsole: không bật cửa sổ đen khi Updater chạy ngầm
    _pyinstaller("Updater", "updater_entry.py", "--noconsole")


def build_setup() -> None:
    """<app_name>-Setup.exe: đóng sẵn nơi tải và khóa công khai để máy mới biết tải ở đâu, tin chữ ký nào."""
    # ◄ utf-8-sig chấp nhận cả tệp có BOM (Notepad hay thêm); chỉ lấy mục Update_app
    section = json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig"))["Update_app"]
    if not PUBLIC_KEY_FILE.is_file():    # ◄ không có khóa công khai thì máy mới không kiểm được chữ ký
        raise SystemExit(f"Không thấy {PUBLIC_KEY_FILE}. Chưa có khóa thì chạy run_keygen.py; "
                         "đã có khóa ở máy khác thì chép cả thư mục keys sang đây.")
    # ◄ chỉ chép ba trường cần cho việc cài; thiếu trường nào sẽ lỗi KeyError
    bundled = {key: section[key] for key in ("server", "app_name", "exe_name")}
    bundled["current_version"] = "0"    # ◄ "0" nhỏ hơn mọi bản, nên trình cài tải bản mới nhất
    # ◄ khóa công khai đọc từ keys/public_key.txt
    bundled["public_key"] = PUBLIC_KEY_FILE.read_text(encoding="ascii").strip()
    BUILD_DIR.mkdir(exist_ok=True)    # ◄ tạo build/ nếu chưa có
    config = BUILD_DIR / "update_information.json"    # ◄ cấu hình tạm sẽ được nhúng vào exe
    # ◄ ghi JSON giữ nguyên tiếng Việt
    config.write_text(json.dumps({"Update_app": bundled}, ensure_ascii=False, indent=4), encoding="utf-8")
    # ◄ --console: trình cài có cửa sổ chữ; --add-data "nguồn;đích": đặt tệp vào thư mục data bên trong exe (Windows dùng dấu ;)
    _pyinstaller(f"{section['app_name']}-Setup", "setup_entry.py", "--console", "--add-data", f"{config};data")
```

`server` và khóa được **đóng cứng** vào trình cài đặt. Đổi một trong hai thì phải đóng gói lại; `publish.py` sẽ từ chối
chép trình cài có giá trị cũ (hàm `copy_setup`). Khóa bí mật không bao giờ được đóng vào đây.

### Dòng 76–93 — `main()` và điểm chạy

```python
def main(argv: Sequence[str]) -> int:
    """Đóng gói theo TARGET ở đầu tệp. Gõ thêm `updater` hoặc `setup` trên dòng lệnh (nếu có) thì thắng TARGET."""
    if TARGET not in TARGETS:    # ◄ bắt lỗi gõ sai TARGET
        # ◄ !r in giá trị kèm dấu nháy, dễ thấy khoảng trắng thừa
        raise SystemExit(f"TARGET = {TARGET!r} không hợp lệ. Chọn một trong: {', '.join(TARGETS)}.")
    # ◄ phần trợ giúp lấy từ docstring
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    # ◄ nargs="?": tham số không bắt buộc; bỏ trống thì dùng TARGET
    parser.add_argument("target", nargs="?", choices=TARGETS, default=TARGET)
    target = parser.parse_args(argv).target    # ◄ giá trị cuối cùng sẽ dùng
    if target in ("all", "updater"):    # ◄ gồm Updater
        build_updater()
    if target in ("all", "setup"):    # ◄ gồm trình cài đặt
        build_setup()
    return 0    # ◄ thành công


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):    # ◄ chính tiến trình này in tiếng Việt
        stream.reconfigure(encoding="utf-8", errors="replace")    # ◄ ép UTF-8 để không lỗi mã hóa cp1252
    run(main)    # ◄ chạy và chờ Enter nếu cần
```

**Tóm tắt luồng chạy**
- `run(main)` → chọn `target`.
- `build_updater()` → `_pyinstaller("Updater", "updater_entry.py", "--noconsole")` → `dist/Updater.exe`.
- `build_setup()` → đọc cấu hình và khóa công khai → ghi `build/update_information.json` → `dist/<app>-Setup.exe`.

**Lưu ý khi sửa tệp này**
- Thêm thư viện cho `updater/` mà PyInstaller không tự thấy thì thêm `--hidden-import`.
- `build_setup()` luôn đọc `data/update_information.json` và `keys/public_key.txt`, không theo `CONFIG_FILE`/`KEY_FILE` của
  `run_publish.py`.

## `update_app/tools/keygen.py`

**Vai trò.** Bộ máy tạo cặp khóa. Được `run_keygen.py` gọi trong `.venv_update`. Phần toán học nằm ở
`updater/signing.py` (`generate_keypair`, xem [16a](16a_updater_loi.md)).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Chuẩn bị đường tìm module | 23–26 | Cho phép import `updater` |
| `main()` | 29–55 | Đọc tham số, hỏi mật khẩu, ghi hai tệp khóa |

### Dòng 1–27 — Docstring, import

```python
# ◄ docstring: cũng là nội dung trợ giúp của --help
"""
Tạo cặp khóa ký phát hành (chạy MỘT lần cho cả vòng đời phần mềm).

CÁCH DÙNG THƯỜNG NGÀY: không gọi trực tiếp tệp này. Mở `update_app/run_keygen.py`, xem lại khối THÔNG SỐ ở đầu
tệp (USE_PASSPHRASE, OVERWRITE_EXISTING_KEY) rồi chạy tệp đó.

Gọi trực tiếp, trong thư mục update_app đã kích hoạt .venv_update:

    python tools/keygen.py                       -> keys/private_key.pem (không mật khẩu)
    python tools/keygen.py --passphrase          -> hỏi mật khẩu bảo vệ khóa bí mật (khuyên dùng)

- keys/private_key.pem: GIỮ BÍ MẬT, sao lưu cẩn thận, KHÔNG đưa lên git (đã có trong .gitignore).
  Mất khóa này thì các máy đã cài sẽ không nhận bản cập nhật mới nữa.
- Khóa công khai được in ra; tools/publish.py tự ghi nó vào gói, bạn không cần chép tay.
"""
from __future__ import annotations

import argparse
import getpass    # ◄ hỏi mật khẩu mà không hiện ký tự lên màn hình
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]    # ◄ parents[1] = thư mục update_app (parents[0] là tools)
sys.path.insert(0, str(ROOT))    # ◄ thêm vào đầu đường tìm module để import được gói `updater`

# ◄ import phải đứng sau dòng sửa sys.path; hai chú thích cuối dòng tắt cảnh báo của công cụ soát mã
from updater.signing import generate_keypair  # noqa: E402  pylint: disable=wrong-import-position

```

### Dòng 29–64 — `main()` và điểm chạy

```python
def main() -> int:
    """Dòng lệnh tạo khóa; từ chối ghi đè khóa cũ nếu không có --force."""
    # ◄ tạo bộ đọc tham số
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=ROOT / "keys" / "private_key.pem")    # ◄ nơi ghi khóa bí mật
    # ◄ store_true: có cờ thì True
    parser.add_argument("--passphrase", action="store_true", help="Bảo vệ khóa bí mật bằng mật khẩu")
    # ◄ cho phép ghi đè
    parser.add_argument("--force", action="store_true", help="Ghi đè khóa đã có (NGUY HIỂM)")
    args = parser.parse_args()    # ◄ đọc sys.argv

    if args.out.exists() and not args.force:    # ◄ đã có khóa và không ép ghi đè
        # ◄ giải thích hậu quả
        print(f"Đã có khóa tại {args.out}. Tạo khóa mới sẽ khiến các máy đã cài không nhận "
              "cập nhật nữa. Nếu thật sự muốn: đặt OVERWRITE_EXISTING_KEY = True trong run_keygen.py (hoặc --force).")
        return 1    # ◄ mã 1 = không làm gì

    passphrase = None    # ◄ None = không mã hóa
    if args.passphrase:
        passphrase = getpass.getpass("Mật khẩu bảo vệ khóa: ")    # ◄ hỏi lần một
        if passphrase != getpass.getpass("Nhập lại: "):    # ◄ hỏi lần hai để tránh gõ nhầm
            print("Hai lần nhập không khớp")
            return 1    # ◄ khác nhau thì dừng, chưa ghi gì
        if not passphrase:    # ◄ hai lần đều nhấn Enter: chuỗi rỗng khớp nhau nhưng không bảo vệ được gì
            # Nhấn Enter hai lần: nếu cứ tạo thì khóa bí mật nằm trên đĩa KHÔNG được mã hóa mà không ai hay
            print("Mật khẩu trống: khóa bí mật sẽ không được bảo vệ. Hãy nhập một mật khẩu; nếu thật sự muốn khóa "
                  "không có mật khẩu thì đặt USE_PASSPHRASE = False trong run_keygen.py.")
            return 1    # ◄ dừng, chưa ghi gì

    private_pem, public_b64 = generate_keypair(passphrase)    # ◄ trả (PEM bí mật, khóa công khai base64)
    args.out.parent.mkdir(parents=True, exist_ok=True)    # ◄ tạo thư mục keys
    args.out.write_text(private_pem, encoding="ascii")    # ◄ PEM chỉ gồm ký tự ASCII
    # ◄ khóa công khai nằm cạnh khóa bí mật
    (args.out.parent / "public_key.txt").write_text(public_b64 + "\n", encoding="ascii")
    print(f"Khóa bí mật : {args.out}")    # ◄ báo nơi ghi
    print(f"Khóa công khai: {public_b64}")    # ◄ khóa công khai được phép hiển thị
    return 0


if __name__ == "__main__":
    sys.exit(main())    # ◄ trả mã thoát cho tiến trình cha
```

- Có mật khẩu thì tệp PEM được mã hóa bằng AES-256, khóa mã hóa sinh từ mật khẩu qua PBKDF2 200.000 vòng
  (`updater/signing.py`).
- Mật khẩu rỗng: `generate_keypair("")` coi như không có mật khẩu (`if passphrase:`), nên khóa được ghi **không mã hóa**.
- `--force` ghi đè ngay, không sao lưu khóa cũ. Hãy tự chép khóa cũ ra nơi khác trước.

**Tóm tắt luồng chạy**
- Đọc tham số → kiểm tra khóa đã có → hỏi mật khẩu → `generate_keypair()` → ghi `private_key.pem`, `public_key.txt`.

**Lưu ý khi sửa tệp này**
- Tên `public_key.txt` được `build_exe.py` đọc; đổi tên phải sửa cả hai.

## `update_app/tools/publish.py`

**Vai trò.** Trái tim phía phát hành: rà và chạy thử bản build, đóng gói zip, lập bản kê khai `latest.json`, ký, chép ra
nơi phát hành. Được `run_publish.py` gọi; bộ test gọi thẳng hàm `publish()`. Dựa vào `updater/signing.py`,
`updater/manifest.py`, `updater/fsutil.py`, `tools/audit.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Import và hằng | 29–58 | Dùng chung mã với Updater để hai phía hiểu giống nhau |
| `_read_private_key()` | 61–73 | Đọc và mở khóa bí mật |
| `self_test_build()` | 76–91 | Chạy thử bản build |
| `build_package()` | 94–108 | Tạo zip |
| `_write_atomic()` | 111–118 | Ghi tạm rồi đổi tên |
| `read_setup_config()`, `copy_setup()` | 121–148 | Kiểm và chép trình cài đặt |
| `publish()` | 151–243 | Toàn bộ quy trình |
| `next_version()` | 246–258 | Tự tăng số phiên bản |
| `_ask()`, `main()` | 261–326 | Dòng lệnh, hỏi xác nhận |

### Dòng 1–28 — Docstring: cách dùng và các bước

```python
# ◄ docstring này cũng là phần trợ giúp của --help
"""
Đóng gói + ký + phát hành một phiên bản mới.

CÁCH DÙNG THƯỜNG NGÀY: không gọi trực tiếp tệp này. Mở `update_app/run_publish.py`, sửa khối THÔNG SỐ ở đầu
tệp (BUILD_DIR, RELEASE_ROOT, VERSION, NOTES...) rồi chạy tệp đó. run_publish.py đổi các thông số ấy thành
tham số bên dưới và gọi tệp này bằng môi trường ảo .venv_update.

Gọi trực tiếp (máy build tự động, kiểm thử), trong thư mục update_app đã kích hoạt .venv_update:

    python tools/publish.py --build-dir ..\\output --release-root \\\\fileserver\\releases ^
        --version 1.0.1 --notes "Sửa lỗi đăng nhập"

Bỏ trống --version thì số cuối của bản đang phát hành được tự tăng (0.0.20 -> 0.0.21).

Các bước:
0. Kiểm tra bản build: không chứa mật khẩu/khóa (tools/audit.py) và chạy thử được
   (`<exe_name> --update-self-test`, bỏ qua bằng --no-self-test).
1. Gom tệp trong --build-dir (kết quả PyInstaller, phải có <exe_name>) + Updater.exe.
2. Sinh `data/update_information.json` cho gói: lấy từ --config, đặt current_version = --version
   và public_key = khóa công khai của khóa ký (nên máy cài luôn có đúng khóa để kiểm chữ ký).
3. Chép <app_name>-Setup.exe (build_exe.py tạo) ra <release-root>/<app_name>/ để cài lần đầu cho máy
   người dùng. Dừng nếu nơi tải hoặc khóa đóng sẵn trong đó khác cấu hình hiện tại.
4. Ghi gói vào <release-root>/<app_name>/packages/<app_name>-<version>.zip
5. Ghi bản kê khai + chữ ký: latest.json, latest.json.sig (và bản lưu history/<version>.json).

--release-root là thư mục (ổ đĩa hoặc thư mục chia sẻ \\\\server\\share). Nếu máy khách tải
qua HTTP thì cho máy chủ web phục vụ tĩnh chính thư mục này.
"""
```

### Dòng 29–43 — Import thư viện chuẩn

```python
from __future__ import annotations

import argparse
import datetime as dt    # ◄ thời điểm phát hành
import getpass    # ◄ hỏi mật khẩu khóa, không hiện ký tự
import json
import os
import shutil    # ◄ chép gói ra nơi phát hành
import subprocess    # ◄ chạy thử bản build
import sys
import tempfile    # ◄ thư mục tạm tự xóa
import zipfile    # ◄ tạo gói zip
from pathlib import Path
from typing import Optional

```

### Dòng 44–59 — Import mã dùng chung với Updater và các hằng

```python
ROOT = Path(__file__).resolve().parents[1]    # ◄ thư mục update_app
sys.path.insert(0, str(ROOT))    # ◄ để import được gói `updater`

# pylint: disable=wrong-import-position
from updater import signing  # noqa: E402    # ◄ ký và lấy khóa công khai
# ◄ cờ chạy thử và thời hạn (120 giây), đúng như Updater dùng
from updater.apply import SELF_TEST_FLAG, SELF_TEST_TIMEOUT  # noqa: E402
# ◄ tên mục cấu hình "Update_app" và thư mục làm việc ".updates"
from updater.config import SECTION, WORK_DIR_NAME  # noqa: E402
from updater.fsutil import file_sha256, retry  # noqa: E402    # ◄ băm tệp và thử lại khi Windows đang khóa tệp
from updater.manifest import parse_manifest, parse_version  # noqa: E402    # ◄ đọc bản kê khai, so sánh phiên bản
from audit import audit_build  # noqa: E402  (tools/audit.py, cùng thư mục)    # ◄ bộ rà bí mật

PROJECT_ROOT = ROOT.parent    # ◄ gốc dự án
SKIP_DIRS = {WORK_DIR_NAME, "__pycache__"}    # ◄ thư mục không bao giờ đưa vào gói
# Các trường đóng sẵn trong Setup.exe phải khớp với cấu hình đang phát hành
SETUP_FIELDS = ("server", "app_name", "exe_name", "public_key")    # ◄ các trường trình cài đặt phải khớp

```

### Dòng 61–73 — `_read_private_key()`

```python
# ◄ tuple[str, Optional[str]] = trả (nội dung PEM, mật khẩu đã dùng)
def _read_private_key(path: Path, passphrase: Optional[str]) -> tuple[str, Optional[str]]:
    """Đọc khóa bí mật; khóa có mật khẩu mà chưa truyền thì lấy từ UPDATE_KEY_PASSPHRASE hoặc hỏi."""
    if not path.is_file():    # ◄ không có khóa
        # ◄ dừng kèm hai cách khắc phục
        raise SystemExit(f"Không thấy khóa ký {path}.\n- Đã có khóa ở máy khác: chép cả thư mục keys sang đây."
                         "\n- Chưa từng tạo khóa: chạy run_keygen.py (gọi tools\\keygen.py)")
    pem = path.read_text(encoding="ascii")    # ◄ PEM là văn bản ASCII
    if "ENCRYPTED" in pem and passphrase is None:    # ◄ khóa có mật khẩu mà người gọi chưa đưa
        # ◄ ưu tiên biến môi trường (cho máy tự động), không có thì hỏi trên bàn phím
        passphrase = os.environ.get("UPDATE_KEY_PASSPHRASE") or getpass.getpass("Mật khẩu khóa ký: ")
    try:
        signing.public_key_of(pem, passphrase)    # ◄ thử mở khóa ngay, để sai mật khẩu thì dừng sớm
    except ValueError as exc:
        # ◄ đổi lỗi kỹ thuật thành câu dễ hiểu
        raise SystemExit("Sai mật khẩu khóa ký, hoặc tệp khóa bị hỏng.") from exc
    return pem, passphrase    # ◄ trả lại để không phải hỏi mật khẩu lần nữa
```

Chạy không người trông với khóa có mật khẩu thì phải đặt `UPDATE_KEY_PASSPHRASE`. Nếu không, `getpass` đứng chờ bàn phím.

### Dòng 76–91 — `self_test_build()`: chạy thử bản build

```python
def self_test_build(exe: Path) -> None:
    """
    Chạy thử bản build trên máy phát hành: `<exe> --update-self-test` phải thoát với mã 0.
    Bắt lỗi thiếu module/tài nguyên TRƯỚC khi gói tới tay người dùng.
    """
    try:
        # ◄ chạy exe với --update-self-test, thư mục làm việc là nơi chứa exe, giữ lại đầu ra
        result = subprocess.run([str(exe), SELF_TEST_FLAG], cwd=str(exe.parent), capture_output=True,
                                # ◄ check=False: tự xét mã thoát bên dưới
                                timeout=SELF_TEST_TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:    # ◄ không mở được exe, hoặc quá 120 giây
        # ◄ dừng phát hành; `from exc` giữ lỗi gốc
        raise SystemExit(f"DỪNG PHÁT HÀNH - không chạy thử được {exe.name}: {exc}") from exc
    if result.returncode != 0:    # ◄ khác 0 là bản build hỏng
        # ◄ gộp hai luồng ra, byte lỗi được thay ký hiệu thay vì gây lỗi
        output = (result.stdout + result.stderr).decode("utf-8", errors="replace").strip()
        raise SystemExit(f"DỪNG PHÁT HÀNH - {exe.name} {SELF_TEST_FLAG} trả mã {result.returncode}.\n"
                         # ◄ chỉ in 2000 ký tự cuối, thường chứa lỗi thật
                         f"{output[-2000:]}\nKiểm tra lại hiddenimports/datas khi đóng gói. Nếu bản build "
                         # ◄ chỉ đúng chỗ cần sửa cho cả hai cách chạy: qua run_publish.py và gọi thẳng tệp này
                         "chưa hỗ trợ cờ này (phần mềm cũ), đặt SELF_TEST = False ở đầu run_publish.py "
                         "(gọi thẳng tools/publish.py thì thêm --no-self-test).")
```

Phía phần mềm, cờ này được xử lý bởi `run_self_test` trong `src/services/update_service.py`.

### Dòng 94–108 — `build_package()`: tạo gói zip

```python
def build_package(build_dir: Path, updater_exe: Optional[Path], config: dict, target: Path) -> None:
    """Tạo tệp zip của gói cập nhật."""
    # ◄ nén mức 6, cân bằng tốc độ và kích thước
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        config_rel = "data/update_information.json"    # ◄ đường dẫn cấu hình bên trong gói
        # ◄ duyệt mọi thứ trong thư mục build, sắp xếp để thứ tự ổn định
        for path in sorted(build_dir.rglob("*")):
            rel_parts = path.relative_to(build_dir).parts    # ◄ các phần đường dẫn tương đối
            # ◄ zip không cần mục thư mục; bỏ .updates và __pycache__
            if path.is_dir() or any(part in SKIP_DIRS for part in rel_parts):
                continue
            rel = "/".join(rel_parts)    # ◄ trong zip luôn dùng dấu /
            # ◄ trùng với cấu hình hoặc Updater.exe sẽ thêm riêng
            if rel.lower() == config_rel or (updater_exe and rel.lower() == updater_exe.name.lower()):
                continue    # Hai tệp này do công cụ tự thêm bên dưới
            archive.write(path, rel)    # ◄ thêm tệp
        if updater_exe:    # ◄ nếu kèm Updater
            archive.write(updater_exe, updater_exe.name)    # ◄ đặt ở gốc gói
        # ◄ cấu hình do công cụ sinh ra, ghi thẳng từ bộ nhớ
        archive.writestr(config_rel, json.dumps(config, ensure_ascii=False, indent=4))
```

Gói zip chứa **toàn bộ** thư mục build. Đừng để tệp thừa trong đó.

### Dòng 111–118 — `_write_atomic()`

```python
def _write_atomic(path: Path, data: bytes) -> None:
    """
    Ghi tệp tạm rồi đổi tên: máy khách không bao giờ đọc phải tệp ghi dở. Có thử lại, vì Windows không
    cho thay tệp đúng lúc một máy khách đang đọc nó.
    """
    # ◄ tệp tạm nằm cùng thư mục, để đổi tên không phải chép qua ổ khác
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)    # ◄ ghi đủ nội dung trước
    # ◄ os.replace thay tệp đích trong một bước; retry thử 10 lần, cách 0,5 giây
    retry(lambda: os.replace(tmp, path))
```

`lambda:` là một hàm không tên; ở đây nó gói lệnh đổi tên lại để `retry` gọi nhiều lần.

### Dòng 121–129 — `read_setup_config()`

```python
def read_setup_config(setup_exe: Path) -> dict:
    """Cấu hình đóng sẵn trong <app_name>-Setup.exe (build_exe.py đưa vào)."""
    # ◄ import tại chỗ: chỉ cần PyInstaller khi thật sự kiểm trình cài đặt
    from PyInstaller.archive.readers import CArchiveReader  # pylint: disable=import-outside-toplevel
    try:
        reader = CArchiveReader(str(setup_exe))    # ◄ mở phần dữ liệu đính kèm trong exe
        # ◄ next(...) lấy mục đầu tiên khớp tên tệp cấu hình; không có thì ném StopIteration
        name = next(item for item in reader.toc if item.replace("\\", "/") == "data/update_information.json")
        return json.loads(reader.extract(name))[SECTION]    # ◄ trả mục Update_app
    except Exception as exc:  # pylint: disable=broad-except    # ◄ mọi lỗi đều có nghĩa "không đúng loại tệp"
        raise SystemExit(f"{setup_exe} không phải trình cài đặt do build_exe.py tạo: {exc}") from exc
```

### Dòng 132–148 — `copy_setup()`

```python
def copy_setup(setup_exe: Path, app_root: Path, section: dict) -> None:
    """Chép trình cài đặt ra nơi phát hành; từ chối bản đóng gói với nơi tải hoặc khóa đã cũ."""
    bundled = read_setup_config(setup_exe)    # ◄ cấu hình đóng cứng trong trình cài
    # ◄ danh sách các trường khác nhau, dạng "tên: cũ -> mới"
    changed = [f"{key}: {bundled.get(key)!r} -> {section.get(key)!r}"
               for key in SETUP_FIELDS if bundled.get(key) != section.get(key)]
    if changed:    # ◄ có khác biệt
        # ◄ từ chối, vì máy cài bằng bản đó sẽ tải sai nơi hoặc tin sai khóa
        raise SystemExit(f"{setup_exe.name} được đóng gói với cấu hình cũ:\n  " + "\n  ".join(changed)
                         + "\nĐóng gói lại: chạy build_exe.py (TARGET = \"setup\")")
    target = app_root / setup_exe.name    # ◄ tên đích giữ nguyên tên tệp
    if target.is_file() and file_sha256(target) == file_sha256(setup_exe):    # ◄ nội dung giống hệt
        return      # Không đổi thì không đụng vào (có thể đang có người chạy nó)    # ◄ bỏ qua
    app_root.mkdir(parents=True, exist_ok=True)    # ◄ tạo thư mục của phần mềm
    try:
        _write_atomic(target, setup_exe.read_bytes())    # ◄ đọc trọn tệp exe vào bộ nhớ rồi ghi an toàn
    except PermissionError as exc:    # ◄ Windows không cho thay tệp đang được mở
        # ◄ báo cách xử lý
        raise SystemExit(f"Không thay được {target}: đang có máy chạy trình cài đặt. Chờ một lát rồi "
                         "phát hành lại.") from exc
```

### Dòng 151–173 — `publish()`: tham số và kiểm tra đầu vào

```python
# ◄ dấu * buộc người gọi ghi tên từng tham số, tránh đảo nhầm thứ tự
def publish(*, version: str, build_dir: Path, release_root: Path, config_path: Path,
            key_path: Path, updater_exe: Optional[Path], notes: str = "",
            force_restart: bool = False, passphrase: Optional[str] = None,
            self_test: bool = False, setup_exe: Optional[Path] = None) -> dict:
    """
    Phát hành; trả bản kê khai đã ghi. Dùng được từ mã (kiểm thử) lẫn dòng lệnh.
    `self_test`=True: chạy thử bản build ngay trên máy này, và yêu cầu Updater trên máy người dùng
    chạy thử sau khi thay tệp (dòng lệnh bật mặc định; hàm để False cho kiểm thử dùng exe giả).
    """
    parse_version(version)    # ◄ số phiên bản sai chuẩn thì dừng ngay
    raw_config = json.loads(config_path.read_text(encoding="utf-8-sig"))    # ◄ đọc cấu hình gốc
    section = dict(raw_config[SECTION])    # ◄ bản sao mục Update_app để sửa
    app_name = section["app_name"]    # ◄ tên phần mềm, cũng là tên thư mục phát hành
    exe_name = section.get("exe_name")    # ◄ tên tệp chạy chính
    if not exe_name:
        raise SystemExit(f"{config_path} thiếu 'exe_name'")
    if not (build_dir / exe_name).is_file():    # ◄ thư mục build phải có exe đó
        raise SystemExit(f"Không thấy {exe_name} trong {build_dir}")
    if updater_exe is not None and not updater_exe.is_file():    # ◄ Updater đã được yêu cầu kèm thì phải tồn tại
        raise SystemExit(f"Không thấy {updater_exe}. Đóng gói trước: chạy build_exe.py (TARGET = \"updater\")")
    if setup_exe is not None and not setup_exe.is_file():    # ◄ tương tự với trình cài đặt
        raise SystemExit(f"Không thấy {setup_exe}. Đóng gói trước: chạy build_exe.py (TARGET = \"setup\")")

```

### Dòng 174–195 — `publish()`: rà bí mật, chạy thử, khóa, cấu hình trong gói

```python
    # Gói được phát tán tới mọi máy: không để mật khẩu/khóa lọt vào
    audit_errors, audit_warnings = audit_build(build_dir)    # ◄ trả hai danh sách: lỗi và cảnh báo
    for warning in audit_warnings:    # ◄ cảnh báo chỉ in
        print("CẢNH BÁO:", warning)
    if audit_errors:    # ◄ có lỗi thì không phát hành
        raise SystemExit("DỪNG PHÁT HÀNH - bản build chứa thông tin nhạy cảm:\n  "
                         + "\n  ".join(audit_errors)
                         + "\nSửa cấu hình đóng gói (assets/pyinstaller/exe_config.json) rồi build lại.")

    if self_test:    # ◄ chạy thử nếu được yêu cầu
        self_test_build(build_dir / exe_name)

    pem, passphrase = _read_private_key(key_path, passphrase)    # ◄ mở khóa bí mật
    public_key = signing.public_key_of(pem, passphrase)    # ◄ suy ra khóa công khai từ chính khóa sẽ ký
    if section.get("public_key") and section["public_key"] != public_key:    # ◄ cấu hình ghi một khóa khác
        # ◄ chỉ cảnh báo, vẫn tiếp tục
        print(f"CẢNH BÁO: khóa đang ký khác 'public_key' trong {config_path.name}. Các máy đã cài bằng khóa "
              "cũ sẽ KHÔNG nhận bản này, phải cài lại bằng Setup.exe. Nếu chủ ý đổi khóa, hãy ghi khóa "
              f"công khai mới vào tệp đó: {public_key}")
    section["current_version"] = version    # ◄ gói mang số phiên bản mới
    section["public_key"] = public_key    # ◄ và đúng khóa công khai
    section.pop("allow_unsigned", None)    # ◄ bỏ công tắc cho phép gói không ký (chỉ dành khi thử nghiệm)
    # ◄ giữ các mục khác của tệp cấu hình, thay mục Update_app
    package_config = {**raw_config, SECTION: section}
```

Nếu khóa đổi và `COPY_SETUP = False`, không có bước nào chặn: bản được phát hành, và mọi máy đang tin khóa cũ sẽ từ chối.
Khi có chép trình cài, `copy_setup` sẽ dừng vì `public_key` không khớp.

### Dòng 197–219 — `publish()`: kiểm số phiên bản, chép Setup, ghi gói

```python
    app_root = release_root / app_name    # ◄ <nơi phát hành>/<tên phần mềm>
    latest_file = app_root / "latest.json"    # ◄ bản kê khai đang công bố
    if latest_file.exists():
        current = parse_manifest(latest_file.read_bytes())    # ◄ đọc bản hiện tại
        # ◄ bản mới phải lớn hơn, so theo số chứ không theo chữ
        if parse_version(version) <= current.parsed_version:
            raise SystemExit(f"Phiên bản {version} phải lớn hơn bản đang phát hành {current.version}. "
                             "Để trống số phiên bản (VERSION = \"\" trong run_publish.py) thì công cụ tự tăng.")

    packages = app_root / "packages"    # ◄ nơi chứa các gói zip
    packages.mkdir(parents=True, exist_ok=True)
    package_name = f"{app_name}-{version}.zip"    # ◄ tên gói theo phiên bản
    package_path = packages / package_name
    if package_path.exists():    # ◄ không bao giờ ghi đè gói đã có
        raise SystemExit(f"Đã có gói {package_path}")

    if setup_exe is not None:    # ◄ chép trình cài trước, để nếu nó lỗi thì chưa có gì dở dang
        copy_setup(setup_exe, app_root, section)

    with tempfile.TemporaryDirectory() as tmp:    # ◄ with: thư mục tạm tự xóa khi ra khỏi khối
        tmp_zip = Path(tmp) / package_name
        # ◄ nén trên ổ máy này (nhanh, ít phụ thuộc mạng)
        build_package(build_dir, updater_exe, package_config, tmp_zip)
        # ◄ chép ra nơi phát hành dưới tên .tmp
        shutil.copyfile(tmp_zip, package_path.with_name(package_name + ".tmp"))
        # ◄ đổi tên khi đã chép xong
        retry(lambda: os.replace(package_path.with_name(package_name + ".tmp"), package_path))
```

### Dòng 221–243 — `publish()`: lập bản kê khai, ký, công bố

```python
    # ◄ nội dung của latest.json
    manifest = {
        "app_name": app_name,
        "version": version,
        "package": f"packages/{package_name}",    # ◄ đường dẫn tương đối, nên dùng được cho cả UNC lẫn HTTP
        "sha256": file_sha256(package_path),    # ◄ băm tệp đã nằm ở nơi phát hành; máy khách dùng để kiểm gói
        "size": package_path.stat().st_size,    # ◄ kích thước gói
        "released_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),    # ◄ giờ UTC, tới giây
        "force_restart": force_restart,
        "self_test": self_test,
        "notes": notes,
    }
    # ◄ dạng byte: chữ ký tính trên đúng các byte này
    data = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
    signature = signing.sign(data, pem, passphrase).encode("ascii")    # ◄ chữ ký base64
    parse_manifest(data)    # Tự kiểm lại trước khi công bố

    history = app_root / "history"    # ◄ lưu bản kê khai của từng phiên bản
    history.mkdir(exist_ok=True)
    _write_atomic(history / f"{version}.json", data)    # ◄ ghi bản lưu và chữ ký của nó
    _write_atomic(history / f"{version}.json.sig", signature)
    # Ghi chữ ký trước bản kê khai: máy khách đọc lệch nhịp chỉ thấy chữ ký sai và thử lại sau
    _write_atomic(app_root / "latest.json.sig", signature)    # ◄ chữ ký mới trước
    _write_atomic(latest_file, data)    # ◄ rồi mới tới latest.json: đây là thời điểm bản mới có hiệu lực
    return manifest    # ◄ trả cho người gọi in ra
```

Vì sao ký bản kê khai là đủ: nó chứa `sha256` của gói, nên gói bị tráo thì băm không khớp.

Giữa dòng 241 và 242, hai tệp lệch nhau trong chốc lát; máy khách thấy chữ ký sai và thử lại lần sau. Nhưng nếu dòng 242
**thất bại hẳn**, chữ ký mới nằm cạnh `latest.json` cũ và mọi máy đều báo sai chữ ký. Khi đó gói zip của phiên bản này đã
tồn tại, nên chạy lại cùng số sẽ bị từ chối "Đã có gói". Cách gỡ: xóa gói `packages/<app>-<version>.zip` đó rồi chạy lại,
hoặc ghi `VERSION` lớn hơn.

### Dòng 246–267 — `next_version()` và `_ask()`

```python
def next_version(release_root: Path, app_name: str, fallback: str) -> str:
    """
    Phiên bản kế tiếp = tăng số cuối của bản đang phát hành (latest.json). Chưa phát hành lần nào thì
    tăng từ `fallback` (current_version trong cấu hình). Bản thử (1.1.0b1...) phải ghi rõ số phiên bản.
    """
    latest = release_root / app_name / "latest.json"    # ◄ nơi đọc bản đang phát hành
    # ◄ chưa có latest.json thì tăng từ current_version trong cấu hình
    base = parse_manifest(latest.read_bytes()).parsed_version if latest.exists() else parse_version(fallback)
    # ◄ pre = alpha/beta/rc, dev, post, local = phần sau dấu +
    if base.pre or base.dev is not None or base.post is not None or base.local:
        # ◄ không đoán số kế tiếp cho bản không thuần số
        raise SystemExit(f"Bản hiện tại {base} không phải dạng số thuần; hãy ghi rõ số phiên bản "
                         "(VERSION trong run_publish.py, hoặc --version)")
    release = list(base.release)    # ◄ bộ số, ví dụ (0, 0, 20)
    release[-1] += 1    # ◄ tăng số cuối
    return ".".join(str(part) for part in release)    # ◄ ghép lại "0.0.21"


def _ask(prompt: str) -> str:
    """Hỏi một dòng; không đọc được (stdin là NUL/đã đóng) thì coi như trả lời trống."""
    try:
        return input(prompt).strip()    # ◄ hỏi và bỏ khoảng trắng hai đầu
    except EOFError:    # ◄ không có gì để đọc
        print()    # ◄ xuống dòng cho gọn
        return ""
```

Ví dụ: `0.0.20` → `0.0.21`; `1.0` → `1.1`; `1.1.0b1` → dừng, yêu cầu ghi rõ. `next_version` chỉ nhìn `latest.json`, không
nhìn thư mục `packages/`. Gói còn sót của lần phát hành hỏng vì vậy làm lần sau dừng ở "Đã có gói".

### Dòng 270–293 — `main()`: khai báo tham số

```python
def main() -> int:
    """Dòng lệnh phát hành (xem docstring đầu tệp)."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version",    # ◄ số phiên bản
                        help="Bỏ trống: tự tăng số cuối của bản đang phát hành (0.0.20 -> 0.0.21)")
    parser.add_argument("--build-dir", type=Path,    # ◄ thư mục build
                        help="Thư mục chứa kết quả build của phần mềm (có exe_name). BUILD_DIR trong run_publish.py")
    parser.add_argument("--release-root", type=Path,    # ◄ nơi phát hành
                        help="Nơi phát hành nhìn từ máy này. RELEASE_ROOT trong run_publish.py")
    # ◄ mặc định: data/update_information.json của dự án
    parser.add_argument("--config", type=Path, default=PROJECT_ROOT / "data" / "update_information.json")
    # ◄ mặc định: keys/private_key.pem
    parser.add_argument("--key", type=Path, default=ROOT / "keys" / "private_key.pem")
    # ◄ mặc định: dist/Updater.exe
    parser.add_argument("--updater", type=Path, default=ROOT / "dist" / "Updater.exe")
    # ◄ tắt kèm Updater
    parser.add_argument("--no-updater", action="store_true", help="Không kèm Updater.exe vào gói")
    # ◄ trình cài đặt
    parser.add_argument("--setup", type=Path, help="Trình cài lần đầu. Mặc định: dist/<app_name>-Setup.exe")
    # ◄ tắt chép trình cài
    parser.add_argument("--no-setup", action="store_true", help="Không chép trình cài lần đầu ra nơi phát hành")
    # ◄ None (không truyền) khác với chuỗi rỗng
    parser.add_argument("--notes", default=None, help="Bỏ trống khi chạy tay: được hỏi trước khi phát hành")
    parser.add_argument("--force-restart", action="store_true",    # ◄ bản vá khẩn
                        help="Bản vá khẩn: phần mềm đang mở tự khởi động lại ngay khi tải xong")
    parser.add_argument("--no-self-test", action="store_true",    # ◄ bỏ chạy thử
                        help=f"Không chạy thử '{SELF_TEST_FLAG}' (chỉ dùng cho bản build cũ chưa hỗ trợ cờ này)")
    parser.add_argument("--confirm", action="store_true",    # ◄ luôn hỏi lại
                        help="Luôn in bảng tóm tắt và hỏi xác nhận (run_publish.py dùng khi CONFIRM = True)")
    parser.add_argument("-y", "--yes", action="store_true", help="Không hỏi gì (chạy tự động)")    # ◄ không hỏi
    args = parser.parse_args()    # ◄ đọc dòng lệnh; gặp tham số lặp thì giá trị sau cùng thắng
```

### Dòng 295–336 — `main()`: bổ sung giá trị, xác nhận, phát hành

```python
    build_dir, release_root = args.build_dir, args.release_root
    # ◄ hai tham số bắt buộc, kiểm bằng tay để báo cả tên thông số trong run_publish.py
    for value, option, name in ((build_dir, "--build-dir", "BUILD_DIR"), (release_root, "--release-root", "RELEASE_ROOT")):
        if value is None:
            raise SystemExit(f"Thiếu {option}: điền {name} ở đầu tệp run_publish.py (hoặc truyền tham số này)")

    version = args.version
    interactive = sys.stdin is not None and sys.stdin.isatty()    # ◄ True khi có bàn phím thật (không phải tệp, ống dẫn hay khung Output của trình soạn thảo)
    asked = interactive and not args.yes    # ◄ True khi có bàn phím và không có --yes
    if args.confirm and not args.yes and not interactive:    # ◄ được dặn "luôn hỏi" nhưng không có cách nào để hỏi
        # Được yêu cầu "luôn hỏi" mà không có bàn phím để hỏi: dừng lại, không lặng lẽ phát hành
        raise SystemExit("CONFIRM = True nhưng nơi chạy không nhận được bàn phím (ví dụ khung Output của trình soạn "
                         "thảo) nên không hỏi xác nhận được. Hãy chạy trong cửa sổ lệnh (Terminal) hoặc nhấp đúp "
                         "tệp; nếu chấp nhận phát hành không hỏi thì đặt CONFIRM = False trong run_publish.py.")
    # ◄ cần app_name và current_version
    section = json.loads(args.config.read_text(encoding="utf-8-sig"))[SECTION]
    if version is None:    # ◄ không ghi số thì tự tính
        version = next_version(release_root, section["app_name"], section.get("current_version", "0.0.0"))
    notes = args.notes
    if notes is None:    # ◄ không truyền --notes
        # ◄ hỏi nếu được, không thì để trống
        notes = _ask("Ghi chú phát hành (Enter để bỏ trống): ") if asked else ""
    # Số phiên bản do công cụ tự chọn, hoặc người chạy yêu cầu (--confirm): cho xem lại trước khi phát hành
    if asked and (args.confirm or args.version is None):    # ◄ hỏi khi có --confirm, hoặc số do công cụ tự chọn
        # ◄ bảng tóm tắt
        print(f"  Phiên bản   : {version}\n  Bản build   : {build_dir}\n  Nơi phát hành: {release_root}\n"
              f"  Ghi chú     : {notes or '(trống)'}\n"
              f"  Khởi động lại ngay: {'CÓ (bản vá khẩn)' if args.force_restart else 'không'}")
        # ◄ chỉ các câu trả lời "đồng ý" này mới đi tiếp
        if _ask("Phát hành? [y/N] ").lower() not in ("y", "yes", "c", "co", "có"):
            print("Đã hủy.")
            return 1    # ◄ hủy: mã thoát 1

    # ◄ tên trình cài mặc định theo app_name
    setup_exe = args.setup or ROOT / "dist" / f"{section['app_name']}-Setup.exe"
    manifest = publish(    # ◄ gọi hàm làm việc thật
        version=version, build_dir=build_dir.resolve(),    # ◄ build_dir đổi thành đường dẫn đầy đủ
        release_root=release_root, config_path=args.config, key_path=args.key,
        updater_exe=None if args.no_updater else args.updater.resolve(),    # ◄ --no-updater thì không kèm
        setup_exe=None if args.no_setup else setup_exe.resolve(),    # ◄ --no-setup thì không chép
        # ◄ dòng lệnh mặc định CÓ chạy thử
        notes=notes, force_restart=args.force_restart, self_test=not args.no_self_test)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))    # ◄ in bản kê khai vừa công bố
    print(f"Đã phát hành {manifest['app_name']} {manifest['version']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())    # ◄ trả mã thoát
```

`asked` sai khi không có bàn phím: lúc đó `--confirm` bị bỏ qua và công cụ phát hành luôn, không hỏi.

**Tóm tắt luồng chạy**
- `main()` đọc tham số → tự tính số phiên bản, hỏi ghi chú và xác nhận → `publish()`.
- Kiểm tra đầu vào → rà bí mật → chạy thử exe → mở khóa.
- Kiểm số phiên bản → chép `Setup.exe` → nén và chép gói.
- Ký → ghi `history/` → `latest.json.sig` → `latest.json`.

**Lưu ý khi sửa tệp này**
- Giữ thứ tự: gói trước, `latest.json` sau cùng. Đảo lại thì máy khách thấy bản mới khi gói chưa có.
- Thêm trường vào bản kê khai thì sửa cả `updater/manifest.py`.
- Đừng để hai người phát hành cùng lúc vào một thư mục: không có khóa loại trừ, tên tệp `.tmp` giống nhau.

## `update_server/server.py`

**Vai trò.** Máy chủ HTTP chỉ đọc cho cách B. Chạy độc lập trên máy chủ, chỉ cần thư viện chuẩn. Phía tải là
`updater/source.py` (dùng bởi Updater và trình cài đặt; phần mềm chính tải qua `Updater.exe`). Nó phục vụ đúng thư mục mà `publish.py` ghi ra. Bộ test:
`tests/test_update_server.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Khối thông số | 34–55 | `HOST`, `PORT`, `RELEASE_ROOT`, `LOG_DIR` |
| `resolve()` | 73–85 | Đổi URL thành tệp được phép tải |
| `list_apps()`, `index_page()` | 88–114 | Danh sách phần mềm, trang chủ |
| `UpdateHandler` | 117–178 | Xử lý từng yêu cầu |
| `UpdateServer` | 181–204 | Máy chủ đa luồng |
| `check_settings()`, `setup_logging()`... | 207–251 | Chuẩn bị |
| `main()` | 254–295 | Khởi động và chạy |

### Dòng 1–33 — Docstring và import

```python
# ◄ docstring: cách dùng và cấu trúc thư mục phát hành
"""
Máy chủ cập nhật nhỏ gọn: cho các máy trong mạng nội bộ TẢI bản phát hành qua HTTP. Chỉ đọc, không nhận
tệp gửi lên. Chỉ dùng thư viện có sẵn của Python (3.9 trở lên) nên chép riêng thư mục update_server sang
máy chủ là chạy được, không cần cài thêm gì.

CÁCH DÙNG: sửa khối THÔNG SỐ ngay bên dưới (HOST, PORT, RELEASE_ROOT) rồi CHẠY tệp này: nhấp đúp, nút Run
của trình soạn thảo, hoặc `python server.py`. Không có tham số dòng lệnh.

Một máy chủ phục vụ được nhiều phần mềm, mỗi phần mềm một thư mục do update_app/run_publish.py ghi ra:

    <RELEASE_ROOT>/DucQuan/latest.json, latest.json.sig, DucQuan-Setup.exe, packages/*.zip, history/*

Mở bằng trình duyệt: `/` là danh sách phần mềm kèm link tải trình cài đặt, `/health` để kiểm tra máy chủ.
Hướng dẫn từng bước: docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md.
"""
from __future__ import annotations

import html    # ◄ chống chèn mã HTML vào trang chủ
import json
import logging
import os
import re    # ◄ biểu thức chính quy
import shutil    # ◄ chép luồng tệp
import socket    # ◄ tùy chọn socket
import socketserver    # ◄ lớp TCPServer gốc
import sys
from http import HTTPStatus    # ◄ tên các mã trạng thái HTTP
# ◄ khung máy chủ HTTP có sẵn, mỗi kết nối một luồng
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from logging.handlers import RotatingFileHandler    # ◄ nhật ký tự xoay vòng
from pathlib import Path
from typing import List, Optional
from urllib.parse import quote, unquote, urlsplit    # ◄ mã hóa, giải mã, tách URL

```

### Dòng 34–56 — Khối thông số máy chủ

```python
# ╔════════════════════════════════════════════════════════════════════════════════════════════════════╗
# ║  THÔNG SỐ MÁY CHỦ — sửa ở đây rồi chạy tệp                                                          ║
# ╚════════════════════════════════════════════════════════════════════════════════════════════════════╝

# Địa chỉ lắng nghe:
#   "0.0.0.0"    mọi máy trong mạng nội bộ vào được (dùng khi chạy thật)
#   "127.0.0.1"  chỉ chính máy này vào được (dùng khi chạy thử)
HOST = "0.0.0.0"    # ◄ nghe trên mọi card mạng

# Cổng HTTP. Đổi cổng thì phải đổi cả "server" trong data/update_information.json của phần mềm
# (ví dụ "http://192.168.1.50:3838") và mở cổng mới trên tường lửa.
PORT = 3838    # ◄ cổng HTTP

# Thư mục chứa các bản phát hành: CHÍNH LÀ thư mục mà RELEASE_ROOT trong update_app/run_publish.py trỏ tới.
# Đường dẫn tương đối được tính từ thư mục chứa tệp này; hoặc ghi đường dẫn đầy đủ, ví dụ "D:/releases".
RELEASE_ROOT = "releases"    # ◄ thư mục phát hành

# Thư mục ghi nhật ký server.log (máy nào tải gì, lúc nào; tự xoay vòng 5 tệp x 2 MB).
# Đường dẫn tương đối được tính từ thư mục chứa tệp này.
LOG_DIR = "logs"    # ◄ thư mục nhật ký

# ══════════════════════════════════ Hết phần thông số ══════════════════════════════════

```

Máy chủ không có đăng nhập và không có HTTPS: ai tới được cổng này đều tải được. Chỉ dùng trong mạng nội bộ. Gói vẫn an
toàn khỏi bị tráo nhờ chữ ký, nhưng nội dung thì không được giữ kín.

### Dòng 57–71 — Hằng số an toàn

```python
HERE = Path(__file__).resolve().parent    # ◄ thư mục chứa server.py

# Chỉ trả các loại tệp do publish.py tạo. Lỡ để khóa ký hay tệp khác trong thư mục thì cũng không tải được.
CONTENT_TYPES = {    # ◄ danh sách cho phép: đuôi tệp → kiểu nội dung
    ".json": "application/json; charset=utf-8",
    ".sig": "text/plain; charset=us-ascii",
    ".zip": "application/zip",
    ".exe": "application/vnd.microsoft.portable-executable",
}
# Một phần của đường dẫn: không chứa ký tự đặc biệt của Windows, không kết thúc bằng dấu chấm/cách (gồm cả '..')
# ◄ một phần đường dẫn hợp lệ: không có \ / : * ? " < > | và ký tự điều khiển; ký tự cuối không là dấu chấm hay dấu cách
_SAFE_PART = re.compile(r'[^\\/:*?"<>|\x00-\x1f]*[^\\/:*?"<>|\x00-\x1f. ]')
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")    # ◄ ký tự điều khiển, để lọc khỏi nhật ký

logger = logging.getLogger("update_server")    # ◄ bộ ghi nhật ký của máy chủ

```

### Dòng 73–85 — `resolve()`: URL → tệp được phép tải

```python
def resolve(root: Path, url_path: str) -> Optional[Path]:
    """Tệp ứng với đường dẫn URL, None nếu không có hoặc không được phép tải. `root` phải là đường dẫn thật."""
    # ◄ bỏ phần ?query, giải mã %xx, tách theo /, bỏ phần rỗng
    parts = [part for part in unquote(urlsplit(url_path).path).split("/") if part]
    # ◄ phải có ít nhất <app>/<tệp>; chặn phần bắt đầu bằng dấu chấm (gồm ..) và ký tự lạ
    if len(parts) < 2 or any(part.startswith(".") or not _SAFE_PART.fullmatch(part) for part in parts):
        return None
    if Path(parts[-1]).suffix.lower() not in CONTENT_TYPES:    # ◄ chỉ các đuôi trong danh sách
        return None
    try:
        # ◄ strict=True: tệp phải tồn tại; resolve đi theo lối tắt tới đích thật
        path = root.joinpath(*parts).resolve(strict=True)
        # ◄ đích thật phải nằm trong root, nếu không ném ValueError
        path.relative_to(root)      # Chặn lối tắt/junction trỏ ra ngoài nơi phát hành
    except (OSError, ValueError):
        return None
    return path if path.is_file() else None    # ◄ thư mục thì không tải
```

Kiểm tra **sau** khi giải mã `%xx` nên `%2e%2e` hay `%5c` không lọt qua. Ví dụ: `/DucQuan/latest.json` được trả;
`/DucQuan/private_key.pem` và `/../server.py` trả 404.

### Dòng 88–99 — `list_apps()`

```python
def list_apps(root: Path) -> List[dict]:
    """Các phần mềm đang phát hành (đọc latest.json của từng thư mục con)."""
    apps = []
    # ◄ mỗi thư mục con là một phần mềm, sắp theo tên
    for folder in sorted(item for item in root.iterdir() if item.is_dir()):
        try:
            manifest = json.loads((folder / "latest.json").read_text(encoding="utf-8"))    # ◄ đọc bản kê khai
            # ◄ chỉ lấy ba trường để hiển thị, đổi thành chuỗi
            app = {key: str(manifest.get(key) or "") for key in ("version", "released_at", "notes")}
        except (OSError, ValueError, AttributeError):    # ◄ không có tệp, JSON hỏng, hoặc không phải đối tượng
            continue        # Thư mục chưa phát hành bản nào
        setup = folder / f"{folder.name}-Setup.exe"    # ◄ trình cài đặt theo quy ước tên
        # ◄ ** trải ba trường vào từ điển kết quả
        apps.append({"name": folder.name, **app, "setup": setup.name if setup.is_file() else ""})
    return apps
```

### Dòng 102–114 — `index_page()`: trang chủ HTML

```python
def index_page(apps: List[dict]) -> str:
    """Trang chủ: bảng phần mềm và link tải trình cài đặt."""
    rows = []
    for app in apps:
        # ◄ escape: ghi chú có < > không thành thẻ HTML
        cells = [html.escape(text) for text in (app["name"], app["version"], app["released_at"], app["notes"])]
        link = quote(f"/{app['name']}/{app['setup']}")    # ◄ quote mã hóa dấu cách, ký tự có dấu trong URL
        # ◄ chỉ có link khi có trình cài đặt
        cells.append(f'<a href="{link}">Tải trình cài đặt</a>' if app["setup"] else "")
        rows.append("<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>")    # ◄ ghép một hàng
    # ◄ bảng rỗng thì có dòng thông báo
    body = "".join(rows) or '<tr><td colspan="5">Chưa phát hành phần mềm nào.</td></tr>'
    # ◄ trả trọn trang; trình duyệt tự đóng các thẻ còn thiếu
    return ('<!DOCTYPE html><html lang="vi"><meta charset="utf-8"><title>Máy chủ cập nhật</title>'
            "<style>body{font:16px Segoe UI,sans-serif;margin:2rem}td,th{padding:.5rem 1rem;text-align:left;"
            "border-bottom:1px solid #ccc}</style><h1>Phần mềm đang phát hành</h1><table><tr><th>Phần mềm"
            f"<th>Phiên bản<th>Phát hành lúc (UTC)<th>Ghi chú<th></tr>{body}</table></html>")
```

### Dòng 117–129 — `UpdateHandler`: khai báo và GET/HEAD

```python
class UpdateHandler(BaseHTTPRequestHandler):
    """Xử lý GET/HEAD; mọi phương thức khác bị từ chối (501)."""
    server_version = "UpdateServer/1.0"    # ◄ tên máy chủ trong tiêu đề trả lời
    sys_version = ""    # ◄ giấu phiên bản Python
    # ◄ 60 giây không trao đổi được thì ngắt
    timeout = 60        # Máy khách treo quá lâu thì ngắt, không giữ luồng mãi

    def do_GET(self) -> None:  # pylint: disable=invalid-name    # ◄ thư viện tự gọi do_GET khi nhận GET
        """Trả tệp phát hành, trang danh sách hoặc trạng thái."""
        self._respond(with_body=True)    # ◄ gửi cả nội dung

    def do_HEAD(self) -> None:  # pylint: disable=invalid-name
        """Như GET nhưng không gửi nội dung."""
        self._respond(with_body=False)    # ◄ HEAD chỉ gửi tiêu đề
```

### Dòng 131–160 — `_respond()`: định tuyến và gửi tệp

```python
    def _respond(self, with_body: bool) -> None:
        root = self.server.release_root    # ◄ thư mục phát hành lưu ở đối tượng máy chủ
        route = urlsplit(self.path).path    # ◄ đường dẫn không kèm query
        if route == "/":    # ◄ trang chủ
            self._send_bytes(index_page(list_apps(root)).encode("utf-8"), "text/html; charset=utf-8", with_body)
            return
        if route == "/health":    # ◄ kiểm tra sống
            versions = {app["name"]: app["version"] for app in list_apps(root)}    # ◄ tên → phiên bản
            data = json.dumps({"status": "ok", "apps": versions}, ensure_ascii=False).encode("utf-8")
            self._send_bytes(data, "application/json; charset=utf-8", with_body)
            return
        path = resolve(root, self.path)    # ◄ các đường dẫn còn lại phải là tệp
        if path is None:
            self.send_error(HTTPStatus.NOT_FOUND)    # ◄ 404 cho cả "không có" và "không được phép"
            return
        content_type = CONTENT_TYPES[path.suffix.lower()]    # ◄ kiểu nội dung theo đuôi
        try:
            if path.suffix.lower() in (".json", ".sig"):    # ◄ tệp nhỏ
                # Đọc trọn rồi đóng ngay: publish.py thay các tệp này, không để máy khách chậm giữ chúng
                self._send_bytes(path.read_bytes(), content_type, with_body)    # ◄ đọc trọn vào bộ nhớ
                return
            # ◄ tệp lớn (zip, exe): chỉ mở, chưa đọc
            stream = open(path, "rb")   # pylint: disable=consider-using-with
        except OSError:    # ◄ tệp bị khóa hoặc ổ mạng lỗi
            logger.exception("Không đọc được %s", path)
            self.send_error(HTTPStatus.SERVICE_UNAVAILABLE)    # ◄ 503: thử lại sau
            return
        with stream:    # ◄ with đóng tệp khi xong
            # ◄ lấy kích thước từ chính tệp đang mở
            self._send_headers(content_type, os.fstat(stream.fileno()).st_size)
            if with_body:
                # ◄ gửi từng khối 256 KB, không nạp cả tệp vào bộ nhớ
                shutil.copyfileobj(stream, self.wfile, 256 * 1024)
```

Trong lúc một máy đang tải `Setup.exe`, tệp đó đang mở. Windows không cho `publish.py` thay nó, và `copy_setup` báo "đang có
máy chạy trình cài đặt". Máy chủ không hỗ trợ tải tiếp (`Range`): đứt giữa chừng thì tải lại từ đầu.

### Dòng 162–178 — Gửi dữ liệu, tiêu đề và ghi nhật ký

```python
    def _send_bytes(self, data: bytes, content_type: str, with_body: bool) -> None:
        self._send_headers(content_type, len(data))    # ◄ tiêu đề kèm độ dài
        if with_body:
            self.wfile.write(data)    # ◄ ghi nội dung ra kết nối

    def _send_headers(self, content_type: str, length: int) -> None:
        self.send_response(HTTPStatus.OK)    # ◄ dòng trạng thái 200
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))    # ◄ để máy khách biết khi nào đủ
        # Proxy/trình duyệt không được giữ latest.json cũ, nếu không máy khách sẽ không thấy bản mới
        self.send_header("Cache-Control", "no-cache")    # ◄ no-cache: phải hỏi lại máy chủ, không dùng bản cũ
        self.send_header("X-Content-Type-Options", "nosniff")    # ◄ trình duyệt không tự đoán kiểu tệp
        self.end_headers()    # ◄ kết thúc phần tiêu đề

    def log_message(self, format: str, *args) -> None:  # pylint: disable=redefined-builtin
        """Ghi qua logging (có tệp nhật ký) thay cho stderr."""
        # ◄ IP máy khách + nội dung đã lọc ký tự điều khiển, chống giả dòng nhật ký
        logger.info("%s %s", self.client_address[0], _CONTROL.sub("?", format % args))
```

### Dòng 181–196 — `UpdateServer`: mở cổng

```python
class UpdateServer(ThreadingHTTPServer):
    """Mỗi máy khách một luồng; `release_root` là thư mục phát hành."""
    daemon_threads = True    # ◄ luồng phục vụ không ngăn chương trình thoát
    # Trên Windows, tùy chọn này cho HAI máy chủ cùng nghe một cổng mà không báo lỗi
    allow_reuse_address = os.name != "nt"    # ◄ chỉ cho dùng lại địa chỉ khi không phải Windows

    def __init__(self, host: str, port: int, root: Path) -> None:
        self.release_root = root.resolve()    # ◄ đường dẫn thật, để relative_to trong resolve() đúng
        super().__init__((host, port), UpdateHandler)    # ◄ gọi lớp cha: tạo socket, bind, listen

    def server_bind(self) -> None:
        """Giữ độc quyền cổng; bỏ bước tra tên máy của HTTPServer vì nó có thể treo vài giây khi DNS chậm."""
        if os.name == "nt":
            # ◄ SO_EXCLUSIVEADDRUSE: chương trình khác không chiếm chung cổng được
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)    # ◄ gọi thẳng bước bind của TCPServer, bỏ qua HTTPServer
        # ◄ tự điền hai thuộc tính mà HTTPServer lẽ ra điền
        self.server_name, self.server_port = self.server_address[:2]
```

### Dòng 198–210 — `handle_error()` và `local_path()`

```python
    def handle_error(self, request, client_address) -> None:
        """Máy khách ngắt giữa chừng là chuyện thường: một dòng nhật ký là đủ."""
        error = sys.exc_info()[1]    # ◄ ngoại lệ đang xử lý
        if isinstance(error, (ConnectionError, TimeoutError)):    # ◄ rớt mạng hoặc quá thời gian
            logger.info("%s ngắt kết nối giữa chừng", client_address[0])    # ◄ ghi ngắn
        else:
            logger.exception("Lỗi khi phục vụ %s", client_address[0])    # ◄ lỗi khác: ghi kèm traceback


def local_path(value: str) -> Path:
    """Đường dẫn ghi trong khối THÔNG SỐ: tương đối thì tính từ thư mục chứa tệp này, đầy đủ thì giữ nguyên."""
    return HERE / value.strip()    # ◄ ghép sau HERE; nếu value là đường dẫn đầy đủ thì phép / giữ nguyên value

```

### Dòng 212–233 — `check_settings()` và `lan_addresses()`

```python
def check_settings() -> Path:
    """Kiểm tra khối THÔNG SỐ, trả thư mục phát hành. Sai thì dừng kèm lời giải thích cách sửa."""
    if not isinstance(HOST, str) or not HOST.strip():    # ◄ HOST phải là chuỗi có nội dung
        raise SystemExit('HOST ở đầu tệp phải là chuỗi, ví dụ "0.0.0.0" hoặc "127.0.0.1".')
    # ◄ loại bool riêng vì True cũng là int trong Python
    if isinstance(PORT, bool) or not isinstance(PORT, int) or not 0 <= PORT <= 65535:
        raise SystemExit(f"PORT = {PORT!r} không hợp lệ: phải là số nguyên từ 1 đến 65535, ví dụ 3838 "
                         "(0 = để Windows tự chọn một cổng trống, chỉ dùng khi chạy thử).")
    if not isinstance(RELEASE_ROOT, str) or not RELEASE_ROOT.strip():    # ◄ thư mục phát hành phải được điền
        raise SystemExit("Chưa điền RELEASE_ROOT ở đầu tệp (thư mục chứa các bản phát hành).")
    root = local_path(RELEASE_ROOT)    # ◄ đổi sang đường dẫn đầy đủ
    if not root.is_dir():    # ◄ phải tồn tại; không tự tạo để lộ lỗi gõ sai
        raise SystemExit(f"Không thấy thư mục phát hành {root}. Tạo thư mục đó, hoặc sửa RELEASE_ROOT ở đầu tệp.")
    return root


def lan_addresses() -> List[str]:
    """Địa chỉ IPv4 của máy này trong mạng nội bộ (để in ra cho dễ chép)."""
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)    # ◄ hỏi các IPv4 của tên máy này
    except OSError:    # ◄ hỏi không được thì trả rỗng
        return []
    # ◄ bỏ trùng, bỏ 127.x, sắp xếp
    return sorted({info[4][0] for info in infos if not info[4][0].startswith("127.")})
```

Điều kiện ở dòng 216 chấp nhận `0`: Windows tự chọn một cổng trống, bộ test dùng cách này. Đừng dùng `0` khi chạy thật, vì cổng đổi sau mỗi lần mở và không khớp với `server` trong cấu hình của các máy người dùng.

### Dòng 236–251 — `setup_logging()`

```python
def setup_logging(log_dir: Path) -> None:
    """Nhật ký ra màn hình và logs/server.log (xoay vòng 5 tệp x 2 MB)."""
    # ◄ mỗi dòng có ngày giờ máy chủ
    formatter = logging.Formatter("%(asctime)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    handlers: List[logging.Handler] = []
    if sys.stderr is not None:    # ◄ pythonw không có stderr
        handlers.append(logging.StreamHandler(sys.stderr))    # ◄ ghi ra màn hình
    try:
        log_dir.mkdir(parents=True, exist_ok=True)    # ◄ tạo thư mục logs
        # ◄ đầy 2 MB thì xoay, giữ 5 tệp cũ
        handlers.append(RotatingFileHandler(log_dir / "server.log", maxBytes=2_000_000, backupCount=5,
                                            encoding="utf-8"))
    except OSError as exc:    # ◄ không ghi được vẫn chạy tiếp
        print(f"Không ghi được nhật ký vào {log_dir}: {exc}")
    for handler in handlers:
        handler.setFormatter(formatter)    # ◄ cùng một định dạng
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)    # ◄ ghi từ mức INFO
```

### Dòng 254–279 — `main()`: khởi động

```python
def main() -> int:
    """Chạy máy chủ theo khối THÔNG SỐ ở đầu tệp cho tới khi nhấn Ctrl+C."""
    root = check_settings()    # ◄ dừng nếu thông số sai
    host = HOST.strip()
    try:
        server = UpdateServer(host, PORT, root)    # ◄ mở cổng
    except (OSError, OverflowError, TypeError) as exc:    # ◄ cổng bận, không có quyền, địa chỉ sai...
        raise SystemExit(f"Không mở được {host}:{PORT} ({exc}). Cổng có thể đang được chương trình khác dùng: "
                         "đổi PORT ở đầu tệp hoặc tắt chương trình đó.") from exc

    setup_logging(local_path(LOG_DIR))    # ◄ bật nhật ký sau khi mở cổng thành công
    print(f"Thư mục phát hành: {server.release_root}")
    for app in list_apps(server.release_root):
        print(f"  {app['name']} {app['version']}")
    addresses = lan_addresses() if host == "0.0.0.0" else [host]    # ◄ nghe mọi card thì liệt kê IP thật
    # ◄ gợi ý giá trị điền vào "server"
    print("Điền một trong các địa chỉ sau vào \"server\" trong data/update_information.json:")
    for address in addresses:
        print(f"  http://{address}:{server.server_port}")
    print("Dừng máy chủ: Ctrl+C", flush=True)
    with server:    # ◄ with đóng socket khi thoát
        try:
            server.serve_forever()    # ◄ phục vụ tới khi bị dừng
        except KeyboardInterrupt:    # ◄ Ctrl+C
            print("Đã dừng.")
    return 0

```

### Dòng 281–295 — Điểm chạy

```python
if __name__ == "__main__":
    for output in (sys.stdout, sys.stderr):    # ◄ chuẩn hóa hai luồng ra
        if output is not None:    # ◄ có thể là None khi không có console
            output.reconfigure(encoding="utf-8", errors="replace")    # ◄ in được tiếng Việt
    try:
        sys.exit(main())    # ◄ chạy máy chủ
    except SystemExit as stop:    # ◄ bắt cả lỗi cấu hình lẫn lần thoát bình thường
        # ◄ lỗi kèm chữ và có bàn phím
        if isinstance(stop.code, str) and sys.stdin is not None and sys.stdin.isatty():
            print(stop.code)
            try:
                # ◄ chờ để kịp đọc
                input("Nhấn Enter để đóng...")      # Nhấp đúp: kịp đọc lỗi trước khi cửa sổ đóng
            except EOFError:
                pass        # stdin là NUL (chạy từ Task Scheduler): Windows vẫn coi là bàn phím
            sys.exit(1)    # ◄ thoát báo lỗi
        raise    # ◄ còn lại: cho thoát như thường
```

**Tóm tắt luồng chạy**
- `main()` → `check_settings()` → `UpdateServer()` mở cổng → `setup_logging()` → `serve_forever()`.
- Mỗi yêu cầu: một luồng mới → `do_GET`/`do_HEAD` → `_respond()`.
- `_respond()`: trang chủ, `/health`, hoặc `resolve()` rồi gửi tệp.

**Lưu ý khi sửa tệp này**
- Thêm loại tệp được tải thì thêm vào `CONTENT_TYPES`; đừng thêm `.pem`.
- Giữ cả hai lớp chặn của `resolve()` (lọc tên và `relative_to`).
- Đổi `PORT` thì đổi `server` trong cấu hình, mở tường lửa, và đóng gói lại trình cài đặt.
