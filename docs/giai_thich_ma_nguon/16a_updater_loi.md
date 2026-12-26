# Updater.exe: cấu hình, bản kê khai, chữ ký, nguồn tải, tiện ích tệp và Windows

Nhóm tệp này là phần "móng" của trình cập nhật tự động `Updater.exe` (thư mục `update_app/`): các điểm vào để
chạy và đóng gói, bảng lỗi và mã thoát, cách đọc tệp cấu hình dùng chung với phần mềm chính, định dạng và việc
kiểm tra bản kê khai `latest.json`, chữ ký số Ed25519, cách đọc tệp từ máy chủ web hoặc thư mục chia sẻ, các
thao tác tệp an toàn và vài hàm Windows gọi qua `ctypes`. Các bước dùng tới chúng (tải gói, thay tệp, khôi phục,
dòng lệnh, trình cài lần đầu) nằm ở tài liệu [16b_updater_tai_cai_dat.md](16b_updater_tai_cai_dat.md).

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`update_app/updater/__init__.py`](../../update_app/updater/__init__.py) | 11 | Đánh dấu gói `updater`, giữ số phiên bản của trình cập nhật |
| [`update_app/updater/__main__.py`](../../update_app/updater/__main__.py) | 7 | Cho phép chạy `python -m updater ...` khi phát triển |
| [`update_app/updater_entry.py`](../../update_app/updater_entry.py) | 7 | Điểm vào để PyInstaller đóng gói `Updater.exe` |
| [`update_app/setup_entry.py`](../../update_app/setup_entry.py) | 7 | Điểm vào để PyInstaller đóng gói `<app_name>-Setup.exe` |
| [`update_app/updater/errors.py`](../../update_app/updater/errors.py) | 26 | Các lớp lỗi và bảng mã thoát |
| [`update_app/updater/config.py`](../../update_app/updater/config.py) | 147 | Đọc `data/update_information.json`, tính các đường dẫn làm việc trong `.updates` |
| [`update_app/updater/manifest.py`](../../update_app/updater/manifest.py) | 119 | Định dạng `latest.json`, kiểm tra hợp lệ, kiểm chữ ký theo cấu hình |
| [`update_app/updater/signing.py`](../../update_app/updater/signing.py) | 81 | Ký và kiểm chữ ký Ed25519, tạo cặp khóa |
| [`update_app/updater/source.py`](../../update_app/updater/source.py) | 87 | Đọc tệp từ URL http(s) hoặc thư mục chia sẻ |
| [`update_app/updater/fsutil.py`](../../update_app/updater/fsutil.py) | 106 | Ghi tệp nguyên tử, thử lại khi tệp bị khóa, chặn zip-slip, băm SHA-256 |
| [`update_app/updater/winapi.py`](../../update_app/updater/winapi.py) | 101 | Khóa liên tiến trình (mutex), chờ tiến trình thoát, mở chương trình tách rời |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

**Bức tranh chung (nên đọc trước khi vào từng tệp)**

- Phần mềm chính KHÔNG tự tải hay tự thay tệp. `src/services/update_service.py` chỉ mở `Updater.exe` với một
  trong hai lệnh: `stage` (tải ngầm, do `UpdateService.run_stage()` gọi trong luồng nền, được hẹn giờ ở
  `App._periodic_update_check()` của `src/main.py`) và `apply` (cài, do `UpdateService.spawn_apply()` gọi khi
  phần mềm thoát, khi khởi động mà đã có gói chờ, hoặc khi có bản vá khẩn).
- Lệnh `stage`: đọc `latest.json` và `latest.json.sig` (`source.py`) → kiểm chữ ký rồi mới đọc nội dung
  (`manifest.py` gọi `signing.py`) → tải gói zip, kiểm kích thước và SHA-256 → ghi `.updates/staged.json`.
- Lệnh `apply`: giữ khóa liên tiến trình (`winapi.py`) → chờ phần mềm tắt hẳn → kiểm lại chữ ký và mã băm →
  giải nén → đổi chỗ từng tệp có nhật ký `journal.json` (`fsutil.py` lo phần ghi nguyên tử, thử lại) → chạy thử
  bản mới → chốt, hoặc khôi phục bản cũ.
- Thứ tự phụ thuộc giữa các module (module sau dùng module trước): `errors` → `config` → `fsutil` → `signing` →
  `manifest` → `source` → `winapi` → `stage` → `apply` → `cli` / `install`.
- Mọi thứ Updater ghi ra đều nằm trong thư mục ẩn `<thư mục cài đặt>/.updates` (xem lớp `Context` ở `config.py`):
  `staged.json`, `packages/`, `new/`, `backup/`, `previous/`, `bad_versions.json`, `logs/updater.log`.

---

## `update_app/updater/__init__.py`

**Vai trò.** Biến thư mục `updater/` thành một gói Python và giữ số phiên bản của chính trình cập nhật.
`__version__` được `source.py` đưa vào tiêu đề `User-Agent` khi tải qua HTTP; `cli.py` in nó ra với tùy chọn
`--version` và ghi vào dòng log đầu tiên của mỗi lần chạy.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring gói | 1–10 | Tóm tắt nguyên tắc hoạt động của Updater |
| `__version__` | 11 | Số phiên bản của trình cập nhật |

### Dòng 1–11 — Docstring gói và số phiên bản

```python
# ◄ docstring của gói: nguyên tắc "người dùng không phải thao tác gì" và hai lệnh chính stage / apply
"""
Trình cập nhật tự động (Updater.exe) cho phần mềm Window_App_Template.

Nguyên tắc: người dùng KHÔNG phải thao tác gì.
- Phần mềm chính gọi `Updater.exe stage` chạy ngầm: tải gói mới về và kiểm tra chữ ký.
- Khi phần mềm thoát (hoặc lúc khởi động nếu đã có gói chờ), nó gọi `Updater.exe apply`:
  chờ phần mềm tắt hẳn, thay tệp, ghi nhật ký để khôi phục nếu lỗi, rồi mở lại phần mềm.

Xem README.md của thư mục update_app để biết kế hoạch triển khai đầy đủ.
"""
__version__ = "1.0.0"       # ◄ phiên bản của CHÍNH trình cập nhật, không phải phiên bản phần mềm chính
```

`__version__` không liên quan tới `current_version` trong `data/update_information.json` (đó mới là phiên bản
của phần mềm chính, do `tools/publish.py` ghi vào gói). Số này chỉ giúp bạn nhìn log
`.updates/logs/updater.log` mà biết máy đó đang chạy Updater đời nào.

**Tóm tắt luồng chạy**
- Lệnh `import updater...` đầu tiên của tiến trình chạy tệp này đúng một lần, tạo biến `updater.__version__`.
- `source.py` và `cli.py` lấy số này bằng `from updater import __version__`.

**Lưu ý khi sửa tệp này**
- Số phiên bản không tự tăng. Khi sửa hành vi của Updater, hãy tự đổi số để phân biệt trong log.
- Đừng import module con ở đây: `source.py` import ngược `updater.__version__`, thêm import dễ tạo vòng lặp import
  và làm mọi lệnh khởi động chậm hơn.

---

## `update_app/updater/__main__.py`

**Vai trò.** Cho phép chạy trình cập nhật từ mã nguồn bằng `python -m updater ...` (không cần đóng gói). Bộ kiểm
thử (`update_app/tests/test_updater.py`, hàm `_cli`) và phần "xử lý sự cố" của `update_app/README.md` dùng cách
này. Toàn bộ việc thật nằm ở `updater/cli.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Import | 2–4 | Lấy `sys` và hàm `main` của `cli.py` |
| Khối chạy chính | 6–7 | Gọi `main()` và trả mã thoát |

### Dòng 1–7 — Chạy gói bằng `python -m updater`

```python
"""Cho phép chạy `python -m updater ...` khi phát triển (bản đóng gói là Updater.exe)."""
import sys                              # ◄ cần sys.exit để trả mã thoát về cho hệ điều hành

from updater.cli import main            # ◄ hàm điểm vào dòng lệnh thật sự (đọc tham số, chạy lệnh, trả mã thoát)

if __name__ == "__main__":              # ◄ chỉ đúng khi tệp được CHẠY (python -m updater), sai khi bị import
    sys.exit(main())                    # ◄ số nguyên main() trả về (0, 10, 2, 3, 4, 5) thành mã thoát tiến trình
```

Khi gõ `python -m updater`, Python tìm gói `updater` trong thư mục hiện tại rồi chạy tệp `__main__.py` của gói.
Vì vậy phải đứng ở `update_app/` (hoặc đưa thư mục đó vào `PYTHONPATH`). Ví dụ xem trạng thái một máy:

```powershell
cd update_app
python -m updater --install-dir "$env:LOCALAPPDATA\Programs\DucQuan" status
```

**Tóm tắt luồng chạy**
- `python -m updater <lệnh>` → Python nạp `updater/__init__.py` → chạy `__main__.py` → `cli.main()` → `sys.exit(mã)`.

---

## `update_app/updater_entry.py`

**Vai trò.** Tệp kịch bản ba dòng để PyInstaller có điểm vào khi đóng gói `Updater.exe`. `update_app/build_exe.py`
(hàm `build_updater()`) gọi PyInstaller với tệp này, tùy chọn `--noconsole` (không có cửa sổ dòng lệnh) và
`--paths <update_app>` để tìm được gói `updater`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Import | 2–4 | Lấy `main` của `updater/cli.py` |
| Khối chạy chính | 6–7 | Gọi `main()` và trả mã thoát |

### Dòng 1–7 — Điểm vào của `Updater.exe`

```python
"""Điểm vào khi đóng gói Updater.exe bằng PyInstaller (xem build_exe.py)."""
import sys                              # ◄ sys.exit: mã thoát của Updater.exe là thứ phần mềm chính đọc

from updater.cli import main            # ◄ cùng hàm main() với cách chạy `python -m updater`

if __name__ == "__main__":              # ◄ trong exe, tệp này chính là chương trình chính nên điều kiện luôn đúng
    sys.exit(main())                    # ◄ chạy lệnh (stage/apply/...) rồi thoát với mã tương ứng
```

**Vì sao viết như vậy.** PyInstaller cần một tệp kịch bản làm gốc. Để mã thật vẫn nằm trong gói `updater` (các
lệnh `from updater... import ...` chạy giống hệt lúc phát triển), điểm vào chỉ gọi lại `cli.main()`.

**Tóm tắt luồng chạy**
- `Updater.exe <tham số>` → phần khởi động của PyInstaller → `updater_entry.py` → `cli.main()` → mã thoát.

**Lưu ý khi sửa tệp này**
- Sửa mã trong `updater/` xong phải đóng gói lại rồi phát hành: máy người dùng chạy tệp exe, không chạy mã nguồn.
  Cách đóng gói: đặt `TARGET` ở đầu `update_app/build_exe.py` (`"updater"` chỉ làm `Updater.exe`; `"all"` làm cả trình
  cài lần đầu, vốn dùng chung mã này) rồi chạy tệp đó. Gõ `python build_exe.py updater` vẫn được.

---

## `update_app/setup_entry.py`

**Vai trò.** Điểm vào để PyInstaller đóng gói trình cài lần đầu `<app_name>-Setup.exe`. `build_exe.py` (hàm
`build_setup()`) dùng tệp này với `--console` (có cửa sổ để in tiến độ) và `--add-data` để nhét kèm một bản
`update_information.json` (nơi tải + khóa công khai) vào trong exe.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Import | 2–4 | Lấy `main` của `updater/install.py` |
| Khối chạy chính | 6–7 | Gọi `main()` và trả mã thoát |

### Dòng 1–7 — Điểm vào của `<app_name>-Setup.exe`

```python
"""Điểm vào khi đóng gói <app_name>-Setup.exe bằng PyInstaller (xem build_exe.py)."""
import sys                              # ◄ sys.exit: trả mã thoát cho kịch bản triển khai hàng loạt (GPO...)

from updater.install import main        # ◄ khác updater_entry.py ở đúng dòng này: main của trình CÀI ĐẶT

if __name__ == "__main__":              # ◄ luôn đúng khi chạy từ exe
    sys.exit(main())                    # ◄ cài xong trả 0; lỗi trả 2/3/4 (xem install.py và errors.py)
```

**Tóm tắt luồng chạy**
- Nhấp đúp `DucQuan-Setup.exe` → `setup_entry.py` → `install.main()` (giải thích ở tài liệu 16b).

---

## `update_app/updater/errors.py`

**Vai trò.** Định nghĩa bốn lớp lỗi và sáu mã thoát dùng chung cho cả Updater lẫn trình cài đặt. Các module khác
`raise` những lỗi này; `cli.py` và `install.py` bắt chúng ở tầng ngoài cùng rồi đổi thành mã thoát. Phần mềm chính
(`UpdateService.run_stage()` trong `src/services/update_service.py`) đọc mã thoát của lệnh `stage`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| `UpdateError` | 4–5 | Lỗi gốc của mọi lỗi cập nhật |
| `ConfigError` | 8–9 | Tệp cấu hình thiếu hoặc sai |
| `VerificationError` | 12–13 | Chữ ký, mã băm, cấu trúc bản kê khai hoặc đường dẫn trong gói không hợp lệ |
| `BusyError` | 16–17 | Đang có trình cập nhật khác, hoặc phần mềm chưa thoát |
| Các hằng `EXIT_*` | 20–26 | Mã thoát của tiến trình |

### Dòng 1–17 — Các lớp lỗi

```python
"""Các lỗi và mã thoát của trình cập nhật (phần mềm chính đọc mã thoát của lệnh `stage`)."""


class UpdateError(Exception):           # ◄ lỗi gốc: bắt `except UpdateError` là bắt được cả ba lớp con bên dưới
    """Lỗi chung khi cập nhật."""


class ConfigError(UpdateError):         # ◄ do config.load_config() ném -> cli.main() đổi thành mã thoát 2
    """Tệp cấu hình cập nhật thiếu/sai."""


class VerificationError(UpdateError):   # ◄ do signing/manifest/fsutil/stage/apply ném khi dữ liệu không đáng tin
    """Bản kê khai hoặc gói cập nhật không qua được kiểm tra chữ ký/mã băm."""


class BusyError(UpdateError):           # ◄ do winapi.updater_lock(), cli._wait_until_closed(), install._require_closed() ném
    """Một trình cập nhật khác đang chạy, hoặc phần mềm chưa thoát kịp."""
```

Cả ba lớp con đều kế thừa `UpdateError`, nên thứ tự các khối `except` quan trọng: phải bắt lớp con trước, lớp
gốc sau. `cli._cmd_apply()` bắt `BusyError` trước `UpdateError`; `install.main()` bắt `BusyError`, `ConfigError`
rồi mới tới `UpdateError`. Đảo thứ tự thì mọi lỗi sẽ rơi hết vào nhánh `UpdateError` (mã 4).

### Dòng 20–26 — Bảng mã thoát

```python
# Mã thoát
EXIT_OK = 0              # Thành công / không có gì mới
EXIT_UPDATE = 10         # stage: đã có gói chờ cài; apply/update: đã cài bản mới
EXIT_CONFIG = 2          # Cấu hình lỗi
EXIT_BUSY = 3            # Đang có trình cập nhật khác chạy, hoặc hết thời gian chờ phần mềm thoát
EXIT_FAILED = 4          # Lỗi (mạng, chữ ký, ghi tệp...) - phần mềm giữ nguyên phiên bản cũ
EXIT_ROLLED_BACK = 5     # Đã cài nhưng bản mới không khởi động được -> đã quay về bản cũ
```

Mã thoát là con số tiến trình trả về cho bên đã mở nó (trong PowerShell xem bằng `$LASTEXITCODE`). Bảng dưới gom
lại chỗ từng mã được trả, lấy từ `cli.py` và `install.py`:

| Mã | Hằng | Lệnh nào trả, khi nào |
|---|---|---|
| 0 | `EXIT_OK` | `stage`: không có bản mới. `apply`/`update`: không có gói nào để cài. `rollback`: đã quay lại xong. `check`: đang dùng bản mới nhất. `status`: luôn 0. Setup: cài xong |
| 10 | `EXIT_UPDATE` | `stage`: có gói đã tải, đang chờ cài. `apply`/`update`: đã cài bản mới. `check`: máy chủ có bản mới hơn |
| 2 | `EXIT_CONFIG` | Mọi lệnh: không đọc được `data/update_information.json` (`ConfigError`). Setup: cấu hình đóng sẵn trong exe bị lỗi |
| 3 | `EXIT_BUSY` | `stage`: một trình cập nhật khác đang giữ khóa (bỏ qua lượt này). `apply`/`update`: chờ khóa quá 10 phút, hoặc phần mềm chưa thoát sau `--wait-timeout`. Setup: phần mềm đang chạy hoặc đang có trình cập nhật khác |
| 4 | `EXIT_FAILED` | Lỗi mạng, chữ ký, mã băm, ghi tệp... Thư mục cài đặt được giữ (hoặc đã được trả về) phiên bản cũ |
| 5 | `EXIT_ROLLED_BACK` | `apply --relaunch` / `update`: đã cài, mở lại, nhưng bản mới thoát với mã lỗi trong thời gian theo dõi → đã quay về bản cũ |

Ba điều dễ nhầm:

- Phần mềm chính không dựa hẳn vào mã thoát. `run_stage()` coi 0, 3, 10 là bình thường, các mã khác chỉ ghi một
  dòng cảnh báo; kết quả "có gói chờ hay không" được đọc từ tệp `.updates/staged.json`.
- Mã 2 cũng là mã mà `argparse` dùng khi gõ sai tham số, nên thấy mã 2 thì kiểm tra cả câu lệnh lẫn tệp cấu hình.
- Ngoại lệ không được khối `except` nào bắt thì không có trong bảng. Chạy từ mã nguồn, Python in vết lỗi rồi
  thoát với mã 1. Bản `Updater.exe` được đóng gói kiểu không console, nên với loại lỗi này PyInstaller bật một hộp
  thoại báo lỗi (kèm vết lỗi) lên màn hình người dùng thay vì im lặng, tiến trình nằm chờ tới khi hộp thoại được
  đóng, và `updater.log` không có dòng nào về lỗi đó. `_cmd_apply()` có khối bắt mọi `Exception`; `_cmd_stage()`,
  `_cmd_check()` và `install.main()` chỉ bắt `UpdateError`/`OSError` (xem tài liệu 16b).

**Tóm tắt luồng chạy**
- Module bên dưới phát hiện vấn đề → `raise ConfigError / VerificationError / BusyError / UpdateError(...)`.
- Lỗi nổi lên tới `cli._cmd_*()` hoặc `install.main()` → ghi log → trả hằng `EXIT_*` tương ứng.
- `sys.exit(main())` ở tệp điểm vào biến hằng đó thành mã thoát của `Updater.exe` / `Setup.exe`.

**Lưu ý khi sửa tệp này**
- Đừng đổi giá trị các mã đang dùng: `src/services/update_service.py` viết cứng `(0, 3, 10)`, tài liệu hướng dẫn
  và bộ kiểm thử cũng dựa vào các con số này.
- Thêm lớp lỗi mới thì cho kế thừa `UpdateError`, nếu không các khối `except UpdateError` hiện có sẽ bỏ sót nó.

---

## `update_app/updater/config.py`

**Vai trò.** Đọc tệp cấu hình `data/update_information.json` (dùng chung với phần mềm chính) thành đối tượng
`UpdateConfig`, và gói nó cùng thư mục cài đặt vào `Context` - nơi tính sẵn mọi đường dẫn trong `.updates`.
`cli.main()` gọi `load_context()` ở đầu mỗi lệnh; `install.py` gọi `load_config()` và tự dựng `Context`;
`fsutil.py`, `cli.py`, `tools/publish.py` dùng hằng `WORK_DIR_NAME`, `SECTION`. Tệp chỉ dựa vào `errors.ConfigError`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–19 | Mô tả định dạng tệp cấu hình |
| Import, hằng số | 20–34 | `CONFIG_RELATIVE`, `SECTION`, `WORK_DIR_NAME` |
| `UpdateConfig` | 37–45 | Sáu trường đọc từ mục `Update_app` |
| `Context` | 48–94 | Thư mục cài đặt + cấu hình + các đường dẫn làm việc |
| `default_install_dir()` | 97–101 | Thư mục cài đặt khi không truyền `--install-dir` |
| `load_config()` | 104–141 | Đọc, kiểm tra tệp cấu hình; sai thì ném `ConfigError` |
| `load_context()` | 144–147 | Tạo `Context` cho một thư mục cài đặt |

### Dòng 1–19 — Docstring: định dạng tệp cấu hình

```python
# ◄ docstring đầu tệp: ví dụ nội dung data/update_information.json và ý nghĩa hai trường dễ nhầm
"""
Đọc cấu hình cập nhật và xác định các đường dẫn làm việc.

Cấu hình dùng CHUNG tệp với phần mềm chính: `<thư mục cài đặt>/data/update_information.json`

    {
        "Update_app": {
            "server": "\\\\fileserver\\releases"  hoặc  "https://update.congty.vn/releases",
            "app_name": "DucQuan",
            "current_version": "1.0.0",
            "exe_name": "DucQuan.exe",
            "public_key": "<khóa công khai Ed25519, base64>"
        }
    }

- `current_version` do công cụ phát hành ghi vào gói, nên sau khi thay tệp phiên bản tự đúng.
- `public_key` để trống thì trình cập nhật TỪ CHỐI cài, trừ khi đặt `"allow_unsigned": true`
  (chỉ nên dùng khi thử nghiệm).
"""
```

Ý nghĩa từng trường:

- `server`: nơi phát hành, là thư mục (ổ đĩa, thư mục chia sẻ `\\máy\thư_mục`) hoặc URL `http(s)://`. Trong tệp
  JSON mỗi dấu `\` phải viết thành `\\`.
- `app_name`: tên thư mục con của phần mềm trên nơi phát hành, cũng là một phần tên gói zip và tên khóa liên tiến
  trình. Phải trùng `APP_NAME_SYSTEM` trong `src/utils/constants.py`, nếu không phần mềm chính tắt việc cập nhật.
- `current_version`: phiên bản đang cài. Không ai sửa tay: `tools/publish.py` ghi số mới vào bản
  `update_information.json` nằm TRONG gói, nên khi Updater thay tệp xong thì số phiên bản tự đổi theo.
- `exe_name`: tên tệp exe của phần mềm chính (để chờ nó thoát, chạy thử, mở lại).
- `public_key`: khóa công khai dùng kiểm chữ ký `latest.json`. `publish.py` cũng tự ghi khóa này vào gói.

Phần mềm chính đọc cùng tệp này bằng hàm `load_update_config()` trong `src/services/update_service.py`, với một
lớp `UpdateConfig` riêng của nó (trùng tên nhưng là hai chương trình khác nhau, không dùng chung mã).

### Dòng 20–34 — Import và hằng số

```python
from __future__ import annotations      # ◄ chú thích kiểu không bị tính lúc chạy: viết được `bytes | None`, tên lớp khai báo sau

import json                             # ◄ đọc tệp cấu hình dạng JSON
import sys                              # ◄ sys.frozen / sys.executable: biết đang chạy exe hay mã nguồn
from dataclasses import dataclass       # ◄ tự sinh __init__, __repr__, __eq__ cho lớp chỉ chứa dữ liệu
from pathlib import Path                # ◄ đường dẫn hướng đối tượng, ghép bằng toán tử /
from typing import Optional             # ◄ Optional[Path] = "Path hoặc None"

from updater.errors import ConfigError  # ◄ lỗi riêng cho cấu hình -> mã thoát 2

CONFIG_RELATIVE = Path("data") / "update_information.json"   # ◄ vị trí tệp cấu hình tính từ thư mục cài đặt
SECTION = "Update_app"                  # ◄ tên mục trong tệp JSON; publish.py cũng dùng hằng này để ghi
# Thư mục làm việc của trình cập nhật, nằm TRONG thư mục cài đặt để việc đổi tên tệp luôn
# cùng ổ đĩa (đổi tên = tức thời, không bao giờ để lại tệp ghi dở).
WORK_DIR_NAME = ".updates"              # ◄ tên thư mục làm việc (được đặt thuộc tính ẩn ở fsutil.ensure_work_dir)
```

**Vì sao viết như vậy.** Toàn bộ cơ chế "thay tệp không bao giờ dở dang" dựa vào việc ĐỔI TÊN tệp. Windows chỉ
đổi tên tức thời khi nguồn và đích cùng một ổ đĩa; khác ổ thì phải chép rồi xóa, và `os.replace()` sẽ báo lỗi.
Đặt `.updates` ngay trong thư mục cài đặt bảo đảm tệp giải nén, bản sao lưu và tệp đang dùng luôn cùng ổ.
`fsutil.safe_relative()` còn cấm gói cập nhật ghi vào thư mục này.

### Dòng 37–45 — `UpdateConfig`: nội dung tệp cấu hình

```python
@dataclass(frozen=True)                 # ◄ frozen=True: tạo xong không gán lại được trường nào (đối tượng bất biến)
class UpdateConfig:
    """Thông tin đọc từ tệp cấu hình."""
    server: str                         # ◄ thư mục hoặc URL gốc của nơi phát hành
    app_name: str                       # ◄ tên phần mềm = tên thư mục con trên nơi phát hành
    current_version: str                # ◄ phiên bản đang cài (chuỗi, ví dụ "1.0.0")
    exe_name: str                       # ◄ tên tệp exe của phần mềm chính, không kèm thư mục
    public_key: str = ""                # ◄ khóa công khai base64; rỗng = chưa cấu hình chữ ký
    allow_unsigned: bool = False        # ◄ True = chấp nhận gói không ký (chỉ khi thử nghiệm)
```

`@dataclass` là decorator (hàm bọc lấy lớp) tự viết giúp hàm khởi tạo từ danh sách trường. `frozen=True` biến
đối tượng thành chỉ-đọc: mọi bước cập nhật dùng chung một cấu hình mà không sợ bước nào sửa nhầm. Muốn một bản
khác đi một trường thì dùng `dataclasses.replace()` - `install.py` làm đúng vậy để đặt `current_version`.

### Dòng 48–69 — `Context`: thư mục cài đặt và ba đường dẫn đầu

```python
@dataclass(frozen=True)                 # ◄ cũng bất biến: một Context mô tả đúng một thư mục cài đặt
class Context:
    """Cấu hình + các đường dẫn mà mọi bước cập nhật dùng chung."""
    install_dir: Path                   # ◄ thư mục cài đặt (nơi có exe phần mềm, Updater.exe, data/, .updates/)
    config: UpdateConfig                # ◄ cấu hình đã đọc và kiểm tra
    # Thư mục/URL chứa latest.json khi khác <server>/<app_name> (chỉ trình cài lần đầu dùng, xem install.py)
    release_dir: str = ""               # ◄ rỗng = dùng <server>/<app_name>; stage.remote_root() xét trường này

    @property                           # ◄ biến hàm thành thuộc tính chỉ-đọc: viết ctx.work_dir, không cần ()
    def work_dir(self) -> Path:
        """Thư mục làm việc `.updates` (ẩn) nằm trong thư mục cài đặt."""
        return self.install_dir / WORK_DIR_NAME          # ◄ <thư mục cài đặt>/.updates

    @property
    def staged_file(self) -> Path:
        """Mô tả gói đã tải xong, đang chờ cài (phần mềm chính cũng đọc tệp này)."""
        return self.work_dir / "staged.json"             # ◄ do stage.stage() ghi, apply đọc rồi xóa

    @property
    def packages_dir(self) -> Path:
        """Gói zip đã tải + bản sao bản kê khai/chữ ký của gói đó."""
        return self.work_dir / "packages"                # ◄ <app>-<phiên bản>.zip, .json, .json.sig
```

### Dòng 71–94 — `Context`: các đường dẫn còn lại

```python
    @property
    def new_dir(self) -> Path:
        """Nơi giải nén gói trước khi đổi chỗ vào thư mục cài đặt."""
        return self.work_dir / "new"                     # ◄ apply.extract_package() giải nén vào đây

    @property
    def backup_dir(self) -> Path:
        """Bản sao các tệp cũ TRONG LÚC đang cập nhật (kèm journal.json)."""
        return self.work_dir / "backup"                  # ◄ còn thư mục này = lượt cập nhật chưa chốt

    @property
    def previous_dir(self) -> Path:
        """Bản sao các tệp của phiên bản liền trước, giữ lại để `rollback`."""
        return self.work_dir / "previous"                # ◄ chính là `backup` được đổi tên sau khi chốt

    @property
    def bad_versions_file(self) -> Path:
        """Các phiên bản đã cài nhưng không khởi động được: không tải lại nữa."""
        return self.work_dir / "bad_versions.json"       # ◄ danh sách chuỗi phiên bản, ví dụ ["1.0.1"]

    @property
    def exe_path(self) -> Path:
        """Đường dẫn tệp exe của phần mềm chính."""
        return self.install_dir / self.config.exe_name   # ◄ dùng để chờ thoát, chạy thử, mở lại phần mềm
```

Các đường dẫn là thuộc tính tính lại mỗi lần đọc (không lưu sẵn), nên chỉ cần `install_dir` đúng là mọi thứ khác
đúng theo. Sơ đồ thư mục mà `Context` mô tả:

```text
<thư mục cài đặt>/
├── DucQuan.exe, Updater.exe, data/update_information.json ...
└── .updates/                 work_dir (ẩn)
    ├── staged.json           staged_file: gói đang chờ cài
    ├── packages/             packages_dir: gói zip + bản sao latest.json và chữ ký
    ├── new/                  new_dir: gói được giải nén tạm ở đây
    ├── backup/               backup_dir: tệp cũ + journal.json trong lúc đang thay tệp
    ├── previous/             previous_dir: bản sao phiên bản liền trước (cho rollback)
    ├── bad_versions.json     bad_versions_file: các phiên bản lỗi trên máy này
    └── logs/updater.log      do cli._setup_logging() tạo
```

### Dòng 97–101 — `default_install_dir()`: thư mục cài đặt mặc định

```python
def default_install_dir() -> Path:
    """Bản đóng gói: thư mục chứa Updater.exe. Chạy mã nguồn: thư mục hiện tại."""
    if getattr(sys, "frozen", False):                    # ◄ PyInstaller gắn sys.frozen = True khi chạy từ exe
        return Path(sys.executable).resolve().parent     # ◄ sys.executable lúc đó là chính Updater.exe
    return Path.cwd()                                    # ◄ chạy `python -m updater`: lấy thư mục đang đứng
```

`Updater.exe` luôn nằm cạnh exe của phần mềm chính (gói cập nhật mang nó theo), nên "thư mục chứa Updater.exe"
chính là thư mục cài đặt. Khi chạy từ mã nguồn, `sys.executable` là `python.exe`, không dùng được; vì vậy lúc
phát triển nên luôn truyền `--install-dir`.

### Dòng 104–117 — `load_config()`: đọc tệp và tìm mục `Update_app`

```python
def load_config(install_dir: Path) -> UpdateConfig:
    """Đọc và kiểm tra tệp cấu hình. Ném ConfigError nếu thiếu/sai."""
    path = install_dir / CONFIG_RELATIVE                 # ◄ <thư mục cài đặt>/data/update_information.json
    try:
        with open(path, encoding="utf-8-sig") as stream:     # ◄ utf-8-sig: bỏ qua dấu BOM mà Notepad/PowerShell hay thêm
            raw = json.load(stream)                      # ◄ nội dung JSON thành dict/list của Python
    except FileNotFoundError as exc:
        raise ConfigError(f"Không thấy tệp cấu hình {path}") from exc      # ◄ `from exc` giữ lỗi gốc trong chuỗi nguyên nhân
    except (OSError, ValueError) as exc:                 # ◄ không có quyền đọc, hoặc JSON hỏng / sai mã hóa
        raise ConfigError(f"Không đọc được tệp cấu hình {path}: {exc}") from exc

    section = raw.get(SECTION) if isinstance(raw, dict) else None    # ◄ tệp phải là object có khóa "Update_app"
    if not isinstance(section, dict):
        raise ConfigError(f"Tệp cấu hình thiếu mục '{SECTION}'")
```

`with open(...) as stream` là context manager: tệp được đóng ngay khi ra khỏi khối, kể cả lúc có lỗi. Lỗi JSON
(`json.JSONDecodeError`) và lỗi giải mã ký tự (`UnicodeDecodeError`) đều là lớp con của `ValueError`, nên một khối
`except (OSError, ValueError)` bắt hết. Mọi trường hợp đều được đổi thành `ConfigError` để tầng ngoài chỉ phải
biết một loại lỗi.

### Dòng 119–141 — `load_config()`: kiểm tra từng trường và tạo `UpdateConfig`

```python
    def text(key: str, required: bool = True) -> str:    # ◄ hàm lồng: dùng được biến `section` của hàm ngoài
        """Đọc một trường chuỗi trong mục cấu hình; `required` mà rỗng thì báo lỗi."""
        value = section.get(key, "")                     # ◄ thiếu khóa coi như chuỗi rỗng
        if value is None:                                # ◄ JSON ghi null cũng coi như rỗng
            value = ""
        if not isinstance(value, str):                   # ◄ ví dụ ghi số 1.0 thay vì chuỗi "1.0" -> báo rõ trường nào
            raise ConfigError(f"'{key}' phải là chuỗi")
        if required and not value.strip():               # ◄ trường bắt buộc mà chỉ có khoảng trắng
            raise ConfigError(f"Thiếu '{key}' trong cấu hình")
        return value.strip()                             # ◄ bỏ khoảng trắng thừa hai đầu

    exe_name = text("exe_name")
    if Path(exe_name).name != exe_name:                  # ◄ có dấu \ hoặc / thì phần "tên tệp" khác chuỗi gốc
        raise ConfigError("'exe_name' chỉ được là tên tệp, không chứa thư mục")

    return UpdateConfig(
        server=text("server"),
        app_name=text("app_name"),
        current_version=text("current_version"),
        exe_name=exe_name,
        public_key=text("public_key", required=False),   # ◄ được phép rỗng; khi đó manifest.verify_manifest() quyết định
        allow_unsigned=bool(section.get("allow_unsigned", False)),    # ◄ đổi mọi kiểu giá trị về True/False (xem cảnh báo)
    )
```

Bốn trường `server`, `app_name`, `current_version`, `exe_name` là bắt buộc; thiếu một trường là `ConfigError` →
mã thoát 2. Kiểm tra `exe_name` giữ cho `Context.exe_path` luôn nằm ngay trong thư mục cài đặt.

**Cảnh báo về `allow_unsigned`.** `bool()` coi mọi chuỗi KHÁC RỖNG là đúng. Viết `"allow_unsigned": "false"` (có
dấu nháy) sẽ cho ra `True`, tức là bật chế độ nhận gói không ký. Chỉ dùng giá trị JSON thật `true` / `false`.
Trường này chỉ có tác dụng khi `public_key` rỗng; `publish.py` luôn xóa `allow_unsigned` và điền `public_key`
trong bản cấu hình nằm trong gói, nên máy đã cài qua gói phát hành không rơi vào chế độ này.

### Dòng 144–147 — `load_context()`: gom thành `Context`

```python
def load_context(install_dir: Optional[Path] = None) -> Context:
    """Tạo Context cho thư mục cài đặt (mặc định: thư mục chứa Updater.exe)."""
    base = Path(install_dir).resolve() if install_dir else default_install_dir()   # ◄ đổi về đường dẫn tuyệt đối
    return Context(install_dir=base, config=load_config(base))    # ◄ đọc cấu hình ngay; lỗi thì ConfigError bay ra
```

**Tóm tắt luồng chạy**
- `cli.main()` tính thư mục cài đặt (`--install-dir` hoặc `default_install_dir()`) rồi gọi `load_context()`.
- `load_context()` → `load_config()`: mở `data/update_information.json`, lấy mục `Update_app`, kiểm tra từng trường.
- Kết quả là một `Context` bất biến, được truyền cho mọi hàm của `stage.py`, `apply.py` (tham số `ctx`).
- Các bước sau chỉ hỏi `ctx.staged_file`, `ctx.backup_dir`... chứ không tự ghép đường dẫn.
- Trình cài lần đầu không gọi `load_context()`: nó tự tạo `Context` với cấu hình đóng sẵn trong exe và `release_dir`.

**Lưu ý khi sửa tệp này**
- `Context` được đọc MỘT lần lúc tiến trình bắt đầu. Sau khi `apply` thay tệp, `ctx.config` vẫn là cấu hình cũ
  (phiên bản cũ, `exe_name` cũ). Mã hiện tại dựa vào điều đó; nếu thêm bước cần cấu hình mới thì phải đọc lại.
- Đổi `WORK_DIR_NAME` sẽ bỏ rơi thư mục `.updates` cũ trên mọi máy (gói đang chờ, bản sao để rollback) và phải sửa
  cả hằng `UPDATES_DIR` trong `src/services/update_service.py`.
- Thêm trường cấu hình mới: thêm vào `UpdateConfig`, đọc trong `load_config()`, và nhớ rằng `publish.py` chép
  nguyên mục `Update_app` vào gói.

---

## `update_app/updater/manifest.py`

**Vai trò.** Định nghĩa bản kê khai phát hành `latest.json` (lớp `Manifest`), kiểm tra cấu trúc của nó và kiểm
chữ ký theo cấu hình. `stage.fetch_manifest()` gọi `verify_manifest()` mỗi lần hỏi máy chủ;
`stage.load_verified_staged()` gọi lại lần nữa ngay trước khi cài. `tools/publish.py` dùng `parse_manifest()` và
`parse_version()` để tự kiểm bản kê khai nó sắp công bố. Tệp dựa vào `signing.verify()`, `fsutil.safe_relative()`
và thư viện `packaging` (so sánh số phiên bản).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–22 | Ví dụ `latest.json`, ý nghĩa `force_restart` và `self_test` |
| Import, `_SHA256` | 23–37 | Thư viện và mẫu kiểm tra chuỗi SHA-256 |
| `Manifest` | 40–64 | Nội dung bản kê khai đã hợp lệ; `parsed_version`, `to_dict()` |
| `parse_version()` | 67–72 | Đọc số phiên bản PEP 440 |
| `parse_manifest()` | 75–103 | Đọc JSON và kiểm tra từng trường (chưa kiểm chữ ký) |
| `verify_manifest()` | 106–119 | Kiểm chữ ký trước, đọc sau, rồi kiểm đúng phần mềm |

### Dòng 1–22 — Docstring: định dạng `latest.json`

```python
# ◄ docstring đầu tệp: ví dụ một bản kê khai và ý nghĩa hai cờ force_restart, self_test
"""
Bản kê khai phát hành (latest.json) - do tools/publish.py tạo và ký:

    {
        "app_name": "DucQuan",
        "version": "1.0.1",
        "package": "packages/DucQuan-1.0.1.zip",
        "sha256": "<mã băm của gói>",
        "size": 12345678,
        "released_at": "2026-12-09T08:00:00+00:00",
        "force_restart": false,
        "self_test": true,
        "notes": "Sửa lỗi ..."
    }

- `force_restart = true`: phần mềm đang mở sẽ tự khởi động lại (sau khi báo trước cho người dùng)
  ngay khi tải xong - dùng cho bản vá khẩn. Mặc định false: bản mới được cài khi người dùng tắt
  phần mềm hoặc ở lần mở tiếp theo.
- `self_test = true`: sau khi thay tệp, Updater chạy thử `<exe> --update-self-test` (không hiện
  giao diện). Chạy thử thất bại -> khôi phục ngay bản cũ và không cài lại phiên bản này nữa.
  Chỉ bật cho bản build có hỗ trợ cờ này (publish.py tự kiểm tra trên máy phát hành trước).
"""
```

Mỗi trường được dùng ở đâu:

| Trường | Ai dùng |
|---|---|
| `app_name` | `verify_manifest()` so với `app_name` trong cấu hình máy |
| `version` | `stage.stage()` so với phiên bản đang cài; đặt tên tệp trong `.updates/packages` |
| `package` | Đường dẫn gói zip, tính từ thư mục của phần mềm trên nơi phát hành (`stage._download()`) |
| `sha256`, `size` | Kiểm gói lúc tải (`stage._download()`) và lần nữa trước khi cài (`stage.load_verified_staged()`) |
| `released_at` | Chỉ để người đọc biết ngày phát hành, không bước nào kiểm tra |
| `force_restart`, `notes` | `stage.stage()` chép vào `staged.json`; phần mềm chính đọc ra (`UpdateService.staged_update()`) |
| `self_test` | `apply.apply_staged()` quyết định có chạy thử bản mới hay không |

### Dòng 23–37 — Import và mẫu SHA-256

```python
from __future__ import annotations      # ◄ cho phép viết kiểu `bytes | None` ở dòng 106 mà không bị tính lúc chạy

import json                             # ◄ đọc nội dung latest.json
import re                               # ◄ biểu thức chính quy để kiểm chuỗi mã băm
from dataclasses import dataclass
from typing import Any, Dict

from packaging.version import InvalidVersion, Version    # ◄ thư viện ngoài: so sánh phiên bản đúng chuẩn PEP 440

from updater import signing             # ◄ kiểm chữ ký Ed25519
from updater.config import UpdateConfig # ◄ cần public_key, allow_unsigned, app_name của máy
from updater.errors import VerificationError
from updater.fsutil import safe_relative    # ◄ kiểm đường dẫn `package` không trỏ ra ngoài

_SHA256 = re.compile(r"^[0-9a-f]{64}$")     # ◄ đúng 64 chữ số hex viết thường = 256 bit
```

So sánh phiên bản bằng chuỗi sẽ sai (`"1.0.10" < "1.0.9"` theo thứ tự chữ cái). Lớp `Version` của `packaging`
tách từng phần số để so nên `1.0.10 > 1.0.9`, và hiểu cả bản thử như `1.2.0b1` (nhỏ hơn `1.2.0`).

### Dòng 40–64 — `Manifest`: bản kê khai đã hợp lệ

```python
@dataclass(frozen=True)                 # ◄ bất biến: nội dung đã kiểm chữ ký thì không ai sửa được nữa
class Manifest:
    """Nội dung latest.json sau khi đã kiểm tra hợp lệ."""
    app_name: str                       # ◄ gói này dành cho phần mềm nào
    version: str                        # ◄ phiên bản của gói (chuỗi gốc trong JSON)
    package: str                        # ◄ đường dẫn tương đối tới tệp zip, dạng "packages/<app>-<phiên bản>.zip"
    sha256: str                         # ◄ mã băm SHA-256 của tệp zip (hex thường)
    size: int                           # ◄ kích thước tệp zip tính bằng byte
    force_restart: bool = False         # ◄ bản vá khẩn: phần mềm đang mở tự khởi động lại để cài
    notes: str = ""                     # ◄ ghi chú phát hành
    released_at: str = ""               # ◄ thời điểm phát hành (ISO 8601, giờ UTC)
    self_test: bool = False             # ◄ có chạy thử `<exe> --update-self-test` sau khi thay tệp không

    @property
    def parsed_version(self) -> Version:
        """Số phiên bản dạng so sánh được (1.0.10 > 1.0.9)."""
        return Version(self.version)    # ◄ không ném lỗi: parse_manifest() đã kiểm chuỗi này hợp lệ từ trước

    def to_dict(self) -> Dict[str, Any]:
        """Chuyển về dict để in ra (lệnh `check`)."""
        # ◄ liệt kê tay từng trường để thứ tự in ra giống tệp latest.json do publish.py viết
        return {
            "app_name": self.app_name, "version": self.version, "package": self.package,
            "sha256": self.sha256, "size": self.size, "released_at": self.released_at,
            "force_restart": self.force_restart, "self_test": self.self_test, "notes": self.notes,
        }
```

### Dòng 67–72 — `parse_version()`: đọc số phiên bản

```python
def parse_version(text: str) -> Version:
    # ◄ ai gọi: stage.installed_version() (phiên bản đang cài), parse_manifest() bên dưới, tools/publish.py
    """Đọc số phiên bản theo chuẩn PEP 440 (1.0.1, 1.2.0b1...). Sai định dạng -> VerificationError."""
    try:
        return Version(text)
    except (InvalidVersion, TypeError) as exc:           # ◄ chuỗi không phải phiên bản, hoặc không phải chuỗi (None...)
        raise VerificationError(f"Phiên bản không hợp lệ: {text!r}") from exc    # ◄ `!r` in kèm dấu nháy cho dễ thấy
```

### Dòng 75–103 — `parse_manifest()`: đọc và kiểm tra cấu trúc

```python
def parse_manifest(data: bytes) -> Manifest:
    """Đọc và kiểm tra cấu trúc bản kê khai (CHƯA kiểm chữ ký)."""
    try:
        raw = json.loads(data.decode("utf-8"))           # ◄ byte -> chuỗi UTF-8 -> đối tượng Python
    except (UnicodeDecodeError, ValueError) as exc:      # ◄ sai mã hóa hoặc sai cú pháp JSON
        raise VerificationError("latest.json không phải JSON hợp lệ") from exc
    if not isinstance(raw, dict):                        # ◄ JSON hợp lệ nhưng là mảng/số/chuỗi thì cũng loại
        raise VerificationError("latest.json phải là JSON object")
    try:
        manifest = Manifest(
            app_name=str(raw["app_name"]),               # ◄ raw["..."] thiếu khóa -> KeyError -> bị bắt ở dưới
            version=str(raw["version"]),
            package=str(raw["package"]),
            sha256=str(raw["sha256"]).lower(),           # ◄ chấp nhận hex viết hoa, đưa về chữ thường để so sau này
            size=int(raw["size"]),                       # ◄ không đổi được sang số nguyên -> ValueError/TypeError
            force_restart=bool(raw.get("force_restart", False)),     # ◄ trường tùy chọn: thiếu thì False
            notes=str(raw.get("notes", "") or ""),       # ◄ `or ""`: giá trị null cũng thành chuỗi rỗng
            released_at=str(raw.get("released_at", "") or ""),
            self_test=bool(raw.get("self_test", False)), # ◄ bản kê khai không có trường này -> không chạy thử
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise VerificationError(f"latest.json thiếu/sai trường: {exc}") from exc
    parse_version(manifest.version)                      # ◄ chỉ để kiểm tra: phiên bản sai định dạng thì ném lỗi
    safe_relative(manifest.package)                      # ◄ chỉ để kiểm tra: cấm đường dẫn tuyệt đối, `..`, ổ đĩa
    if not _SHA256.match(manifest.sha256):               # ◄ mã băm phải đúng 64 ký tự hex
        raise VerificationError("sha256 trong latest.json không hợp lệ")
    if manifest.size <= 0:                               # ◄ gói rỗng hoặc kích thước âm là vô nghĩa
        raise VerificationError("size trong latest.json không hợp lệ")
    return manifest
```

Năm trường bắt buộc là `app_name`, `version`, `package`, `sha256`, `size`; bốn trường còn lại có giá trị mặc
định nên bản kê khai thiếu các trường đó vẫn đọc được. Mọi sai sót đều thành `VerificationError`, để bên
gọi coi "bản kê khai hỏng" giống hệt "bản kê khai bị giả mạo": không cài.

Hàm giải mã bằng `utf-8` thuần, không phải `utf-8-sig`. Nếu `latest.json` bị mở ra rồi lưu lại kèm dấu BOM (một
số trình soạn thảo trên Windows làm vậy) thì `json.loads()` báo lỗi và tệp bị từ chối ở đây - mà trước đó chữ ký
cũng đã không còn khớp. Tệp này không được sửa tay.

### Dòng 106–119 — `verify_manifest()`: kiểm chữ ký rồi mới tin nội dung

```python
def verify_manifest(data: bytes, signature: bytes | None, config: UpdateConfig) -> Manifest:
    """Kiểm chữ ký (theo cấu hình) rồi đọc bản kê khai; đảm bảo đúng phần mềm."""
    if config.public_key:                                # ◄ máy đã có khóa công khai: BẮT BUỘC phải có chữ ký đúng
        if not signature:                                # ◄ không tải được tệp .sig hoặc tệp rỗng
            raise VerificationError("Thiếu chữ ký latest.json.sig")
        signing.verify(data, signature, config.public_key)    # ◄ sai chữ ký -> VerificationError, dừng tại đây
    elif not config.allow_unsigned:                      # ◄ chưa có khóa và không bật chế độ thử nghiệm: từ chối
        raise VerificationError(
            # ◄ thông báo này xuất hiện trong updater.log khi máy được chép tay tệp cấu hình chưa có khóa
            "Chưa cấu hình 'public_key' - từ chối cài gói không ký (đặt allow_unsigned=true khi thử nghiệm)")
    manifest = parse_manifest(data)                      # ◄ chỉ đọc nội dung SAU KHI chữ ký đã đạt
    if manifest.app_name != config.app_name:             # ◄ gói của phần mềm khác (dù ký đúng khóa) cũng không nhận
        raise VerificationError(
            f"Bản kê khai dành cho '{manifest.app_name}', không phải '{config.app_name}'")
    return manifest
```

Bảng quyết định của hàm:

| `public_key` trong cấu hình | Chữ ký tải được | `allow_unsigned` | Kết quả |
|---|---|---|---|
| có | có | bất kỳ | Kiểm chữ ký; đúng thì đi tiếp, sai thì `VerificationError` |
| có | không | bất kỳ | `VerificationError("Thiếu chữ ký latest.json.sig")` |
| rỗng | bất kỳ | `false` (mặc định) | `VerificationError`: từ chối gói không ký |
| rỗng | bất kỳ | `true` | Bỏ qua chữ ký; chỉ còn SHA-256 chống tải lỗi, KHÔNG chống giả mạo |

**Vì sao viết như vậy.**

- Chữ ký được tính trên đúng các byte `data` tải về, và `parse_manifest()` đọc lại đúng các byte đó. Không có bước
  "chuẩn hóa JSON" nào ở giữa, nên không thể có chuyện ký một nội dung nhưng hiểu ra nội dung khác.
- Kiểm chữ ký TRƯỚC khi phân tích JSON: dữ liệu chưa xác thực không được đưa vào xử lý.
- Bản kê khai chứa `sha256` và `size` của gói zip. Kẻ tấn công không sửa được bản kê khai (vì chữ ký), nên cũng
  không thay được gói: gói khác thì mã băm khác. Ký một tệp nhỏ là đủ bảo vệ cả gói lớn.
- Khi đã có `public_key`, `allow_unsigned` không còn tác dụng: không có cách nào "tắt tạm" chữ ký bằng cờ này.
- Hàm không so số phiên bản. Việc "chỉ cài bản MỚI HƠN bản đang có" (chống ép hạ cấp bằng một bản kê khai cũ còn
  chữ ký đúng) nằm ở `stage.stage()` và `apply.apply_staged()`.

**Tóm tắt luồng chạy**
- `stage.fetch_manifest()` tải `latest.json` (và `.sig` nếu máy có khóa) → `verify_manifest(data, signature, config)`.
- Có khóa: `signing.verify()` kiểm chữ ký; không khóa: từ chối, trừ khi `allow_unsigned`.
- `parse_manifest()` đọc JSON, ép kiểu từng trường, kiểm phiên bản, đường dẫn gói, mã băm, kích thước.
- So `app_name` với cấu hình → trả `Manifest` bất biến cho `stage.py`.
- Trước khi cài, `stage.load_verified_staged()` chạy lại đúng chuỗi này trên bản sao lưu trong `.updates/packages`.

**Lưu ý khi sửa tệp này**
- Giữ thứ tự "kiểm chữ ký → đọc nội dung". Đưa `parse_manifest()` lên trước là mở đường cho dữ liệu chưa xác thực.
- Thêm trường mới vào bản kê khai: thêm vào `Manifest`, `parse_manifest()` (dùng `raw.get()` với giá trị mặc định
  để bản kê khai cũ vẫn hợp lệ), `to_dict()`, và chỗ tạo bản kê khai trong `tools/publish.py`.
- `bool()` trên chuỗi khác rỗng luôn là `True`. Ở đây an toàn vì `publish.py` ghi `true`/`false` thật và nội dung
  đã được ký, nhưng đừng tạo `latest.json` bằng công cụ khác ghi `"false"` dạng chuỗi.

---

## `update_app/updater/signing.py`

**Vai trò.** Chữ ký số Ed25519 cho `latest.json`. Tệp có hai nửa. Nửa đầu chạy trên máy người dùng (trong
`Updater.exe` và `Setup.exe`): `verify()` được `manifest.verify_manifest()` gọi để kiểm chữ ký bằng khóa công
khai. Nửa sau chỉ chạy trên máy phát hành: `generate_keypair()` cho `tools/keygen.py`, `sign()` và
`public_key_of()` cho `tools/publish.py`. Phần mật mã do thư viện PyCryptodome (gói `Crypto`) đảm nhận.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import | 1–17 | Nguyên tắc khóa bí mật / khóa công khai |
| `public_key_from_text()` | 20–29 | Chuỗi cấu hình (base64 hoặc PEM) → đối tượng khóa |
| `verify()` | 32–44 | Kiểm chữ ký; sai thì ném `VerificationError` |
| `_passphrase_bytes()` | 49–56 | Đổi mật khẩu khóa sang byte (hỗ trợ tiếng Việt) |
| `generate_keypair()` | 59–69 | Tạo cặp khóa mới |
| `sign()` | 72–75 | Ký dữ liệu bằng khóa bí mật |
| `public_key_of()` | 78–81 | Suy ra khóa công khai từ khóa bí mật |

### Dòng 1–17 — Docstring và import

```python
# ◄ docstring đầu tệp: ai giữ khóa nào, và vì sao ký bản kê khai là bảo vệ được cả gói zip
"""
Chữ ký số Ed25519 cho bản kê khai phát hành (latest.json).

- Khóa BÍ MẬT chỉ nằm ở máy phát hành (tools/keygen.py tạo, KHÔNG đưa lên git).
- Khóa CÔNG KHAI nằm trong cấu hình của phần mềm (`public_key`).
- Bản kê khai chứa SHA-256 của gói zip, nên ký bản kê khai = bảo vệ cả gói. Kẻ giả mạo máy chủ
  hoặc thư mục chia sẻ không thể khiến máy người dùng cài mã lạ.
"""
from __future__ import annotations

import base64                           # ◄ khóa và chữ ký được lưu dạng chữ base64 để chép vào JSON / tệp văn bản
import binascii                         # ◄ chỉ để gọi tên lỗi binascii.Error khi base64 hỏng

from Crypto.PublicKey import ECC        # ◄ PyCryptodome: tạo / đọc khóa đường cong elliptic
from Crypto.Signature import eddsa      # ◄ PyCryptodome: thuật toán ký EdDSA (Ed25519)

from updater.errors import VerificationError
```

Ed25519 là thuật toán chữ ký bất đối xứng: khóa bí mật dùng để KÝ, khóa công khai chỉ dùng để KIỂM. Biết khóa
công khai không giúp tạo ra chữ ký, nên để nó nằm lộ trong tệp cấu hình trên mọi máy là an toàn. Khóa công khai
dài 32 byte (44 ký tự base64), chữ ký dài 64 byte (88 ký tự base64).

### Dòng 20–29 — `public_key_from_text()`: đọc khóa công khai từ cấu hình

```python
def public_key_from_text(text: str) -> ECC.EccKey:
    """Khóa công khai dạng base64 (32 byte thô) hoặc PEM."""
    text = text.strip()                                  # ◄ bỏ khoảng trắng, xuống dòng thừa khi chép khóa
    try:
        if text.startswith("-----BEGIN"):                # ◄ dạng PEM (-----BEGIN PUBLIC KEY----- ...)
            return ECC.import_key(text)
        raw = base64.b64decode(text, validate=True)      # ◄ validate=True: gặp ký tự không thuộc base64 thì báo lỗi, không lờ đi
        return eddsa.import_public_key(raw)              # ◄ 32 byte thô -> khóa Ed25519; sai độ dài -> ValueError
    except (ValueError, binascii.Error) as exc:
        raise VerificationError(f"Khóa công khai không hợp lệ: {exc}") from exc    # ◄ khóa hỏng = không kiểm được = không cài
```

Dạng thường gặp là base64 một dòng, đúng thứ `publish.py` ghi vào `public_key` của gói. Dạng PEM được chấp nhận
để ai quen công cụ khác vẫn dán được khóa vào cấu hình.

### Dòng 32–44 — `verify()`: kiểm chữ ký

```python
def verify(data: bytes, signature_text: bytes | str, public_key: str) -> None:
    """Ném VerificationError nếu chữ ký (base64) không khớp với `data`."""
    if isinstance(signature_text, bytes):                # ◄ nội dung tệp latest.json.sig đọc về là byte
        signature_text = signature_text.decode("ascii", errors="replace")    # ◄ byte lạ thành ký tự thay thế, sẽ rớt ở bước base64
    try:
        signature = base64.b64decode(signature_text.strip(), validate=True)  # ◄ 88 ký tự base64 -> 64 byte chữ ký
    except (ValueError, binascii.Error) as exc:
        raise VerificationError("Chữ ký không đúng định dạng base64") from exc
    verifier = eddsa.new(public_key_from_text(public_key), "rfc8032")    # ◄ bộ kiểm chữ ký theo chuẩn RFC 8032 (EdDSA thuần)
    try:
        verifier.verify(data, signature)                 # ◄ thư viện ném ValueError nếu chữ ký không đúng với dữ liệu + khóa
    except ValueError as exc:
        raise VerificationError("Chữ ký bản kê khai KHÔNG hợp lệ") from exc
```

Hàm không trả gì: chạy hết mà không ném lỗi nghĩa là chữ ký đúng. Thiết kế "sai là ném lỗi" an toàn hơn trả
`True/False`, vì bên gọi quên kiểm kết quả cũng không thể đi tiếp. Chữ ký sai khi: `data` bị sửa dù chỉ một byte,
chữ ký thuộc tệp khác, hoặc máy đang giữ khóa công khai của một cặp khóa khác.

Một điểm cần biết: dòng 40 nằm ngoài `try`. Nếu `public_key` là một khóa PEM hợp lệ nhưng KHÔNG phải Ed25519 (ví
dụ khóa đường cong P-256), `eddsa.new()` ném `ValueError` thường chứ không phải `VerificationError`. Kết quả vẫn
là không cài, nhưng lệnh `stage` không bắt loại lỗi này: nó kết thúc theo kiểu "ngoại lệ không được bắt" mô tả ở
phần `errors.py`, không ghi dòng lỗi nào vào `updater.log`.

### Dòng 47–56 — `_passphrase_bytes()`: mật khẩu của khóa bí mật

```python
# ---- Phía phát hành (tools/) -------------------------------------------------------------------

def _passphrase_bytes(passphrase: str | None) -> bytes | None:
    # ◄ dùng chung cho generate_keypair(), sign(), public_key_of(): lúc tạo và lúc mở khóa phải đổi mật khẩu cùng một cách
    """Mật khẩu khóa dạng byte. Thư viện chỉ nhận latin-1, nên mật khẩu có dấu tiếng Việt được mã hóa UTF-8."""
    if passphrase is None:                               # ◄ khóa không đặt mật khẩu
        return None
    try:
        return passphrase.encode("latin-1")              # ◄ mật khẩu chỉ gồm ký tự Latin: giữ đúng cách thư viện vẫn làm
    except UnicodeEncodeError:
        return passphrase.encode("utf-8")                # ◄ có ký tự ngoài latin-1 (đ, ư, ơ, dấu thanh...): dùng UTF-8
```

Từ dòng 47 trở xuống là mã của máy phát hành. Nó nằm chung tệp với phần kiểm chữ ký để hai phía luôn dùng cùng
một thư viện, cùng một định dạng; `Updater.exe` có chứa các hàm này nhưng không bao giờ gọi (nó không có khóa bí mật).

### Dòng 59–69 — `generate_keypair()`: tạo cặp khóa

```python
def generate_keypair(passphrase: str | None = None) -> tuple[str, str]:
    """Trả (khóa bí mật PEM, khóa công khai base64)."""
    key = ECC.generate(curve="ed25519")                  # ◄ sinh khóa ngẫu nhiên từ nguồn ngẫu nhiên của hệ điều hành
    if passphrase:                                       # ◄ có mật khẩu: mã hóa khóa bí mật trước khi ghi ra tệp
        private_pem = key.export_key(format="PEM", passphrase=_passphrase_bytes(passphrase),
                                     protection="PBKDF2WithHMAC-SHA512AndAES256-CBC",
                                     prot_params={"iteration_count": 200_000})
    else:
        private_pem = key.export_key(format="PEM")       # ◄ không mật khẩu: ai có tệp là ký được
    public_raw = key.public_key().export_key(format="raw")    # ◄ 32 byte khóa công khai
    return private_pem, base64.b64encode(public_raw).decode("ascii")
```

`tools/keygen.py` gọi hàm này một lần duy nhất cho mỗi phần mềm. Khi có mật khẩu, khóa bí mật được mã hóa bằng
AES-256; khóa AES suy ra từ mật khẩu qua PBKDF2 với 200.000 vòng lặp, nên kẻ lấy được tệp `.pem` phải tốn rất
nhiều thời gian để dò mật khẩu. Tệp có mật khẩu mở đầu bằng `-----BEGIN ENCRYPTED PRIVATE KEY-----`; `publish.py`
dựa vào chữ `ENCRYPTED` này để biết phải hỏi mật khẩu.

### Dòng 72–81 — `sign()` và `public_key_of()`

```python
def sign(data: bytes, private_pem: str, passphrase: str | None = None) -> str:
    """Ký `data`, trả chữ ký base64."""
    key = ECC.import_key(private_pem, passphrase=_passphrase_bytes(passphrase))    # ◄ sai mật khẩu -> ValueError
    return base64.b64encode(eddsa.new(key, "rfc8032").sign(data)).decode("ascii")  # ◄ 64 byte chữ ký -> 88 ký tự base64


def public_key_of(private_pem: str, passphrase: str | None = None) -> str:
    """Khóa công khai (base64) tương ứng với khóa bí mật PEM - publish.py ghi nó vào gói."""
    key = ECC.import_key(private_pem, passphrase=_passphrase_bytes(passphrase))
    return base64.b64encode(key.public_key().export_key(format="raw")).decode("ascii")   # ◄ cùng định dạng với generate_keypair()
```

`publish.py` gọi `sign(data, pem, passphrase)` với `data` là đúng chuỗi byte sẽ được ghi thành `latest.json`, rồi
ghi kết quả vào `latest.json.sig`. Nó gọi `public_key_of()` cho ba việc: thử mật khẩu ngay từ đầu, điền
`public_key` vào bản cấu hình nằm trong gói, và cảnh báo khi khóa đang ký khác khóa ghi trong cấu hình dự án.

**Tóm tắt luồng chạy**
- Một lần: `tools/keygen.py` → `generate_keypair()` → `keys/private_key.pem` (bí mật) và `keys/public_key.txt`.
- Mỗi lần phát hành: `tools/publish.py` → `sign(nội dung latest.json)` → ghi `latest.json.sig`.
- Trên máy người dùng: `stage.fetch_manifest()` → `manifest.verify_manifest()` → `verify(data, signature, public_key)`.
- `verify()`: giải base64 chữ ký → `public_key_from_text()` → `eddsa.new(...).verify()`; sai ở bước nào cũng ném
  `VerificationError` → lệnh `stage`/`apply` trả mã 4, không tệp nào bị thay.

**Lưu ý khi sửa tệp này**
- Đổi thuật toán, chế độ (`"rfc8032"`) hay định dạng khóa là cắt đứt mọi máy đã cài: chúng kiểm chữ ký bằng mã
  CŨ nằm trong `Updater.exe` của chúng. Muốn đổi phải có giai đoạn chuyển tiếp, hoặc cài lại bằng `Setup.exe`.
- Mất `private_key.pem` thì không phát hành được bản nào mà các máy đã cài chấp nhận. Lộ tệp đó (và kẻ xấu ghi
  được vào nơi phát hành) thì chúng đẩy được mã lạ xuống mọi máy. Giữ tệp ngoài git, có mật khẩu, có bản sao lưu.
- Đừng đổi cách `_passphrase_bytes()` mã hóa: khóa đã tạo với mật khẩu có dấu sẽ không mở được nữa.

---

## `update_app/updater/source.py`

**Vai trò.** Che đi sự khác nhau giữa hai kiểu nơi phát hành: URL `http(s)://` và thư mục (ổ đĩa, thư mục chia
sẻ). Bên gọi chỉ cần "ghép đường dẫn", "đọc tệp nhỏ", "mở luồng để chép". `stage.py` dùng cả bốn hàm công khai
(`join()`, `read_small()`, `open_stream()`, `copy_to()`); `install.choose_source()` dùng `join()`. Tệp chỉ dùng
thư viện chuẩn (`urllib`, `ssl`).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–10 | Hai kiểu `server` và cấu trúc thư mục phát hành |
| Import, hằng số | 11–27 | `CONNECT_TIMEOUT`, `MAX_SMALL_FILE` |
| `_is_http()` | 30–32 | Phân biệt URL với đường dẫn thư mục |
| `join()` | 35–40 | Ghép đường dẫn con vào nơi phát hành |
| `open_stream()` | 43–65 | Mở luồng đọc + kích thước; đổi lỗi mạng/đọc thành `UpdateError` |
| `read_small()` | 68–74 | Đọc trọn tệp nhỏ, giới hạn 1 MB |
| `copy_to()` | 77–87 | Chép luồng sang tệp theo từng khối, có hàm gọi lại |

### Dòng 1–10 — Docstring: hai kiểu nơi phát hành

```python
# ◄ docstring đầu tệp: `server` là URL hay thư mục, và ba tệp phải có trên nơi phát hành
"""
Đọc tệp từ nơi phát hành. `server` trong cấu hình có thể là:
- URL http(s)://...  : bất kỳ máy chủ web tĩnh nào (IIS, nginx, `python -m http.server`...)
- Đường dẫn thư mục  : thư mục chia sẻ trong mạng nội bộ (\\\\fileserver\\releases) hoặc ổ đĩa.

Cấu trúc nơi phát hành (do tools/publish.py tạo):
    <server>/<app_name>/latest.json
    <server>/<app_name>/latest.json.sig
    <server>/<app_name>/packages/<app_name>-<version>.zip
"""
```

### Dòng 11–27 — Import và hằng số

```python
from __future__ import annotations

import os                               # ◄ os.sep (dấu phân cách thư mục), os.fstat (kích thước tệp đang mở)
import shutil                           # ◄ copyfileobj: chép luồng sang luồng theo khối
import ssl                              # ◄ tạo ngữ cảnh TLS để kiểm chứng chỉ máy chủ https
import urllib.error                     # ◄ HTTPError, URLError
import urllib.parse                     # ◄ quote: mã hóa ký tự đặc biệt trong URL
import urllib.request                   # ◄ Request, urlopen: tải qua http(s) bằng thư viện chuẩn
from contextlib import contextmanager   # ◄ biến một hàm generator thành thứ dùng được với `with`
from pathlib import Path
from typing import BinaryIO, Iterator, Optional

from updater import __version__         # ◄ số phiên bản Updater, đưa vào tiêu đề User-Agent
from updater.errors import UpdateError

CONNECT_TIMEOUT = 15                    # ◄ giây: thời gian chờ kết nối và chờ MỖI lần đọc, không phải tổng thời gian tải
MAX_SMALL_FILE = 1024 * 1024   # latest.json / .sig không thể lớn hơn 1 MB
```

Updater không dùng thư viện ngoài như `requests` để tải: bớt một thứ phải đóng gói, và `urllib` tự dùng cấu hình
proxy của Windows.

### Dòng 30–40 — `_is_http()` và `join()`

```python
def _is_http(base: str) -> bool:
    """True nếu `base` là URL http(s), False nếu là đường dẫn thư mục."""
    return base.lower().startswith(("http://", "https://"))      # ◄ startswith nhận bộ nhiều tiền tố; không phân biệt hoa thường


def join(base: str, *parts: str) -> str:
    """Ghép đường dẫn tương đối (dạng a/b/c) vào `base` theo đúng kiểu của nó."""
    if _is_http(base):
        # ◄ URL: bỏ dấu / thừa ở hai đầu từng phần, mã hóa ký tự đặc biệt (dấu cách -> %20), giữ nguyên dấu /
        tail = "/".join(urllib.parse.quote(part.strip("/"), safe="/") for part in parts)
        return base.rstrip("/") + "/" + tail             # ◄ bảo đảm đúng một dấu / giữa gốc và phần thêm
    return str(Path(base, *[p.replace("/", os.sep) for p in parts]))     # ◄ thư mục: đổi / thành \ rồi để Path ghép
```

Ví dụ:

```text
join("https://update.congty.vn/releases", "Phan Mem")      -> "https://update.congty.vn/releases/Phan%20Mem"
join("https://update.congty.vn/releases/DucQuan", "packages/DucQuan-1.0.1.zip")
                                                            -> ".../DucQuan/packages/DucQuan-1.0.1.zip"
join(r"\\fileserver\releases", "DucQuan")                   -> r"\\fileserver\releases\DucQuan"
```

Chỉ các phần THÊM VÀO được mã hóa; phần gốc `base` (giá trị `server` trong cấu hình) giữ nguyên. Vì vậy `server`
dạng URL phải là URL hợp lệ sẵn: không chứa dấu cách hay chữ có dấu chưa mã hóa.

### Dòng 43–65 — `open_stream()`: mở luồng đọc từ URL hoặc tệp

```python
@contextmanager                         # ◄ phần trước `yield` chạy khi vào `with`, phần sau chạy khi ra khỏi `with`
def open_stream(location: str) -> Iterator[tuple[BinaryIO, Optional[int]]]:
    """Mở luồng đọc nhị phân + kích thước (None nếu máy chủ không báo)."""
    if _is_http(location):
        request = urllib.request.Request(location, headers={
            "User-Agent": f"AppUpdater/{__version__}",   # ◄ để nhật ký máy chủ biết yêu cầu đến từ Updater đời nào
            "Cache-Control": "no-cache",                 # ◄ xin proxy/bộ đệm đừng trả bản latest.json cũ
        })
        try:
            context = ssl.create_default_context()   # Dùng kho chứng chỉ của Windows
            # ◄ mở kết nối; với https, chứng chỉ và tên máy chủ được kiểm theo `context`; quá 15 giây không phản hồi thì lỗi
            with urllib.request.urlopen(request, timeout=CONNECT_TIMEOUT, context=context) as response:
                length = response.headers.get("Content-Length")      # ◄ kích thước máy chủ công bố (có thể không có)
                yield response, int(length) if length and length.isdigit() else None   # ◄ trao (luồng, kích thước) cho khối `with`
        except urllib.error.HTTPError as exc:            # ◄ máy chủ trả 404, 403, 500... (phải bắt trước URLError vì là lớp con)
            raise UpdateError(f"Máy chủ trả lỗi HTTP {exc.code} cho {location}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:    # ◄ sai tên máy, mất mạng, chứng chỉ sai, quá giờ...
            raise UpdateError(f"Không kết nối được {location}: {exc}") from exc
    else:
        try:
            with open(location, "rb") as stream:         # ◄ nơi phát hành là thư mục: mở tệp như bình thường
                yield stream, os.fstat(stream.fileno()).st_size      # ◄ kích thước lấy từ hệ thống tệp
        except OSError as exc:                           # ◄ không thấy tệp, không có quyền, mất kết nối tới máy chia sẻ
            raise UpdateError(f"Không đọc được {location}: {exc}") from exc
```

`@contextmanager` cho phép viết `with open_stream(url) as (stream, size):`. Hàm chạy tới `yield` thì dừng, trao
bộ giá trị cho khối `with`; khi khối `with` kết thúc, hàm chạy tiếp và các `with` bên trong tự đóng kết nối/tệp.

**Điểm tinh tế cần nhớ.** Nếu mã BÊN TRONG khối `with` của bên gọi ném lỗi, lỗi đó được "ném ngược" vào đúng chỗ
`yield`, tức là rơi vào các khối `except` ở đây. Hệ quả:

- Mạng đứt giữa lúc đang tải gói cũng được đổi thành `UpdateError("Không kết nối được ...")` - đúng ý muốn.
- Nhưng lỗi KHÔNG liên quan tới mạng xảy ra trong khối `with` (ví dụ `stage._download()` không ghi được tệp
  `.part` vì đầy đĩa hay bị từ chối quyền - cũng là `OSError`) sẽ bị ghi log thành "Không kết nối được <URL>" hoặc
  "Không đọc được <nguồn>". Khi gặp thông báo này, hãy đọc cả phần sau dấu hai chấm: đó mới là lỗi gốc.
- `VerificationError` (ví dụ gói lớn hơn kích thước công bố) không thuộc các loại bị bắt ở đây nên đi qua nguyên vẹn.

Những lỗi KHÔNG được đổi thành `UpdateError`: họ `http.client.HTTPException` (ví dụ `BadStatusLine` khi cổng đó
không trả lời bằng HTTP, `InvalidURL` khi URL chứa dấu cách) và `UnicodeEncodeError` khi URL có chữ có dấu. Chúng
không phải `OSError`, nên đi xuyên qua hàm này. Lệnh `apply` có khối bắt chung; lệnh `stage` thì không.

### Dòng 68–74 — `read_small()`: đọc bản kê khai và chữ ký

```python
def read_small(location: str) -> bytes:
    """Đọc trọn một tệp nhỏ (bản kê khai, chữ ký)."""
    with open_stream(location) as (stream, _size):       # ◄ `_size` không dùng: giới hạn được tự kiểm bên dưới
        data = stream.read(MAX_SMALL_FILE + 1)           # ◄ đọc tối đa 1 MB + 1 byte: dư đúng 1 byte là đủ biết tệp quá lớn
    if len(data) > MAX_SMALL_FILE:
        raise UpdateError(f"Tệp quá lớn: {location}")
    return data
```

Giới hạn này chặn trường hợp máy chủ (hoặc kẻ giả mạo) trả về một tệp khổng lồ để làm cạn bộ nhớ, TRƯỚC khi chữ
ký được kiểm. `latest.json` thật chỉ vài trăm byte.

### Dòng 77–87 — `copy_to()`: chép luồng theo từng khối

```python
def copy_to(stream: BinaryIO, target: BinaryIO, on_chunk=None, chunk: int = 256 * 1024) -> None:
    """Chép luồng sang tệp, gọi `on_chunk(block)` cho từng khối (để băm/kiểm kích thước)."""
    if on_chunk is None:
        shutil.copyfileobj(stream, target, chunk)        # ◄ không cần theo dõi: dùng hàm chép sẵn có
        return
    while True:
        block = stream.read(chunk)                       # ◄ mỗi lần tối đa 256 KB: gói vài trăm MB cũng không tốn bộ nhớ
        if not block:                                    # ◄ chuỗi byte rỗng = hết dữ liệu
            break
        on_chunk(block)                                  # ◄ gọi TRƯỚC khi ghi: hàm này ném lỗi thì khối dữ liệu không được ghi
        target.write(block)
```

`stage._download()` truyền `on_chunk` để vừa đếm số byte vừa cập nhật mã băm SHA-256 ngay trong lúc tải, khỏi
phải đọc lại tệp một lần nữa.

**Tóm tắt luồng chạy**
- `stage.remote_root()` gọi `join(server, app_name)` để có thư mục/URL của phần mềm trên nơi phát hành.
- `stage.fetch_manifest()` gọi `read_small(join(root, "latest.json"))` và tương tự với `latest.json.sig`.
- `stage._download()` mở `open_stream(join(root, manifest.package))` rồi `copy_to(stream, tệp .part, on_chunk)`.
- Mọi lỗi mạng/đọc tệp thành `UpdateError` → lệnh `stage` trả mã 4, lượt sau (4 giờ nữa) thử lại.

**Lưu ý khi sửa tệp này**
- Đừng tắt kiểm chứng chỉ (`ssl._create_unverified_context`) để "chạy cho được" với chứng chỉ tự ký; hãy cài chứng
  chỉ gốc vào Windows. Chữ ký Ed25519 vẫn bảo vệ nội dung, nhưng đường truyền thì mất bảo vệ.
- Thêm loại lỗi mới vào các khối `except` thì nhớ hệ quả "ném ngược" nêu trên: phạm vi bắt càng rộng, càng nhiều
  lỗi của bên gọi bị gắn nhãn "không kết nối được".
- Hàm không hỗ trợ tải tiếp (resume): mỗi lần tải lại bắt đầu từ byte đầu tiên.

---

## `update_app/updater/fsutil.py`

**Vai trò.** Bộ hàm thao tác tệp mà mọi bước cập nhật dùng lại: ghi tệp "nguyên tử", đọc JSON không ném lỗi, thử
lại khi tệp còn bị khóa, xóa cây thư mục, kiểm tra tên tệp trong gói zip, tạo thư mục làm việc ẩn, tính SHA-256.
Bên gọi: `stage.py`, `apply.py`, `cli.py`, `install.py`, `manifest.py` và `tools/publish.py` (dùng `file_sha256`,
`retry`). Tệp dựa vào hằng `WORK_DIR_NAME` của `config.py` và `VerificationError`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, `T` | 1–14 | Thư viện và biến kiểu dùng cho `retry()` |
| `write_bytes_atomic()` | 17–25 | Ghi tệp tạm rồi đổi tên |
| `write_json_atomic()` | 28–30 | Ghi JSON theo cách trên |
| `read_json()` | 33–39 | Đọc JSON; lỗi thì trả giá trị mặc định |
| `retry()` | 42–54 | Thử lại tối đa 10 lần khi gặp `OSError` |
| `remove_tree()` | 57–60 | Xóa thư mục, bỏ qua tệp không xóa được |
| `safe_relative()` | 63–73 | Chặn đường dẫn nguy hiểm trong gói (zip-slip) |
| `set_hidden()`, `ensure_work_dir()` | 76–93 | Tạo và ẩn thư mục `.updates` |
| `file_sha256()` | 96–106 | Mã băm SHA-256 của tệp |

### Dòng 1–14 — Docstring, import và biến kiểu

```python
"""Thao tác tệp an toàn: ghi nguyên tử, đọc JSON, xóa có thử lại, đường dẫn tương đối an toàn."""
from __future__ import annotations

import json
import os                               # ◄ os.replace (đổi tên đè), os.fsync (ép ghi xuống đĩa), os.name
import shutil                           # ◄ rmtree: xóa cả cây thư mục
import time                             # ◄ time.sleep giữa các lần thử lại
from pathlib import Path, PurePosixPath # ◄ PurePosixPath: đường dẫn "thuần" kiểu a/b/c, không đụng tới ổ đĩa thật
from typing import Any, Callable, TypeVar

from updater.config import WORK_DIR_NAME    # ◄ ".updates": thư mục mà gói cập nhật không được ghi vào
from updater.errors import VerificationError

T = TypeVar("T")                        # ◄ biến kiểu: retry() trả về đúng kiểu mà hàm được thử lại trả về
```

### Dòng 17–30 — `write_bytes_atomic()` và `write_json_atomic()`: ghi nguyên tử

```python
def write_bytes_atomic(path: Path, data: bytes) -> None:
    """Ghi ra tệp tạm rồi đổi tên: người đọc chỉ thấy bản cũ hoặc bản mới hoàn chỉnh."""
    path.parent.mkdir(parents=True, exist_ok=True)       # ◄ tạo thư mục cha nếu chưa có
    tmp = path.with_name(path.name + ".tmp")             # ◄ tệp tạm nằm CÙNG thư mục (cùng ổ đĩa) với tệp đích
    with open(tmp, "wb") as stream:
        stream.write(data)
        stream.flush()                                   # ◄ đẩy bộ đệm của Python xuống hệ điều hành
        os.fsync(stream.fileno())                        # ◄ ép hệ điều hành ghi thật xuống đĩa trước khi đi tiếp
    os.replace(tmp, path)                                # ◄ đổi tên đè lên tệp đích: một thao tác duy nhất, không có trạng thái giữa chừng


def write_json_atomic(path: Path, value: Any) -> None:
    """Ghi JSON (UTF-8, thụt lề) theo cách nguyên tử - xem write_bytes_atomic."""
    # ◄ ensure_ascii=False giữ nguyên chữ tiếng Việt; indent=2 để người đọc được khi mở tệp
    write_bytes_atomic(path, json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8"))
```

"Nguyên tử" nghĩa là hoặc xảy ra trọn vẹn, hoặc coi như chưa xảy ra. Nếu ghi thẳng vào tệp đích mà mất điện giữa
chừng, tệp sẽ còn một nửa. Với cách này:

- Mất điện TRƯỚC dòng 25: tệp đích còn nguyên bản cũ, chỉ sót lại một tệp `.tmp` vô hại.
- Mất điện SAU dòng 25: tệp đích là bản mới đầy đủ (nhờ `fsync`, dữ liệu đã nằm trên đĩa trước khi đổi tên).

Các tệp được ghi kiểu này: `staged.json`, `bad_versions.json`, bản sao `latest.json`/chữ ký trong `packages/`, và
quan trọng nhất là `journal.json` (nhật ký thay tệp). Phần mềm chính đọc `staged.json` trong lúc Updater có thể
đang ghi; nhờ đổi tên nguyên tử nó không bao giờ đọc phải tệp dở.

Lưu ý: `os.replace()` ở đây KHÔNG có thử lại. Nếu đúng lúc đó một tiến trình khác đang mở tệp đích (phần mềm diệt
virus, hoặc phần mềm chính đang đọc `staged.json`), Windows từ chối và hàm ném `PermissionError`; bên gọi xử lý
như một lần thất bại bình thường.

### Dòng 33–39 — `read_json()`: đọc JSON "dễ tính"

```python
def read_json(path: Path, default: Any = None) -> Any:
    """Đọc JSON; tệp không có hoặc hỏng thì trả `default`."""
    try:
        with open(path, encoding="utf-8-sig") as stream:     # ◄ utf-8-sig: chấp nhận tệp có BOM
            return json.load(stream)
    except (OSError, ValueError):                        # ◄ không có tệp, không đọc được, hoặc JSON hỏng
        return default
```

Hàm không phân biệt "không có tệp" với "tệp hỏng": cả hai đều thành `default`. Đây là chủ ý - với `staged.json`,
`bad_versions.json`, `journal.json`, một tệp hỏng được xử lý như không có gì.

### Dòng 42–54 — `retry()`: thử lại khi tệp còn bị khóa

```python
def retry(action: Callable[[], T], *, attempts: int = 10, delay: float = 0.5) -> T:
    # ◄ dấu * trong danh sách tham số: attempts và delay phải truyền theo tên (retry(f, attempts=3))
    """
    Thử lại khi gặp PermissionError/OSError: sau khi phần mềm thoát, Windows/phần mềm diệt virus
    có thể còn giữ tệp thêm một lúc.
    """
    for attempt in range(1, attempts + 1):               # ◄ đếm từ 1 tới 10
        try:
            return action()                              # ◄ thành công thì trả kết quả ngay
        except OSError:                                  # ◄ PermissionError là lớp con của OSError
            if attempt == attempts:                      # ◄ đã hết lượt: ném lại nguyên lỗi cuối cùng
                raise
            time.sleep(delay)                            # ◄ chờ nửa giây rồi thử tiếp
    raise AssertionError("unreachable")                  # ◄ không bao giờ tới đây; viết ra để hàm không "rơi" xuống trả None
```

Tối đa 10 lần thử, giữa hai lần nghỉ 0,5 giây, tức chờ lâu nhất khoảng 4,5 giây cho MỖI tệp. `apply._swap()` và
`apply._undo()` bọc từng lệnh `os.replace` trong `retry(lambda: ...)`. Bộ kiểm thử thay `time.sleep` bằng hàm rỗng
(`conftest.py`) để khỏi phải chờ.

### Dòng 57–60 — `remove_tree()`: xóa "cố hết sức"

```python
def remove_tree(path: Path) -> None:
    """Xóa thư mục, bỏ qua tệp không xóa được (ví dụ Updater.exe cũ còn đang chạy)."""
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)          # ◄ tệp nào xóa được thì xóa, tệp bị khóa thì để lại, không báo lỗi
```

Vì lỗi bị bỏ qua, sau khi gọi hàm này thư mục VẪN CÓ THỂ còn tồn tại. Windows không cho xóa một exe đang chạy
(nhưng cho đổi tên nó), nên `Updater.exe` đời cũ nằm trong thư mục sao lưu sẽ sót lại tới lần dọn sau.

### Dòng 63–73 — `safe_relative()`: chặn đường dẫn nguy hiểm trong gói

```python
def safe_relative(name: str) -> PurePosixPath:
    """
    Kiểm tra tên tệp trong gói zip: chặn đường dẫn tuyệt đối, ổ đĩa, `..` (zip-slip)
    và việc ghi đè thư mục làm việc của trình cập nhật.
    """
    rel = PurePosixPath(name.replace("\\", "/"))         # ◄ đưa \ về / rồi tách thành các phần a, b, c
    # ◄ loại: tên rỗng; không có phần nào ("."); bắt đầu bằng / ; có dấu : (ổ đĩa C:, luồng dữ liệu phụ NTFS); có phần ".."
    if not name or not rel.parts or rel.is_absolute() or ":" in name or ".." in rel.parts:
        raise VerificationError(f"Đường dẫn không hợp lệ trong gói: {name!r}")
    if rel.parts[0].lower() == WORK_DIR_NAME:            # ◄ gói không được ghi vào .updates (nhật ký, bản sao lưu, gói chờ)
        raise VerificationError(f"Gói không được ghi vào {WORK_DIR_NAME}: {name!r}")
    return rel                                           # ◄ bên gọi dùng rel.parts để ghép vào thư mục đích
```

"Zip-slip" là kiểu tấn công đặt tên tệp trong zip thành `../../chỗ_khác/tệp`: giải nén ngây thơ sẽ ghi ra NGOÀI
thư mục đích. Hàm này là hàng rào duy nhất chống việc đó. Nó được gọi ở hai nơi: `manifest.parse_manifest()` (kiểm
trường `package`) và `apply.extract_package()` (kiểm tên từng tệp trong gói). Ví dụ:

| Tên | Kết quả |
|---|---|
| `data/readme.txt`, `lib\extra.dll` | Hợp lệ, trả `PurePosixPath("data/readme.txt")`, `PurePosixPath("lib/extra.dll")` |
| `../outside.txt`, `a/../../b` | Bị chặn: có phần `..` |
| `/Windows/x.dll`, `C:\Windows\x.dll` | Bị chặn: đường dẫn tuyệt đối / có ổ đĩa |
| `.updates/staged.json`, `.Updates\x` | Bị chặn: ghi vào thư mục làm việc |

Giới hạn nên biết: phần so khớp `.updates` là so đúng chuỗi. Windows tự bỏ dấu chấm ở cuối tên thư mục, nên một
mục tên `.updates./x` vẫn được ghi vào chính `.updates` mà không bị dòng 71 bắt (đã thử trên Windows 11). Gói do
chính bạn ký nên đây không phải đường cho người ngoài, chỉ là điều cần nhớ nếu muốn siết chặt thêm.

### Dòng 76–93 — `set_hidden()` và `ensure_work_dir()`: thư mục làm việc ẩn

```python
def set_hidden(path: Path) -> None:
    """Ẩn thư mục làm việc trong Explorer (chỉ để gọn mắt, lỗi thì bỏ qua)."""
    if os.name != "nt":                                  # ◄ "nt" = Windows; hệ khác không có thuộc tính ẩn kiểu này
        return
    try:
        import ctypes  # pylint: disable=import-outside-toplevel
        # ◄ ctypes gọi thẳng hàm C trong DLL của Windows; 0x2 = FILE_ATTRIBUTE_HIDDEN (thuộc tính "ẩn")
        ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x2)
    except (AttributeError, OSError):                    # ◄ việc trang trí, thất bại cũng không sao
        pass


def ensure_work_dir(path: Path) -> Path:
    """Tạo thư mục làm việc nếu chưa có (và ẩn nó đi lần đầu tạo). Trả lại chính `path`."""
    created = not path.exists()                          # ◄ ghi nhớ TRƯỚC khi tạo: lần này có phải lần đầu không
    path.mkdir(parents=True, exist_ok=True)              # ◄ đã có thì thôi, không báo lỗi
    if created:
        set_hidden(path)                                 # ◄ chỉ đặt thuộc tính ẩn một lần, lúc vừa tạo
    return path                                          # ◄ trả lại để viết nối: ensure_work_dir(p) / "logs"
```

### Dòng 96–106 — `file_sha256()`: mã băm của tệp

```python
def file_sha256(path: Path, chunk: int = 1024 * 1024) -> str:
    """Mã băm SHA-256 (hex) của tệp, đọc từng khối 1 MB để không tốn bộ nhớ."""
    import hashlib  # pylint: disable=import-outside-toplevel
    digest = hashlib.sha256()                            # ◄ đối tượng băm: nạp dần dữ liệu vào
    with open(path, "rb") as stream:
        while True:
            block = stream.read(chunk)                   # ◄ đọc tối đa 1 MB mỗi lần
            if not block:                                # ◄ hết tệp
                break
            digest.update(block)
    return digest.hexdigest()                            # ◄ 64 ký tự hex viết thường, cùng dạng với `sha256` trong latest.json
```

SHA-256 là "dấu vân tay" của tệp: đổi một bit là mã băm đổi hoàn toàn. `stage.py` gọi hàm này để biết gói đã tải
còn nguyên không (lúc xét có cần tải lại, và lần cuối ngay trước khi cài); `publish.py` gọi để ghi `sha256` vào
bản kê khai.

**Tóm tắt luồng chạy**
- Lúc tải: `stage.stage()` → `ensure_work_dir()` → `write_bytes_atomic()` / `write_json_atomic()` ghi bản sao bản
  kê khai, chữ ký và `staged.json`.
- Lúc cài: `apply.extract_package()` gọi `safe_relative()` cho từng tệp trong zip; `apply._swap()` ghi
  `journal.json` bằng `write_json_atomic()` rồi đổi chỗ từng tệp qua `retry()`.
- Lúc khôi phục: `apply._undo()` đọc nhật ký bằng `read_json()`, trả tệp cũ về bằng `retry()`, dọn bằng `remove_tree()`.
- `file_sha256()` được gọi trước khi quyết định tải lại và ngay trước khi cài.

**Lưu ý khi sửa tệp này**
- Tệp tạm của `write_bytes_atomic()` phải ở cùng thư mục với tệp đích. Đưa nó sang `%TEMP%` (có thể khác ổ đĩa)
  là `os.replace()` hỏng và mất tính nguyên tử.
- Tên tệp tạm cố định (`<tên>.tmp`): hai tiến trình cùng ghi một tệp sẽ giẫm lên nhau. Hiện an toàn vì mọi lệnh
  ghi đều chạy trong khóa `updater_lock`.
- `retry()` chỉ bắt `OSError`. Lỗi loại khác (ví dụ `VerificationError`) đi thẳng ra ngoài ngay lần đầu - đúng ý.
- Nới lỏng `safe_relative()` là mở đường cho gói ghi ra ngoài thư mục cài đặt hoặc ghi đè nhật ký khôi phục.
- `apply._swap()` chạy sau khi `Updater.exe` có thể đã bị đổi chỗ. Hai lệnh `import` nằm trong thân hàm ở tệp này
  (`ctypes`, `hashlib`) vô hại vì các module đó đã được nạp từ trước; xem thêm lưu ý ở phần `apply.py` (tài liệu 16b).

---

## `update_app/updater/winapi.py`

**Vai trò.** Ba việc phải nhờ tới Windows: khóa liên tiến trình để chỉ một trình cập nhật chạy mỗi lúc
(`updater_lock()` - dùng ở `cli._cmd_stage()`, `_cmd_apply()`, `_cmd_rollback()` và `install.install()`), chờ một
tiến trình thoát (`wait_for_exit()` - dùng ở `cli._wait_until_closed()`), và mở chương trình tách rời
(`spawn_detached()` - dùng ở `apply.launch_app()`). Hằng `CREATE_NO_WINDOW` được `apply.run_self_test()` dùng.
Các hàm Windows được gọi qua `ctypes`, không cần thư viện ngoài.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, hằng số | 1–22 | Mã lỗi, quyền truy cập, cờ tạo tiến trình của Windows |
| `_kernel32()` | 25–37 | Nạp `kernel32.dll`, khai báo kiểu cho các hàm sẽ gọi |
| `updater_lock()` | 40–63 | Khóa liên tiến trình bằng mutex có tên |
| `wait_for_exit()` | 66–86 | Chờ một PID thoát, có giới hạn thời gian |
| `spawn_detached()` | 89–101 | Mở chương trình sống độc lập với trình cập nhật |

### Dòng 1–22 — Docstring, import và hằng số Windows

```python
"""Các hàm Windows dùng qua ctypes: khóa liên tiến trình, chờ tiến trình thoát, chạy ẩn."""
from __future__ import annotations

import ctypes                           # ◄ gọi hàm C trong DLL của Windows trực tiếp từ Python
import os
import subprocess                       # ◄ mở tiến trình con
import time
from contextlib import contextmanager
from typing import Iterator, Sequence

from updater.errors import BusyError

ERROR_ALREADY_EXISTS = 183              # ◄ mã lỗi Windows "đối tượng đã tồn tại" (khai báo sẵn, hiện chưa dùng tới)
SYNCHRONIZE = 0x00100000                # ◄ quyền tối thiểu trên một tiến trình: chỉ đủ để CHỜ nó kết thúc
WAIT_OBJECT_0 = 0                       # ◄ kết quả WaitForSingleObject: chờ thành công
WAIT_TIMEOUT = 0x102                    # ◄ kết quả WaitForSingleObject: hết giờ (khai báo sẵn, hiện chưa dùng tới)

# Cờ tạo tiến trình: không cửa sổ console, tách khỏi tiến trình cha
CREATE_NO_WINDOW = 0x08000000           # ◄ chương trình console chạy mà không bật cửa sổ đen
DETACHED_PROCESS = 0x00000008           # ◄ tiến trình con không dùng chung console với tiến trình cha
CREATE_NEW_PROCESS_GROUP = 0x00000200   # ◄ nhóm tiến trình riêng: Ctrl+C gửi cho cha không lan sang con
CREATE_BREAKAWAY_FROM_JOB = 0x01000000  # ◄ thoát khỏi "job" của tiến trình cha (giải thích ở spawn_detached)
```

Đây là các hằng số lấy từ tài liệu Windows API. Python không có sẵn tên cho hết chúng nên tệp tự khai báo.

### Dòng 25–37 — `_kernel32()`: nạp `kernel32.dll` và khai báo kiểu

```python
def _kernel32():
    """Nạp kernel32.dll và khai báo kiểu tham số/kết quả cho các hàm dùng tới."""
    from ctypes import wintypes  # pylint: disable=import-outside-toplevel
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)     # ◄ use_last_error: ctypes giữ lại mã lỗi Windows sau mỗi lần gọi
    k32.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)   # ◄ (thuộc tính bảo mật, giữ ngay?, tên)
    k32.CreateMutexW.restype = wintypes.HANDLE               # ◄ trả về "tay nắm" (handle) của mutex
    k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)       # ◄ (quyền xin, cho con kế thừa?, PID)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)             # ◄ (handle, số mili giây chờ tối đa)
    k32.WaitForSingleObject.restype = wintypes.DWORD
    k32.ReleaseMutex.argtypes = (wintypes.HANDLE,)
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    return k32
```

**Vì sao phải khai báo `argtypes` / `restype`.** `ctypes` mặc định coi mọi giá trị trả về là số nguyên 32 bit.
Trên Windows 64 bit, handle rộng 64 bit; không khai báo `restype = HANDLE` thì handle có thể bị cắt cụt và các
lệnh gọi sau dùng nhầm đối tượng. `argtypes` giúp `ctypes` đổi đúng kiểu (ví dụ chuỗi Python thành chuỗi Unicode
của Windows) và báo lỗi sớm khi truyền sai. Lệnh `import wintypes` đặt trong hàm để chỉ nạp khi thật sự chạy trên
Windows; hàm này chỉ được gọi sau khi đã kiểm `os.name == "nt"`.

### Dòng 40–63 — `updater_lock()`: mỗi lúc chỉ một trình cập nhật

```python
@contextmanager                         # ◄ dùng dạng `with updater_lock(tên, wait_seconds=...):`
def updater_lock(app_name: str, wait_seconds: float = 0) -> Iterator[None]:
    """
    Chỉ cho một trình cập nhật chạy mỗi lúc (trong phiên đăng nhập Windows hiện tại).
    Hết `wait_seconds` mà chưa có khóa thì ném BusyError.
    """
    if os.name != "nt":                                  # ◄ không phải Windows (chỉ gặp khi phát triển/kiểm thử): không khóa gì
        yield
        return
    k32 = _kernel32()
    handle = k32.CreateMutexW(None, False, f"Local\\{app_name}.Updater")     # ◄ tạo mutex có tên, hoặc mở mutex trùng tên đã có
    if not handle:                                       # ◄ NULL = Windows từ chối (ví dụ tên không hợp lệ)
        raise OSError(ctypes.get_last_error(), "CreateMutexW thất bại")
    try:
        result = k32.WaitForSingleObject(handle, int(max(wait_seconds, 0) * 1000))   # ◄ xin giữ khóa, chờ tối đa ngần ấy mili giây
        # WAIT_ABANDONED (0x80): trình cập nhật trước bị tắt ngang -> vẫn nhận được khóa
        if result not in (WAIT_OBJECT_0, 0x80):          # ◄ hết giờ (0x102) hoặc lỗi: tiến trình khác đang giữ khóa
            raise BusyError("Một trình cập nhật khác đang chạy")
        try:
            yield                                        # ◄ thân khối `with` của bên gọi chạy ở đây, trong lúc giữ khóa
        finally:
            k32.ReleaseMutex(handle)                     # ◄ trả khóa, kể cả khi thân khối `with` ném lỗi
    finally:
        k32.CloseHandle(handle)                          # ◄ đóng handle trong mọi trường hợp để không rò rỉ tài nguyên
```

**Mutex là gì.** Mutex (viết tắt của "loại trừ lẫn nhau") là một đối tượng do Windows quản lý, mỗi lúc chỉ một
luồng "giữ" được. Mutex CÓ TÊN thì nhiều tiến trình cùng nhìn thấy: tiến trình thứ hai mở đúng tên đó sẽ phải
chờ tới khi tiến trình thứ nhất trả. Nhờ vậy hai `Updater.exe` (ví dụ một lượt `stage` đang tải và một lượt
`apply` vừa được gọi) không bao giờ cùng sửa `.updates` hay cùng thay tệp.

Từng bước:

1. `CreateMutexW(None, False, tên)`: tham số thứ hai `False` nghĩa là "chưa giữ khóa ngay lúc tạo".
2. `WaitForSingleObject(handle, ms)`: xin giữ khóa. `wait_seconds=0` thì hỏi một lần rồi về ngay.
3. Kết quả `0` (`WAIT_OBJECT_0`) là đã giữ được. Kết quả `0x80` (`WAIT_ABANDONED`) cũng là đã giữ được, kèm thông
   tin: tiến trình giữ khóa trước đó đã chết mà chưa trả (ví dụ bị tắt bằng Task Manager). Khi đó dữ liệu trên
   đĩa có thể đang dở dang; việc dọn dẹp do `apply.recover_interrupted()` lo, không phải việc của hàm này.
4. Hai khối `try/finally` lồng nhau bảo đảm: đã giữ khóa thì luôn trả, đã mở handle thì luôn đóng.

Thời gian chờ mà từng bên gọi chọn:

| Bên gọi | `wait_seconds` | Lý do |
|---|---|---|
| `cli._cmd_stage()` | 0 | Tải ngầm không gấp: đang có trình cập nhật khác thì bỏ lượt này (mã thoát 3) |
| `cli._cmd_apply()` | 600 | Có thể một lượt tải ngầm đang chạy dở: chờ tối đa 10 phút |
| `cli._cmd_rollback()` | 60 | Lệnh do người quản trị gõ tay |
| `install.install()` | 60 | Trình cài lần đầu |

Ba điều cần nhớ:

- Tiền tố `Local\` đặt mutex trong phạm vi MỘT phiên đăng nhập Windows. Hai người dùng đăng nhập cùng lúc (chuyển
  nhanh người dùng, Remote Desktop) có hai mutex riêng, không khóa lẫn nhau. Với cách cài mặc định vào
  `%LOCALAPPDATA%` (mỗi người một thư mục) thì không sao; nếu nhiều phiên dùng chung một thư mục cài đặt thì khóa
  này không đủ.
- Tên khóa chỉ phụ thuộc `app_name`, không phụ thuộc thư mục cài đặt.
- Mutex thuộc về LUỒNG đã giữ nó; phải trả từ chính luồng đó. Updater chỉ có một luồng nên điều kiện này luôn đúng.

### Dòng 66–86 — `wait_for_exit()`: chờ một tiến trình thoát

```python
def wait_for_exit(pid: int, timeout: float) -> bool:
    """Chờ tiến trình `pid` thoát. True nếu đã thoát (hoặc không còn tồn tại)."""
    if pid <= 0:                                         # ◄ PID không hợp lệ: coi như không có gì để chờ
        return True
    if os.name != "nt":                                  # ◄ nhánh cho hệ khác Windows (phát triển/kiểm thử)
        deadline = time.monotonic() + timeout            # ◄ monotonic: đồng hồ không bị ảnh hưởng khi chỉnh giờ hệ thống
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)                          # ◄ tín hiệu 0 không giết ai, chỉ hỏi "PID này còn sống không"
            except OSError:
                return True                              # ◄ không còn tiến trình đó
            time.sleep(0.2)
        return False
    k32 = _kernel32()
    handle = k32.OpenProcess(SYNCHRONIZE, False, pid)    # ◄ xin handle chỉ với quyền "được chờ"
    if not handle:
        return True     # Không mở được: tiến trình đã thoát (hoặc không phải của mình)
    try:
        # ◄ handle của tiến trình chuyển sang trạng thái "báo hiệu" khi tiến trình kết thúc; True nếu điều đó xảy ra trong hạn
        return k32.WaitForSingleObject(handle, int(timeout * 1000)) == WAIT_OBJECT_0
    finally:
        k32.CloseHandle(handle)
```

Phần mềm chính truyền PID của nó qua `--wait-pid` (hàm `_own_process_ids()` trong
`src/services/update_service.py`; bản đóng gói một tệp có hai tiến trình nên truyền hai PID). Updater chờ các PID
đó biến mất rồi mới đụng vào tệp.

Hạn chế: hàm chỉ biết SỐ PID, không biết đó có còn là phần mềm của mình không. Windows được phép cấp lại số PID
vừa trống cho một tiến trình khác. Nếu điều đó xảy ra trước khi Updater kịp gọi `OpenProcess` (dễ gặp hơn khi
Updater phải chờ khóa lâu), hàm sẽ chờ nhầm một chương trình lạ tới hết `timeout` rồi trả `False`; lệnh `apply`
báo "chưa thoát" (mã 3) và lần sau mới cài. Không gây hỏng dữ liệu, chỉ trễ.

### Dòng 89–101 — `spawn_detached()`: mở chương trình tách rời

```python
def spawn_detached(command: Sequence[str], cwd: str | None = None) -> subprocess.Popen:
    """Mở chương trình tách rời khỏi trình cập nhật (trình cập nhật thoát thì nó vẫn chạy)."""
    # ◄ không cho con dùng chung tệp/ống dẫn nào với Updater: vào/ra chuẩn đều nối tới "thiết bị rỗng"
    kwargs = {"cwd": cwd, "close_fds": True,
              "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name != "nt":
        # ◄ hệ khác Windows: phiên (session) mới để con không chết theo cha
        return subprocess.Popen(list(command), start_new_session=True, **kwargs)  # pylint: disable=consider-using-with
    base = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP   # ◄ ghép hai cờ bằng phép OR bit
    try:
        # ◄ lần thử đầu: thêm cờ thoát khỏi job của tiến trình cha
        return subprocess.Popen(list(command), creationflags=base | CREATE_BREAKAWAY_FROM_JOB,  # pylint: disable=consider-using-with
                                **kwargs)
    except OSError:
        # Job object không cho tách ra -> chạy không tách (vẫn hoạt động bình thường)
        # ◄ lần thử hai: bỏ cờ thoát job
        return subprocess.Popen(list(command), creationflags=base, **kwargs)  # pylint: disable=consider-using-with
```

`subprocess.Popen` mở tiến trình con và trả về ngay, không chờ nó chạy xong. Đối tượng `Popen` trả về được
`apply.launch_and_watch()` dùng để hỏi "phần mềm vừa mở còn sống không" (`process.poll()`).

**"Job" là gì và vì sao phải thoát ra.** Job object là cách Windows gom một nhóm tiến trình để quản lý chung; nơi
tạo job có thể đặt luật "job đóng thì giết hết tiến trình bên trong". Nếu Updater đang nằm trong một job như vậy,
phần mềm vừa được mở lại có thể bị giết theo. Cờ `CREATE_BREAKAWAY_FROM_JOB` xin cho tiến trình con ra khỏi job.
Job không cho phép thì Windows từ chối tạo tiến trình (`OSError`), và hàm thử lại không có cờ đó: thà mở được
phần mềm trong job còn hơn không mở được.

Phần mềm chính có một hàm gần như y hệt (`_spawn_detached()` trong `src/services/update_service.py`) để mở
`Updater.exe apply`: hai chương trình mở lẫn nhau theo cùng một cách.

**Tóm tắt luồng chạy**
- `cli._cmd_*()` mở `with updater_lock(app_name, wait_seconds=...)`: không giữ được khóa thì `BusyError`.
- Trong khóa, `cli._wait_until_closed()` gọi `wait_for_exit(pid, thời_gian_còn_lại)` cho từng PID của `--wait-pid`.
- Cài xong, `apply.launch_app()` gọi `spawn_detached([exe, *tham_số], cwd=thư_mục_cài_đặt)` để mở lại phần mềm.
- Ra khỏi khối `with`: `ReleaseMutex` rồi `CloseHandle`; trình cập nhật khác đang chờ sẽ được chạy.

**Lưu ý khi sửa tệp này**
- Đừng đổi tên mutex (`Local\<app_name>.Updater`) giữa hai phiên bản Updater: trong lúc chuyển tiếp, Updater cũ và
  Updater mới sẽ không còn loại trừ nhau.
- Thêm hàm Windows mới thì khai báo `argtypes`/`restype` trong `_kernel32()`, nhất là hàm trả về handle hay con trỏ.
- Giữ nguyên thứ tự `ReleaseMutex` trước, `CloseHandle` sau, và giữ cả hai trong `finally`.
