# Updater.exe: dòng lệnh, trình cài lần đầu và công cụ soi bản build

Ba tệp này là lớp ngoài cùng của phần cập nhật tự động. `cli.py` là dòng lệnh của `Updater.exe`: nhận lệnh từ phần
mềm chính, giữ khóa, chờ phần mềm tắt hẳn, gọi các bước tải/cài rồi đổi kết quả thành mã thoát. `install.py` là mã
nguồn của trình cài lần đầu `<app_name>-Setup.exe`, dùng lại đúng các bước tải và cài đó cho một máy chưa có gì.
`tools/audit.py` chạy trên máy phát hành để chặn bản build có lẫn mật khẩu/khóa trước khi gói được phát tán. Các
bước tải và thay tệp mà chúng gọi nằm ở tài liệu [16b_updater_tai_cai_dat.md](16b_updater_tai_cai_dat.md); phần
"móng" (cấu hình, mã thoát, khóa liên tiến trình, chữ ký) ở [16a_updater_loi.md](16a_updater_loi.md).

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`update_app/updater/cli.py`](../../update_app/updater/cli.py) | 259 | Dòng lệnh của `Updater.exe`: `stage`, `apply`, `update`, `rollback`, `check`, `status` |
| [`update_app/updater/install.py`](../../update_app/updater/install.py) | 171 | Mã nguồn của `<app_name>-Setup.exe`: cài lần đầu, tạo lối tắt |
| [`update_app/tools/audit.py`](../../update_app/tools/audit.py) | 166 | Soi bản build: chặn tệp/giá trị bí mật trước khi phát hành |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

**Ba chương trình, ba nơi chạy (nên đọc trước khi vào từng tệp)**

| Chương trình | Chạy ở đâu | Ai mở nó | Cửa sổ | Ghi log ở đâu |
|---|---|---|---|---|
| `Updater.exe` (`cli.py`) | Máy người dùng, trong thư mục cài đặt | Phần mềm chính (`src/services/update_service.py`), hoặc người quản trị gõ tay | Không có (đóng gói `--noconsole`) | `.updates/logs/updater.log` |
| `<app_name>-Setup.exe` (`install.py`) | Máy người dùng, chạy từ nơi phát hành | Người dùng nhấp đúp, hoặc script đăng nhập (GPO) | Console | Chỉ in ra console |
| `tools/audit.py` | Máy phát hành | `tools/publish.py` (mỗi lần phát hành), hoặc chạy riêng qua `run_audit.py` | Console | Chỉ in ra console |

Các lệnh của `Updater.exe`:

| Lệnh | Ai gọi | Chờ khóa tối đa | Việc làm | Mã thoát có thể gặp |
|---|---|---|---|---|
| `stage` | `UpdateService.run_stage()`, trong luồng nền, 4 giờ một lần | 0 giây | Khôi phục lượt dở → tải ngầm bản mới | 0, 10, 3, 4, 2 |
| `apply` | `UpdateService.spawn_apply()`: lúc thoát, lúc khởi động mà có gói chờ, bản vá khẩn | 600 giây | Chờ phần mềm tắt → cài → (mở lại) | 0, 10, 5, 3, 4, 2 |
| `update` | Gõ tay, hoặc `Updater.exe` không tham số | 600 giây | Tải → chờ tắt → cài → mở lại | như `apply` |
| `rollback` | Người quản trị gõ tay | 60 giây | Quay về phiên bản liền trước | 0, 4, 2 |
| `check` | Gõ tay | không dùng khóa | Hỏi máy chủ, in bản kê khai | 0, 10, 4, 2 |
| `status` | Gõ tay | không dùng khóa | In trạng thái cập nhật của máy | 0, 2 |

Ý nghĩa mã thoát (khai báo ở `updater/errors.py`, tài liệu 16a): `0` thành công hoặc không có gì để làm · `10` có
gói chờ (lệnh `stage`) hoặc đã cài bản mới (lệnh `apply`) · `2` cấu hình lỗi · `3` đang bận · `4` lỗi · `5` đã cài
nhưng bản mới chết khi mở, đã quay về bản cũ.

---

## `update_app/updater/cli.py`

**Vai trò.** Điểm vào dòng lệnh của trình cập nhật. `update_app/updater_entry.py` (bản đóng gói `Updater.exe`) và
`updater/__main__.py` (`python -m updater`) đều chỉ gọi `main()` ở đây. Phần mềm chính chạy nó theo hai cách, cả hai
nằm trong `src/services/update_service.py`: `UpdateService.run_stage()` chạy `Updater.exe stage` rồi chờ mã thoát;
`UpdateService.spawn_apply()` mở `Updater.exe apply --wait-pid ... [--relaunch -- ...]` tách rời và không chờ kết
quả. Tệp này không tự tải hay thay tệp. Việc của nó là sắp thứ tự (giữ khóa → chờ phần mềm tắt → gọi `stage.py` /
`apply.py`), bắt lỗi, đổi kết quả thành mã thoát, và giữ lời hứa "đã bảo mở lại phần mềm thì luôn mở lại".

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–15 | Bảng tra cứu các lệnh |
| Import, `logger`, hằng số | 16–38 | `SKIP_UPDATE_FLAG`, `COMMANDS` |
| `_setup_logging()` | 41–58 | Ghi log vào `.updates/logs/updater.log` (và ra stderr nếu có console) |
| `_build_parser()` | 61–78 | Khai báo lệnh con và tùy chọn |
| `_split_app_args()` | 81–87 | Tách phần sau `--` dành cho phần mềm chính |
| `_wait_until_closed()` | 90–110 | Chờ phần mềm tắt hẳn trước khi thay tệp |
| `_cmd_apply()` | 113–147 | Lệnh `apply` và `update` |
| `_relaunch_old()` | 150–155 | Mở lại phần mềm kèm `--skip-update` |
| `_cmd_rollback()` | 158–176 | Lệnh `rollback` |
| `_cmd_stage()` | 179–190 | Lệnh `stage` |
| `_cmd_check()` | 193–204 | Lệnh `check` |
| `_cmd_status()` | 207–220 | Lệnh `status` |
| `_force_utf8_output()` | 223–230 | Đổi đầu ra console sang UTF-8 |
| `main()` | 233–259 | Điểm vào: đọc tham số, dựng log, nạp cấu hình, chia việc cho từng lệnh |

### Dòng 1–15 — Docstring: bảng tra cứu các lệnh

```python
# ◄ docstring đầu tệp: bảng tra cứu cho người đọc mã; argparse không dùng tới đoạn chữ này
"""
Dòng lệnh của Updater.exe. Mọi lệnh đều chạy im lặng (không cửa sổ), ghi log vào
`<thư mục cài đặt>/.updates/logs/updater.log`.

    Updater.exe stage                                  kiểm tra + tải ngầm bản mới (mã thoát 10 = có gói chờ)
    Updater.exe apply --wait-pid N [--relaunch] [-- <tham số cho phần mềm>]
                                                       chờ phần mềm thoát, cài gói chờ, (mở lại)
    Updater.exe update [--wait-pid N]                  stage + apply + mở lại (cập nhật ngay)
    Updater.exe rollback [--wait-pid N] [--relaunch]   quay về phiên bản liền trước
    Updater.exe check | status                         in thông tin (dùng khi kiểm tra bằng tay)
    Updater.exe                                        (không tham số) = update, tương thích bản cũ
                                                       của phần mềm vốn chỉ mở Updater.exe rồi thoát.

Tùy chọn chung: --install-dir DIR (mặc định: thư mục chứa Updater.exe).
"""
```

Vài điều docstring nói rất ngắn:

- **"Chạy im lặng".** `Updater.exe` được đóng gói không có console (`build_exe.py` truyền `--noconsole`), nên không
  cửa sổ nào hiện ra và `print()` không in đi đâu cả. Muốn biết nó đã làm gì thì đọc `updater.log`.
- **"Mã thoát 10 = có gói chờ".** Đó là cách lệnh `stage` trả lời phần mềm chính. `UpdateService.run_stage()` coi
  `0`, `3`, `10` là bình thường; gặp mã khác thì ghi một dòng cảnh báo vào log của phần mềm. Dù mã nào, nó vẫn tự
  đọc lại `.updates/staged.json` để biết có gói chờ hay không, nên mã thoát chỉ là thông tin phụ.
- **`Updater.exe` không tham số = `update`.** Giữ tương thích với các bản phần mềm đời cũ, vốn chỉ mở
  `Updater.exe` rồi tự thoát.
- **`--install-dir` là tùy chọn CHUNG**, phải đứng TRƯỚC tên lệnh (lý do ở phần `_build_parser()`).

### Dòng 16–38 — Import, logger và hằng số

```python
from __future__ import annotations      # ◄ chú thích kiểu không bị tính lúc chạy (chỉ để người và công cụ đọc)

import argparse                         # ◄ phân tích tham số dòng lệnh
import json                             # ◄ in kết quả của lệnh check / status
import logging
import sys
import time                             # ◄ đồng hồ và sleep khi chờ phần mềm tắt
# ◄ tệp log tự "xoay vòng" khi đầy (xem _setup_logging)
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import List, Optional, Sequence

# ◄ bí danh applying / staging: tránh trùng với tên lệnh "apply", "stage" và với các biến cùng tên
from updater import __version__, apply as applying, stage as staging
# ◄ Context = cấu hình + các đường dẫn .updates; load_context đọc data/update_information.json
from updater.config import Context, load_context, default_install_dir, WORK_DIR_NAME
# ◄ sáu mã thoát và ba lớp lỗi; bảng đầy đủ nằm ở errors.py (tài liệu 16a)
from updater.errors import (EXIT_BUSY, EXIT_CONFIG, EXIT_FAILED, EXIT_OK, EXIT_ROLLED_BACK,
                            EXIT_UPDATE, BusyError, ConfigError, UpdateError)
from updater.fsutil import ensure_work_dir, read_json
# ◄ khóa liên tiến trình (mutex) và hàm chờ một PID thoát
from updater.winapi import updater_lock, wait_for_exit

# ◄ logger "cha" của cả gói updater: "updater.stage", "updater.apply" là con của nó
logger = logging.getLogger("updater")

# Phần mềm chính nhận cờ này thì KHÔNG cố cài gói chờ lúc khởi động (tránh vòng lặp khi cài lỗi)
# ◄ phải giống hệt hằng SKIP_UPDATE_FLAG trong src/services/update_service.py
SKIP_UPDATE_FLAG = "--skip-update"
# ◄ tên các lệnh; main() dùng để biết người gọi có nêu lệnh hay không
COMMANDS = ("stage", "check", "status", "apply", "update", "rollback")
```

`SKIP_UPDATE_FLAG` có một bản sao ở `src/services/update_service.py`. Khi lượt cài không thành, Updater mở lại phần
mềm kèm cờ này (`_relaunch_old()`); phía phần mềm, `pop_skip_update_flag()` gỡ cờ khỏi `sys.argv` và
`apply_on_startup(..., skip=True)` bỏ qua việc giao cài ở lần mở đó. Hai chương trình không dùng chung mã, nên
chuỗi phải được giữ giống nhau bằng tay. Thêm nữa, Updater ĐỜI CŨ là kẻ mở lại phần mềm ĐỜI MỚI ngay sau khi cập
nhật, nên chuỗi này phải ổn định qua các phiên bản.

`logger` ở đây lấy tên `"updater"` chứ không dùng `__name__` (vốn sẽ là `"updater.cli"`). Các dòng log của tệp này
vì thế mang tên ngắn `updater`, phân biệt với `updater.stage` và `updater.apply`.

### Dòng 41–58 — `_setup_logging()`: nơi ghi log

```python
def _setup_logging(install_dir: Path, verbose: bool) -> None:
    """Ghi log vào .updates/logs/updater.log (xoay vòng 1 MB x 3 tệp) và ra stderr nếu có console."""
    root = logging.getLogger()                           # ◄ logger GỐC: bản ghi của mọi logger khác đều đi qua đây
    root.setLevel(logging.DEBUG if verbose else logging.INFO)    # ◄ có --verbose thì ghi cả mức DEBUG
    # ◄ khuôn của mỗi dòng log: thời gian [PID] mức tên-logger: nội dung
    fmt = logging.Formatter("%(asctime)s [%(process)d] %(levelname)s %(name)s: %(message)s")
    try:
        # ◄ <thư mục cài đặt>/.updates/logs; ensure_work_dir tạo .updates (và đặt thuộc tính ẩn) nếu chưa có
        log_dir = ensure_work_dir(install_dir / WORK_DIR_NAME) / "logs"
        log_dir.mkdir(exist_ok=True)
        # ◄ tệp đầy 1 MB thì bị đổi tên thành updater.log.1 (rồi .2, .3) và một tệp mới được mở; giữ tối đa 3 tệp cũ
        handler = RotatingFileHandler(log_dir / "updater.log", maxBytes=1_000_000, backupCount=3,
                                      encoding="utf-8")
        handler.setFormatter(fmt)
        root.addHandler(handler)                         # ◄ gắn bộ ghi tệp vào logger gốc
    except OSError:
        pass    # Không ghi được log thì vẫn cập nhật bình thường
    if sys.stderr is not None:   # Bản đóng gói không có console thì stderr = None
        console = logging.StreamHandler(sys.stderr)      # ◄ có console (chạy từ mã nguồn): in thêm ra màn hình
        console.setFormatter(fmt)
        root.addHandler(console)
```

Một dòng log trông như sau (`4321` là PID của tiến trình Updater):

```text
2026-12-25 08:00:01,123 [4321] INFO updater: Updater 1.0.0: stage (thư mục C:\Users\an\AppData\Local\Programs\DucQuan)
```

**Vì sao viết như vậy.**

- *Có `[%(process)d]` trong khuôn* vì hai tiến trình Updater có thể cùng ghi một tệp: một lượt `stage` đang tải dở
  và một lượt `apply` vừa được mở, đang đứng chờ khóa. Nhìn PID là tách được dòng nào của ai.
- *Lỗi ghi log không được làm hỏng việc cập nhật*: cả đoạn dựng tệp log nằm trong `try ... except OSError: pass`.
- *`sys.stderr is not None`*: bản đóng gói không console không có luồng lỗi chuẩn (`sys.stderr` là `None`); gắn bộ
  ghi vào `None` sẽ gây lỗi ở mỗi dòng log.
- *Hàm được gọi TRƯỚC `load_context()`* (xem `main()`), để cả lỗi "không thấy tệp cấu hình" cũng nằm trong log.

Hai điều nên biết:

- "Xoay vòng" là ĐỔI TÊN tệp, mà Windows không cho đổi tên tệp đang được tiến trình khác mở. Nếu tệp log chạm 1 MB
  đúng lúc có hai Updater cùng chạy, việc xoay vòng thất bại, `logging` nuốt lỗi và dòng log đó bị mất; chuyện này
  lặp lại cho tới khi chỉ còn một tiến trình. Chỉ ảnh hưởng tới log, không ảnh hưởng tới việc cập nhật.
- Vì chạy trước khi kiểm tra cấu hình, hàm tạo `<thư mục>/.updates/logs` ở BẤT KỲ thư mục nào được truyền qua
  `--install-dir`. Gõ nhầm đường dẫn thì chính thư mục gõ nhầm cũng được tạo ra (`mkdir(parents=True)` trong
  `ensure_work_dir()`), bên trong có `.updates/logs`, rồi lệnh mới dừng với mã 2.

### Dòng 61–78 — `_build_parser()`: khai báo lệnh và tùy chọn

```python
def _build_parser() -> argparse.ArgumentParser:
    """Khai báo các lệnh con và tùy chọn dòng lệnh (xem docstring đầu tệp)."""
    # ◄ prog: tên chương trình hiện trong thông báo cách dùng
    parser = argparse.ArgumentParser(prog="Updater", description="Trình cập nhật tự động")
    parser.add_argument("--install-dir", type=Path, default=None)    # ◄ tùy chọn chung; type=Path: tự đổi chuỗi thành Path
    parser.add_argument("--verbose", action="store_true")    # ◄ có mặt thì True, vắng thì False
    parser.add_argument("--version", action="version", version=__version__)      # ◄ in số phiên bản của Updater rồi thoát
    sub = parser.add_subparsers(dest="command")          # ◄ các lệnh con; tên lệnh được lưu vào args.command
    sub.add_parser("stage", help="Kiểm tra và tải ngầm bản mới")
    sub.add_parser("check", help="Chỉ kiểm tra, in bản mới nhất")
    sub.add_parser("status", help="In trạng thái cập nhật trên máy này")
    for name in ("apply", "update", "rollback"):         # ◄ ba lệnh có thay tệp dùng chung bốn tùy chọn dưới
        cmd = sub.add_parser(name)
        # ◄ action="append": mỗi lần gặp --wait-pid thì thêm một số vào danh sách, nên truyền được nhiều PID
        cmd.add_argument("--wait-pid", type=int, action="append", default=[],
                         help="Chờ tiến trình này thoát trước khi thay tệp (lặp lại được)")
        cmd.add_argument("--wait-timeout", type=float, default=180.0)    # ◄ chờ phần mềm tắt tối đa 180 giây
        cmd.add_argument("--relaunch", action="store_true", help="Mở lại phần mềm sau khi xong")
        cmd.add_argument("--health-seconds", type=float, default=20.0)   # ◄ số giây theo dõi phần mềm sau khi mở lại
    return parser
```

`argparse` chia tham số thành hai tầng. Tùy chọn khai báo trên `parser` (`--install-dir`, `--verbose`,
`--version`) phải đứng TRƯỚC tên lệnh; tùy chọn khai báo trên từng lệnh con (`--wait-pid`...) đứng SAU tên lệnh:

```text
Updater.exe --install-dir "D:\App" status          đúng
Updater.exe status --install-dir "D:\App"          sai: argparse báo "unrecognized arguments", mã thoát 2
Updater.exe apply --wait-pid 4321 --wait-pid 4300 --relaunch -- --minimized
```

Dòng thứ ba đúng là dạng lệnh mà `UpdateService.spawn_apply()` dựng ra: mỗi PID một lần `--wait-pid` (bản đóng gói
một tệp của phần mềm chính có hai tiến trình), và phần sau `--` là tham số gốc của phần mềm.

Điều cần biết:

- Khi tham số sai, `argparse` tự kết thúc chương trình với mã thoát 2. Việc này xảy ra TRƯỚC `_setup_logging()`
  nên không để lại dòng nào trong `updater.log`, và mã 2 trùng với `EXIT_CONFIG`. Thấy mã 2 mà log trống thì hãy
  nghi dòng lệnh trước.
- `stage`, `check`, `status` không có tùy chọn riêng: `Updater.exe stage --relaunch` là lỗi.
- `--wait-timeout` và `--health-seconds` hiện không được phần mềm chính truyền; chúng luôn nhận giá trị mặc định
  (180 và 20 giây) trừ khi bạn gõ tay.

### Dòng 81–87 — `_split_app_args()`: tách tham số của phần mềm chính

```python
def _split_app_args(argv: Sequence[str]) -> tuple[List[str], List[str]]:
    """Phần sau `--` là tham số chuyển nguyên cho phần mềm khi mở lại."""
    argv = list(argv)                                    # ◄ chép thành list để dùng được .index() và cắt lát
    if "--" in argv:
        index = argv.index("--")                         # ◄ vị trí dấu -- ĐẦU TIÊN
        return argv[:index], argv[index + 1:]            # ◄ (phần của Updater, phần của phần mềm); bỏ chính dấu --
    return argv, []                                      # ◄ không có -- : tất cả là của Updater
```

Ví dụ: `["apply", "--wait-pid", "4321", "--relaunch", "--", "--minimized", "update"]` được tách thành
`["apply", "--wait-pid", "4321", "--relaunch"]` và `["--minimized", "update"]`. Phần thứ hai được giữ nguyên và
trao lại cho phần mềm khi mở lại.

Việc tách diễn ra trước mọi xử lý khác trong `main()`. Nhờ vậy một tham số của PHẦN MỀM tình cờ trùng tên lệnh
(như `update` trong ví dụ) không làm Updater hiểu nhầm.

### Dòng 90–110 — `_wait_until_closed()`: chờ phần mềm tắt hẳn

```python
def _wait_until_closed(ctx: Context, pids: Sequence[int], timeout: float) -> None:
    """
    Chờ các tiến trình được chỉ định thoát, rồi chờ tệp exe hết bị dùng (phòng khi phần mềm đang
    chạy ở phiên khác, hoặc bản cũ mở Updater.exe mà không truyền --wait-pid).
    Windows cho phép ĐỔI TÊN exe đang chạy nên phải tự kiểm tra bằng cách mở để ghi.
    """
    deadline = time.monotonic() + timeout                # ◄ một hạn chót chung cho cả hai giai đoạn chờ
    for pid in pids:
        # ◄ chờ PID này thoát bằng phần thời gian CÒN LẠI (không để âm); hết giờ mà chưa thoát -> BusyError
        if not wait_for_exit(pid, max(deadline - time.monotonic(), 0)):
            raise BusyError(f"Phần mềm (pid {pid}) chưa thoát sau {timeout:.0f} giây")
    exe = ctx.exe_path                                   # ◄ tệp exe của phần mềm chính
    while exe.exists():                                  # ◄ không có tệp exe: không có gì để chờ
        try:
            with open(exe, "r+b"):                       # ◄ mở đọc+ghi, không ghi gì; tệp đang chạy thì bị từ chối
                return                                   # ◄ mở được = không tiến trình nào đang chạy tệp này
        except PermissionError:                          # ◄ đang chạy (hoặc đang bị giữ): chờ rồi thử lại
            if time.monotonic() >= deadline:
                # ◄ from None: bỏ PermissionError khỏi traceback cho gọn
                raise BusyError(f"{exe.name} vẫn đang chạy") from None
            time.sleep(0.5)                              # ◄ nửa giây thử lại một lần
        except OSError:                                  # ◄ lỗi loại khác (ví dụ tệp vừa biến mất): coi như đã đóng
            return
```

Hai giai đoạn, dùng chung một hạn chót (`--wait-timeout`, mặc định 180 giây):

1. **Chờ các PID** mà phần mềm chính đã truyền qua `--wait-pid` (`wait_for_exit()` ở `winapi.py`, tài liệu 16a).
2. **Thử mở tệp exe để ghi.** Giai đoạn này bắt những trường hợp không có PID nào để chờ: phần mềm đang chạy ở một
   phiên đăng nhập Windows khác, bản đời cũ mở `Updater.exe` mà không truyền `--wait-pid`, hay người quản trị gõ tay
   `rollback` trong lúc phần mềm còn mở.

**Vì sao phải tự thử.** Windows không cho GHI vào một tệp exe đang chạy nhưng cho ĐỔI TÊN nó. Cơ chế thay tệp của
`apply.py` lại dựa trên đổi tên, nên nếu không kiểm, Updater sẽ thay tệp "thành công" ngay bên dưới một phần mềm
đang chạy. Lệnh `open(exe, "r+b")` mượn đúng điều Windows cấm để hỏi "tệp này có đang chạy không" mà không sửa gì
trong tệp.

Điều cần biết:

- `PermissionError` không chỉ có nghĩa "đang chạy". Tệp exe mang thuộc tính chỉ-đọc, hay tài khoản không có quyền
  ghi vào thư mục cài đặt, cũng cho đúng lỗi này. Khi đó hàm chờ hết 180 giây rồi báo "vẫn đang chạy" (mã thoát 3
  với `apply` / `update`), lần nào cũng vậy.
- Phép kiểm chỉ đúng tại lúc kiểm. Sau nó còn bước băm lại gói và giải nén rồi mới tới lần đổi tên đầu tiên. Người
  dùng mở lại phần mềm trong khoảng đó thì phần mềm thấy còn gói chờ, tự giao việc cho một Updater thứ hai rồi
  thoát ngay (`apply_on_startup()`), nên khoảng hở này hiếm khi gây chuyện.
- Hàm được gọi khi ĐANG giữ khóa. Trong lúc nó chờ (tối đa 180 giây), mọi lượt `stage` đều nhận mã 3 và bỏ qua.

### Dòng 113–147 — `_cmd_apply()`: lệnh `apply` và `update`

```python
# ◄ args: kết quả phân tích tham số; app_args: phần sau dấu --; stage_first chỉ nhận theo tên (đứng sau dấu *)
def _cmd_apply(ctx: Context, args, app_args: List[str], *, stage_first: bool) -> int:
    """
    Lệnh `apply` (cài gói đang chờ) và `update` (stage_first=True: tải rồi cài ngay).

    Đã yêu cầu mở lại phần mềm (--relaunch / update) thì LUÔN mở lại, kể cả khi lỗi: người dùng
    không bao giờ bị bỏ lại với phần mềm đã tắt.
    """
    relaunch = args.relaunch or args.command in (None, "update")     # ◄ lệnh update luôn mở lại phần mềm
    relaunched = False                                   # ◄ cờ: đã có ai mở lại phần mềm chưa
    try:
        # Chờ tối đa 10 phút nếu một lượt tải ngầm đang chạy dở
        with updater_lock(ctx.config.app_name, wait_seconds=600):    # ◄ giữ khóa cả lượt; hết 600 giây -> BusyError
            if stage_first:
                staging.stage(ctx)                       # ◄ lệnh update: tải trước (có thể mất nhiều phút)
            _wait_until_closed(ctx, args.wait_pid, args.wait_timeout)    # ◄ chờ các PID thoát, rồi chờ tệp exe hết bị dùng
            # ◄ relaunch_args=None nghĩa là "không mở lại"; một danh sách (kể cả rỗng) nghĩa là "mở lại với các tham số này"
            result = applying.apply_staged(
                ctx, relaunch_args=app_args if relaunch else None,
                health_seconds=args.health_seconds)
            if result == "nothing":
                return EXIT_OK                           # ◄ chưa ai mở lại phần mềm: để finally lo
            # ◄ tới đây là "applied" hoặc "rolled_back": apply_staged() đã tự mở phần mềm (nếu được yêu cầu)
            relaunched = relaunch
            return EXIT_UPDATE if result == "applied" else EXIT_ROLLED_BACK      # ◄ 10 = đã cài; 5 = đã quay về bản cũ
    except BusyError as exc:                             # ◄ không lấy được khóa, hoặc phần mềm chưa tắt
        logger.warning("Chưa cập nhật được: %s", exc)
        return EXIT_BUSY
    except UpdateError as exc:                           # ◄ lỗi mạng, chữ ký, gói hỏng, cài lỗi (đã khôi phục)
        logger.error("Cập nhật thất bại: %s", exc)
        return EXIT_FAILED
    except Exception:  # pylint: disable=broad-except    # ◄ lưới cuối: mọi lỗi không lường trước
        logger.exception("Lỗi không mong đợi khi cập nhật")      # ◄ ghi kèm traceback vào log
        return EXIT_FAILED
    finally:                                             # ◄ chạy sau MỌI nhánh return ở trên, kể cả khi có lỗi
        # Đã hứa mở lại phần mềm thì luôn mở lại, kể cả khi cập nhật lỗi
        if relaunch and not relaunched:
            _relaunch_old(ctx, app_args)                 # ◄ mở bản đang có trên đĩa, kèm --skip-update
```

Phần mềm chính mở lệnh này trong ba tình huống (`src/main.py`, `src/services/update_service.py`):

| Tình huống ở phần mềm chính | Dòng lệnh | Mở lại? |
|---|---|---|
| Người dùng tắt phần mềm, có gói chờ (`App._install_update_on_exit()`) | `apply --wait-pid ...` | Không |
| Mở phần mềm mà đã có gói chờ (`apply_on_startup()`): giao việc rồi thoát ngay | `apply --wait-pid ... --relaunch -- <tham số>` | Có |
| Bản vá khẩn (`App.restart_for_update()`) | như dòng trên | Có |

Kết quả của khối `try` và ai là người mở lại phần mềm (khi có yêu cầu mở lại):

| Chuyện xảy ra | Mã thoát | Ai mở lại phần mềm |
|---|---|---|
| Không có gì để cài (`"nothing"`) | 0 | `_relaunch_old()` trong `finally` |
| Cài xong (`"applied"`) | 10 | `apply.launch_and_watch()` đã mở bản mới |
| Cài xong nhưng bản mới chết, đã quay về (`"rolled_back"`) | 5 | `apply.apply_staged()` đã mở lại bản cũ |
| Không lấy được khóa sau 600 giây, hoặc phần mềm chưa tắt (`BusyError`) | 3 | `_relaunch_old()` |
| Tải / kiểm / cài lỗi (`UpdateError`) | 4 | `_relaunch_old()` |
| Lỗi không lường trước (`Exception`) | 4 | `_relaunch_old()` |

**Vì sao viết như vậy.**

- *Biến `relaunched` và khối `finally`.* Lời hứa trong docstring ("đã yêu cầu mở lại thì LUÔN mở lại") được giữ
  bằng một chỗ duy nhất: `finally`. Nó chạy sau mọi `return`, kể cả các `return` nằm trong `except`. `relaunched`
  chỉ thành `True` ở dòng 133, tức khi `apply_staged()` đã tự mở phần mềm; mọi đường khác đều rơi vào
  `_relaunch_old()`. Người dùng vì thế không bị bỏ lại với một phần mềm đã tắt.
- *`return` nằm trong khối `with`.* Ra khỏi `with` bằng `return` hay bằng lỗi thì khóa vẫn được trả. Lúc `finally`
  chạy, khóa đã trả xong, nên phần mềm vừa mở lại gọi được `Updater.exe stage` mà không bị báo bận.
- *Thứ tự bên trong khóa* với lệnh `update`: tải trước, rồi mới chờ phần mềm tắt, rồi cài. Tải có thể lâu, không có
  lý do bắt người dùng đóng phần mềm trước khi tải xong.
- *Vì sao `--skip-update` khi mở lại bản cũ.* Gói chờ có thể vẫn còn (ví dụ cài lỗi lần 1, sẽ thử lại sau). Không
  có cờ này, phần mềm vừa mở sẽ thấy gói chờ, lại giao việc cho Updater rồi thoát: một vòng lặp không dứt.
- *`args.command in (None, "update")`.* Nhánh `None` chỉ là phòng xa: `main()` tự nối thêm `update` khi dòng lệnh
  không có tên lệnh, nên bình thường `args.command` không là `None` ở đây.

Giới hạn của lời hứa "luôn mở lại":

- `main()` thoát với mã 2 TRƯỚC khi vào hàm này nếu không đọc được `data/update_information.json`, hoặc nếu dòng
  lệnh sai. Khi đó không ai mở lại phần mềm, dù có `--relaunch`.
- Khóa được chờ tới 600 giây. Nếu một lượt `stage` đang tải gói lớn giữ khóa đúng lúc phần mềm giao việc cài khi
  khởi động, người dùng nhấp mở phần mềm mà không thấy gì cho tới khi tải xong (hoặc hết 10 phút, lúc đó nhánh
  `BusyError` mở lại bản cũ).

### Dòng 150–155 — `_relaunch_old()`: mở lại bản đang có

```python
def _relaunch_old(ctx: Context, app_args: List[str]) -> None:
    """Mở lại phần mềm (bản đang có) kèm cờ --skip-update để nó không cố cài lại ngay -> tránh vòng lặp."""
    try:
        # ◄ cờ --skip-update đứng trước các tham số gốc của phần mềm
        applying.launch_app(ctx, [SKIP_UPDATE_FLAG, *app_args])
    except OSError:                                      # ◄ không mở được thì chỉ còn cách ghi log
        logger.exception("Không mở lại được phần mềm")
```

Tên hàm nói "old" nhưng thực chất là "bản đang nằm trên đĩa": bản cũ khi cài lỗi, hoặc bản hiện có khi không có gì
để cài. Phía phần mềm, `run_app()` trong `src/main.py` gỡ cờ khỏi `sys.argv` ngay dòng đầu, để cờ không bị truyền
tiếp sang lần mở lại sau.

### Dòng 158–176 — `_cmd_rollback()`: lệnh `rollback`

```python
def _cmd_rollback(ctx: Context, args, app_args: List[str]) -> int:
    """Lệnh `rollback`: quay về phiên bản liền trước và không tự tải lại phiên bản vừa gỡ."""
    try:
        with updater_lock(ctx.config.app_name, wait_seconds=60):     # ◄ chờ khóa tối đa 60 giây
            _wait_until_closed(ctx, args.wait_pid, args.wait_timeout)    # ◄ phần mềm phải tắt hẳn trước khi trả tệp
            applying.recover_interrupted(ctx)            # ◄ xử lý lượt cài dở (nếu có) trước đã
            # ◄ đọc nhật ký của previous/ TRƯỚC khi rollback: rollback xong là thư mục này bị xóa
            previous = read_json(ctx.previous_dir / applying.JOURNAL, {}) or {}
            applying.rollback(ctx)                       # ◄ trả tệp của bản trước; không có previous/ -> UpdateError
            # Không tự tải lại đúng phiên bản vừa gỡ
            if previous.get("to_version"):
                staging.mark_bad(ctx, str(previous["to_version"]))   # ◄ phiên bản vừa gỡ được ghi vào bad_versions.json
            staging.clear_staged(ctx)                    # ◄ bỏ luôn gói đang chờ (nếu có)
        return EXIT_OK
    # ◄ BusyError là lớp con của UpdateError: ở lệnh này "đang bận" cũng cho mã 4, không phải 3
    except (UpdateError, OSError) as exc:
        logger.error("Không quay lại được: %s", exc)
        return EXIT_FAILED
    finally:
        if args.relaunch:                                # ◄ có --relaunch thì luôn mở lại, thành công hay thất bại cũng vậy
            _relaunch_old(ctx, app_args)
```

Lệnh dành cho người quản trị khi một bản mới đã cài xong nhưng dùng không ổn. Cách gọi ghi trong
`update_app/README.md`:

```powershell
cd $env:LOCALAPPDATA\Programs\DucQuan
.\Updater.exe rollback --relaunch
```

Thứ tự bên trong khóa và lý do:

1. Chờ phần mềm tắt hẳn (không có `--wait-pid` thì chỉ còn phép thử mở tệp exe). Phần mềm đang mở thì lệnh thất
   bại sau 180 giây.
2. `recover_interrupted()`: nếu còn một lượt cài dở thì xử lý trước, để `previous/` phản ánh đúng thực tế.
3. Đọc `to_version` trong `previous/journal.json`. Phải đọc lúc này, vì `rollback()` xóa `previous/` khi trả xong.
4. `rollback()` trả tệp.
5. Đánh dấu phiên bản vừa gỡ là lỗi và xóa gói chờ. Thiếu bước này, lượt `stage` kế tiếp sẽ tải lại đúng bản vừa
   gỡ và cài lại nó.

Hệ quả của bước 5: máy đó không bao giờ tự nhận lại phiên bản vừa gỡ. Muốn nó cập nhật tiếp thì phát hành một
phiên bản cao hơn, xóa tay `.updates/bad_versions.json`, hoặc chạy lại `Setup.exe`.

`rollback` chỉ lùi được MỘT đời, và chỉ khi còn `.updates/previous`. Thư mục này được thay mới sau mỗi lần cập
nhật thành công, và bị xóa sau một lần `rollback` cũng như sau mỗi lần chạy `Setup.exe`. Không còn nó thì
`apply.rollback()` ném `UpdateError` ("Không có bản sao phiên bản trước để quay lại") và lệnh trả mã 4.

### Dòng 179–190 — `_cmd_stage()`: lệnh `stage`

```python
def _cmd_stage(ctx: Context) -> int:
    """Lệnh `stage` (phần mềm chính gọi định kỳ): tải ngầm bản mới. Mã 10 = có gói chờ cài."""
    try:
        # Không chờ: nếu đang có trình cập nhật khác chạy thì lượt này bỏ qua
        with updater_lock(ctx.config.app_name, wait_seconds=0):      # ◄ wait_seconds=0: không chờ khóa
            applying.recover_interrupted(ctx)            # ◄ dọn lượt cài dở của lần trước, nếu có
            # ◄ stage() trả bản kê khai (có gói chờ) -> mã 10; trả None (không có gì mới) -> mã 0
            return EXIT_UPDATE if staging.stage(ctx) else EXIT_OK
    except BusyError:                                    # ◄ đang có Updater khác chạy
        return EXIT_BUSY                                 # ◄ mã 3: phần mềm chính coi là bình thường
    except (UpdateError, OSError) as exc:
        logger.error("Kiểm tra/tải bản mới thất bại: %s", exc)
        return EXIT_FAILED                               # ◄ mã 4: lỗi mạng, sai chữ ký, không ghi được tệp...
```

Đây là lệnh chạy nhiều nhất: mỗi máy, 1–5 phút sau khi mở phần mềm rồi 4 giờ một lần. Vì chạy ngầm trong lúc
người dùng đang làm việc, nó không chờ khóa: đang có Updater khác thì nhường (mã 3) và để lượt sau.

Việc tải, kiểm chữ ký và ghi `staged.json` nằm trọn trong `stage.stage()` (tài liệu 16b). Hàm này chỉ thêm ba thứ:
khóa, `recover_interrupted()` (cơ hội để một lượt cài dở được dọn ngay cả khi không còn gói chờ nào), và việc đổi
kết quả thành mã thoát.

Điều cần biết: khối `except` ở đây hẹp hơn `_cmd_apply()`, không có nhánh `except Exception`. Lỗi thuộc loại khác
`UpdateError` / `OSError` sẽ thoát ra khỏi `main()`: Python in traceback và kết thúc với mã 1; ở bản đóng gói không
console, PyInstaller báo lỗi chưa được bắt bằng một hộp thoại. Một ví dụ có thật về loại lỗi lọt lưới:
`http.client.BadStatusLine` (máy chủ trả lời không đúng giao thức HTTP) không phải là `OSError`, nên
`source.open_stream()` không đổi nó thành `UpdateError`.

### Dòng 193–204 — `_cmd_check()`: lệnh `check`

```python
def _cmd_check(ctx: Context) -> int:
    """Lệnh `check`: chỉ hỏi máy chủ có bản mới không, in bản kê khai (không tải)."""
    try:
        manifest = staging.check(ctx)                    # ◄ tải latest.json + chữ ký, kiểm chữ ký, so phiên bản
    except (UpdateError, OSError) as exc:
        print(f"Lỗi: {exc}")                             # ◄ print: chỉ thấy khi có console (chạy từ mã nguồn)
        return EXIT_FAILED
    if manifest is None:                                 # ◄ không có bản mới hơn, hoặc bản mới đã bị đánh dấu lỗi
        print(f"Đang dùng bản mới nhất: {ctx.config.current_version}")
        return EXIT_OK
    # ◄ ensure_ascii=False: giữ nguyên chữ tiếng Việt trong ghi chú phát hành; indent=2: xuống dòng cho dễ đọc
    print(json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2))
    return EXIT_UPDATE                                   # ◄ có bản mới: mã 10
```

Lệnh chỉ để xem bằng tay: không giữ khóa, không đụng tới `.updates` (ngoài tệp log), không tải gói. Lưu ý dòng
"Đang dùng bản mới nhất" cũng được in khi máy chủ CÓ bản mới hơn nhưng bản đó nằm trong `bad_versions.json` của
máy này, vì `stage.check()` trả `None` cho cả hai trường hợp.

### Dòng 207–220 — `_cmd_status()`: lệnh `status`

```python
def _cmd_status(ctx: Context) -> int:
    """Lệnh `status`: in trạng thái cập nhật trên máy này dạng JSON (dùng khi xử lý sự cố)."""
    # ◄ nhật ký của bản sao phiên bản trước; `or {}` phòng khi tệp chứa null
    previous = read_json(ctx.previous_dir / applying.JOURNAL, {}) or {}
    print(json.dumps({
        "install_dir": str(ctx.install_dir),             # ◄ thư mục đang được xét
        "app_name": ctx.config.app_name,
        "installed_version": ctx.config.current_version,     # ◄ phiên bản theo data/update_information.json
        "server": ctx.config.server,                     # ◄ nơi phát hành
        "signed": bool(ctx.config.public_key),           # ◄ có khóa công khai = có kiểm chữ ký
        "staged": staging.read_staged(ctx),              # ◄ nội dung staged.json, hoặc null
        "rollback_available_to": previous.get("from_version"),   # ◄ rollback sẽ đưa về bản nào (null = không có)
        "bad_versions": sorted(staging.bad_versions(ctx)),   # ◄ các phiên bản bị bỏ qua trên máy này
    }, ensure_ascii=False, indent=2))
    return EXIT_OK
```

Ví dụ kết quả, trên một máy đang chạy 1.0.0 và đã tải sẵn 1.0.1:

```json
{
  "install_dir": "C:\\Users\\an\\AppData\\Local\\Programs\\DucQuan",
  "app_name": "DucQuan",
  "installed_version": "1.0.0",
  "server": "\\\\fileserver\\releases",
  "signed": true,
  "staged": {"version": "1.0.1", "attempts": 0, "package_file": "DucQuan-1.0.1.zip"},
  "rollback_available_to": null,
  "bad_versions": []
}
```

(Mục `staged` thật có đủ các khóa của `staged.json`; ví dụ đã rút gọn.) Lệnh chỉ đọc (ngoài dòng log mà `main()`
ghi), không cần mạng, không giữ khóa. Bản đóng gói `Updater.exe` không có console nên không in ra được gì; khi xử
lý sự cố hãy chạy từ mã nguồn, như `update_app/README.md` hướng dẫn:

```powershell
cd update_app
python -m updater --install-dir "$env:LOCALAPPDATA\Programs\DucQuan" status
```

### Dòng 223–230 — `_force_utf8_output()`: in được tiếng Việt ra console

```python
def _force_utf8_output() -> None:
    """Console Windows mặc định cp1252/cp437: in tiếng Việt sẽ lỗi nếu không chuyển sang UTF-8."""
    for stream in (sys.stdout, sys.stderr):              # ◄ cả hai luồng ra chuẩn
        # ◄ stream là None khi không có console; hasattr: phòng khi luồng đã bị thay bằng đối tượng không có reconfigure
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                # ◄ errors="replace": ký tự không in được thành dấu ? thay vì làm chương trình dừng vì UnicodeEncodeError
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):                # ◄ luồng không cho đổi mã hóa: bỏ qua
                pass
```

Console Windows mặc định dùng bảng mã cũ (cp437, cp1252...) không chứa đủ chữ tiếng Việt. `reconfigure()` đổi cách
Python mã hóa chữ khi in ra, không đổi bảng mã của chính cửa sổ console. Hàm chỉ có ích khi chạy từ mã nguồn hoặc
khi đầu ra được chuyển hướng vào tệp; bản đóng gói không console không có màn hình nào để in ra.

### Dòng 233–259 — `main()`: điểm vào

```python
def main(argv: Optional[Sequence[str]] = None) -> int:
    """Điểm vào dòng lệnh; trả mã thoát (xem updater/errors.py)."""
    _force_utf8_output()
    # ◄ argv=None (chạy thật): lấy tham số của tiến trình, bỏ tên chương trình; kiểm thử có thể truyền danh sách riêng
    own_args, app_args = _split_app_args(sys.argv[1:] if argv is None else argv)
    parser = _build_parser()
    if not any(arg in COMMANDS for arg in own_args):     # ◄ không có tên lệnh nào trong phần của Updater
        own_args = [*own_args, "update"]      # Không có lệnh -> cập nhật ngay (tương thích bản cũ)
    args = parser.parse_args(own_args)                   # ◄ tham số sai: argparse in cách dùng rồi thoát với mã 2

    # ◄ --install-dir, hoặc thư mục chứa Updater.exe; resolve(): đổi thành đường dẫn tuyệt đối
    install_dir = (args.install_dir or default_install_dir()).resolve()
    _setup_logging(install_dir, args.verbose)            # ◄ dựng log TRƯỚC khi đọc cấu hình
    # ◄ dòng đầu của mỗi lần chạy: phiên bản Updater, tên lệnh, thư mục
    logger.info("Updater %s: %s (thư mục %s)", __version__, args.command, install_dir)
    try:
        ctx = load_context(install_dir)                  # ◄ đọc data/update_information.json, tính các đường dẫn .updates
    except ConfigError as exc:                           # ◄ thiếu tệp, sai JSON, thiếu trường bắt buộc
        logger.error("%s", exc)
        return EXIT_CONFIG                               # ◄ mã 2

    if args.command == "stage":
        return _cmd_stage(ctx)
    if args.command == "check":
        return _cmd_check(ctx)
    if args.command == "status":
        return _cmd_status(ctx)
    if args.command == "rollback":
        return _cmd_rollback(ctx, args, app_args)
    # ◄ còn lại là apply hoặc update; với update thì stage_first=True
    return _cmd_apply(ctx, args, app_args, stage_first=args.command == "update")
```

Trình tự cố định của mọi lần chạy: đổi đầu ra sang UTF-8 → tách phần tham số của phần mềm → thêm lệnh mặc định →
phân tích tham số → xác định thư mục cài đặt → dựng log → nạp cấu hình → chia việc.

- **Lệnh mặc định (dòng 238–239).** Phép kiểm là "có phần tử nào của `own_args` trùng tên lệnh không". Không có
  thì nối `update` vào CUỐI. Vì vậy `Updater.exe` trơn và `Updater.exe --verbose` đều thành lệnh `update`. Phép
  kiểm xét mọi phần tử, kể cả giá trị của một tùy chọn: với `--install-dir update` (thư mục tên đúng là `update`)
  mà không kèm tên lệnh, nó tưởng đã có lệnh; `args.command` thành `None`, `args` không có thuộc tính `relaunch`
  và dòng 120 ném `AttributeError`. Chỉ gặp khi gõ tay.
- **Thư mục cài đặt (dòng 242).** `default_install_dir()` ở `config.py` trả thư mục chứa `Updater.exe` khi chạy bản
  đóng gói, và thư mục hiện tại khi chạy từ mã nguồn. Phần mềm chính không truyền `--install-dir`; nó mở Updater
  ngay trong thư mục cài đặt.
- **Lỗi cấu hình (dòng 245–249).** `load_context()` ném `ConfigError` khi thiếu `data/update_information.json`, tệp
  không đọc được như JSON, thiếu mục `Update_app`, hoặc một trong bốn trường `server`, `app_name`,
  `current_version`, `exe_name` bị thiếu hay để rỗng. Hàm dừng ở đây với mã 2. Hệ quả đáng nhớ: mọi việc dọn dẹp
  (`recover_interrupted()`) và lời hứa mở lại phần mềm đều nằm trong các hàm `_cmd_*`, tức SAU điểm này. Cấu hình
  không đọc được thì Updater không tự chữa được gì.
- **Giá trị trả về** là mã thoát. `updater_entry.py` và `__main__.py` đưa nó vào `sys.exit()`.

Kiểm thử `test_cli_stage_apply_status` chạy thật `python -m updater --install-dir ... stage` (mong mã 10), `status`,
`apply --wait-pid 999999` (PID không tồn tại, mong mã 10) rồi `stage` lần nữa (mong mã 0).
`test_cli_missing_config_returns_config_error` chạy `stage` trên một thư mục trống và mong mã 2.

**Tóm tắt luồng chạy**
- `updater_entry.py` → `main()` → `_force_utf8_output()` → `_split_app_args()` → `_build_parser()` →
  `parse_args()` (đã tự nối `update` nếu thiếu tên lệnh).
- `_setup_logging()` → ghi dòng log đầu → `load_context()`; cấu hình lỗi thì trả mã 2.
- `stage`: `_cmd_stage()` → `updater_lock(wait_seconds=0)` → `apply.recover_interrupted()` → `stage.stage()` → mã
  10 hoặc 0.
- `apply` / `update`: `_cmd_apply()` → `updater_lock(wait_seconds=600)` → (`stage.stage()` nếu là `update`) →
  `_wait_until_closed()` → `apply.apply_staged()` → mã 0 / 10 / 5, lỗi thì 3 / 4 → `finally`: `_relaunch_old()` nếu
  đã hứa mở lại mà chưa ai mở.
- `rollback`: `_cmd_rollback()` → `updater_lock(wait_seconds=60)` → `_wait_until_closed()` →
  `apply.recover_interrupted()` → `apply.rollback()` → `stage.mark_bad()` → `stage.clear_staged()`.
- `check`, `status`: không giữ khóa, chỉ đọc rồi in.

**Lưu ý khi sửa tệp này**
- Tên lệnh, tên tùy chọn, mã thoát và hai chuỗi cờ (`--skip-update`, `--update-self-test`) là "giao diện" giữa hai
  chương trình không dùng chung mã. Phía bên kia là `src/services/update_service.py`: `run_stage()` hiểu mã 0 / 3 /
  10, `spawn_apply()` dựng `apply --wait-pid N --relaunch -- ...`. Đổi một phía là phải đổi phía kia, và nhớ rằng
  Updater đời cũ còn phải làm việc được với phần mềm đời mới trong đúng lượt cập nhật đó.
- Lệnh nào có thay tệp cũng phải chạy trong `updater_lock` và gọi `recover_interrupted()` trước khi làm việc của
  mình (trực tiếp, hoặc qua `apply_staged()`).
- Thêm lệnh mới thì sửa đủ ba nơi: `COMMANDS`, `_build_parser()` và chuỗi `if` cuối `main()`. Quên `COMMANDS` là
  `main()` tưởng không có lệnh và nối thêm `update` vào dòng lệnh.
- `_cmd_stage()` chạy ngầm trên mọi máy, 4 giờ một lần. Một loại lỗi lọt khỏi `except` của nó sẽ thành hộp thoại
  báo lỗi trước mặt người dùng. Nếu thêm việc vào đường đi của lệnh `stage`, hãy chắc lỗi của nó là `UpdateError`
  hoặc `OSError`, hoặc thêm nhánh `except Exception` như `_cmd_apply()` đã làm.

---

## `update_app/updater/install.py`

**Vai trò.** Mã nguồn của trình cài lần đầu `<app_name>-Setup.exe`. `update_app/setup_entry.py` chỉ gọi `main()` ở
đây; `build_exe.py` đóng gói nó thành một exe có console, kèm sẵn nơi tải và khóa công khai; `tools/publish.py` chép
exe đó ra nơi phát hành, cạnh `latest.json`. Tệp này không tự tải hay thay tệp. Nó dựng một `Context` đặc biệt rồi
gọi lại đúng `stage.stage()` và `apply.apply_staged()` của Updater (tài liệu 16b), nên lần cài đầu cũng được kiểm
chữ ký, chạy thử và tự khôi phục khi lỗi. Kiểm thử ở `update_app/tests/test_install.py` gọi thẳng `install()`,
`choose_source()` và `create_shortcut()`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–16 | Cách dùng `Setup.exe`, thứ tự chọn nơi tải |
| Import, `NOT_INSTALLED` | 17–35 | Phiên bản giả "chưa cài gì" |
| `bundled_config()` | 38–40 | Đọc cấu hình đóng sẵn trong exe |
| `choose_source()` | 43–49 | Chọn nơi tải theo thứ tự ưu tiên |
| `_require_closed()` | 52–61 | Từ chối cài khi phần mềm đang mở |
| `install()` | 64–87 | Tải, kiểm chữ ký, cài; lỗi thì trả máy về như cũ |
| `shortcut_folders()`, `create_shortcut()` | 90–105 | Tìm Start Menu / Desktop, tạo tệp `.lnk` |
| `_add_shortcuts()` | 108–114 | Tạo các lối tắt, lỗi thì chỉ báo |
| `_parse_args()` | 117–125 | Tùy chọn dòng lệnh |
| `_run()` | 128–143 | Trình tự của một lần cài |
| `main()` | 146–167 | Điểm vào: đổi lỗi thành thông báo và mã thoát |
| Khối `__main__` | 170–171 | Cho phép chạy từ mã nguồn |

### Dòng 1–16 — Docstring: cách dùng trình cài

```python
# ◄ docstring đầu tệp; argparse không dùng tới (phần trợ giúp của --help khai báo ở _parse_args)
"""
Cài phần mềm LẦN ĐẦU cho một máy, không cần quyền admin. Đây là mã nguồn của `<app_name>-Setup.exe`.

Máy người dùng không có Python nên tệp này được đóng gói thành exe (chạy build_exe.py, TARGET = "setup");
publish.py chép exe đó ra nơi phát hành, cạnh latest.json.

    DucQuan-Setup.exe                                          nhấp đúp là đủ
    DucQuan-Setup.exe --no-start --quiet                       cài hàng loạt (GPO logon script)
    DucQuan-Setup.exe --source \\\\fileserver\\releases\\DucQuan   chỉ rõ nơi tải

Nơi tải, dùng cái đầu tiên có: `--source` -> thư mục chứa exe này nếu ở đó có latest.json -> địa chỉ
đóng sẵn trong exe (<server>/<app_name> lúc đóng gói).

Việc tải, kiểm chữ ký, thay tệp, chạy thử và khôi phục khi lỗi dùng chung mã với Updater.exe
(stage.py, apply.py). Khóa công khai đóng sẵn trong exe nên lần cài đầu cũng kiểm được chữ ký.
"""
```

- Trong một chuỗi Python thường, `\\` là MỘT dấu gạch chéo ngược. Dòng 9 vì thế nói tới địa chỉ thật
  `\\fileserver\releases\DucQuan`.
- Tạo exe này: mở `update_app/build_exe.py`, đặt `TARGET = "setup"` (hoặc để `"all"`) ở đầu tệp rồi chạy tệp. Kết quả
  là `dist/<app_name>-Setup.exe` (xem `build_setup()` trong tệp đó). Gõ `python build_exe.py setup` vẫn chạy được;
  tham số dòng lệnh thắng `TARGET`.
  Mỗi lần phát hành, `copy_setup()` trong `tools/publish.py` chép exe này ra `<nơi phát hành>/<app_name>/`. Nó từ
  chối chép nếu `server`, `app_name`, `exe_name` hoặc `public_key` đóng sẵn trong exe đã khác cấu hình hiện tại.
- "GPO logon script" là script mà máy chủ miền Windows cho chạy mỗi khi người dùng đăng nhập; đó là cách cài cho
  hàng loạt máy mà không phải đi từng máy.

### Dòng 17–35 — Import và phiên bản "chưa cài gì"

```python
from __future__ import annotations

import argparse
import logging
import os                               # ◄ đọc biến môi trường LOCALAPPDATA
import sys
from dataclasses import replace         # ◄ replace(): tạo bản sao của một dataclass với vài trường được đổi
from pathlib import Path
from typing import List, Optional, Sequence

# ◄ ba module dùng chung với Updater.exe: cài (apply), đọc nơi phát hành (source), tải (stage)
from updater import apply as applying, source, stage as staging
from updater.config import Context, UpdateConfig, load_config
# ◄ bốn mã thoát và ba lớp lỗi dùng chung với Updater (errors.py, tài liệu 16a)
from updater.errors import EXIT_BUSY, EXIT_CONFIG, EXIT_FAILED, EXIT_OK, BusyError, ConfigError, UpdateError
from updater.fsutil import remove_tree
from updater.manifest import Manifest
# ◄ cùng một khóa với Updater.exe: trình cài và trình cập nhật không bao giờ chạy chồng lên nhau
from updater.winapi import updater_lock

# Nhỏ hơn mọi phiên bản thật: cài lại đúng bản đang có vẫn được (sửa bản cài bị hỏng/thiếu tệp)
# ◄ theo PEP 440, "0.dev0" là bản đang phát triển của phiên bản 0: đứng trước cả "0a1" và "0"
NOT_INSTALLED = "0.dev0"
```

`stage.stage()` chỉ tải khi bản trên nơi phát hành CAO HƠN bản đang cài, và `apply.apply_staged()` chỉ cài với cùng
điều kiện đó. Trình cài muốn "bản nào cũng tải, bản nào cũng cài", kể cả khi máy đang có đúng phiên bản ấy (cài lại
để sửa một bản cài hỏng hay thiếu tệp). Cách làm: giả như máy đang ở phiên bản thấp nhất có thể viết ra được.

Cấu hình đóng sẵn trong exe ghi `current_version` là `"0"` (`build_exe.py` đặt vậy chỉ để tệp đủ trường bắt buộc);
`install()` luôn thay nó bằng `NOT_INSTALLED` trước khi dùng.

### Dòng 38–49 — `bundled_config()` và `choose_source()`

```python
def bundled_config() -> UpdateConfig:
    """Cấu hình đóng sẵn trong exe. Chạy từ mã nguồn thì đọc data/update_information.json của dự án."""
    # ◄ sys._MEIPASS: thư mục tạm nơi exe PyInstaller bung các tệp đóng kèm ra mỗi lần chạy (chỉ bản đóng gói mới có)
    # ◄ chạy từ mã nguồn thì không có thuộc tính đó: parents[2] lùi từ updater/install.py lên thư mục gốc dự án
    return load_config(Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2])))


def choose_source(explicit: str, exe_dir: Path, config: UpdateConfig) -> str:
    """Thư mục/URL chứa latest.json (thứ tự ưu tiên: xem docstring đầu tệp)."""
    if explicit:                                         # ◄ 1) người chạy chỉ rõ bằng --source
        return explicit
    if (exe_dir / "latest.json").is_file():              # ◄ 2) Setup.exe nằm cạnh latest.json (chạy ngay tại nơi phát hành)
        return str(exe_dir)
    return source.join(config.server, config.app_name)   # ◄ 3) địa chỉ đóng sẵn: <server>/<app_name>
```

**`bundled_config()`.** `load_config(thư mục)` đọc `<thư mục>/data/update_information.json`. Ở bản đóng gói, tệp đó
nằm trong thư mục tạm `_MEIPASS` vì `build_exe.py` truyền cho PyInstaller `--add-data "<tệp cấu hình>;data"`. Tệp
chỉ có năm trường: `server`, `app_name`, `exe_name`, `current_version` (luôn là `"0"`) và `public_key`. Chạy từ mã
nguồn thì hàm đọc `data/update_information.json` của chính dự án. Tệp ấy được phép để trống `public_key` (lúc phát
hành `publish.py` tự điền khóa vào gói); khi trống, bước kiểm chữ ký từ chối cài (`verify_manifest()` ở
`manifest.py`) trừ khi cấu hình có `"allow_unsigned": true`.

**`choose_source()`.** Thứ tự ưu tiên và lý do:

| Ưu tiên | Nơi tải | Dùng khi |
|---|---|---|
| 1 | Giá trị của `--source` | Người quản trị muốn chỉ định (thử nghiệm, máy chủ dự phòng) |
| 2 | Thư mục chứa `Setup.exe`, nếu ở đó có `latest.json` | Nhấp đúp `Setup.exe` ngay trên thư mục phát hành, hoặc chép cả thư mục phát hành vào USB cho máy không có mạng |
| 3 | `<server>/<app_name>` đóng sẵn trong exe | `Setup.exe` bị chép riêng đi nơi khác (Desktop, thư điện tử...) |

Đổi nơi tải không làm yếu việc kiểm tra. Tệp lấy từ đâu thì `latest.json` vẫn phải có chữ ký đúng với khóa công
khai đóng sẵn trong exe, gói vẫn phải khớp SHA-256 ghi trong bản kê khai đã ký, và bản kê khai phải mang đúng
`app_name`. Điều duy nhất không ai kiểm là chính `Setup.exe`: người có quyền ghi vào thư mục phát hành thay được
tệp này, nên quyền ghi ở đó phải được giới hạn.

Kiểm thử `test_source_priority` kiểm đủ ba mức ưu tiên.

### Dòng 52–61 — `_require_closed()`: phần mềm phải đang tắt

```python
def _require_closed(exe: Path) -> None:
    """Windows cho đổi tên exe đang chạy, nên phải tự kiểm tra bằng cách mở để ghi."""
    try:
        with open(exe, "r+b"):                           # ◄ mở đọc+ghi mà không ghi gì: chỉ để hỏi Windows
            pass                                         # ◄ mở được = không tiến trình nào đang chạy tệp này
    except FileNotFoundError:                            # ◄ chưa có tệp exe (máy chưa cài): không có gì phải đóng
        pass
    except OSError as exc:                               # ◄ mọi lỗi mở tệp khác đều bị coi là "đang chạy"
        raise BusyError(f"{exe.name} đang chạy. Hãy đóng hẳn phần mềm (chuột phải biểu tượng ở khay hệ "
                        "thống, chọn 'Đóng chương trình') rồi chạy lại trình cài đặt.") from exc
```

Cùng mẹo với `_wait_until_closed()` ở `cli.py`: Windows cho ĐỔI TÊN một exe đang chạy nhưng không cho mở nó để ghi.
Khác ở hai điểm: hàm này không chờ (người dùng đang ngồi trước màn hình, báo ngay để họ tự đóng), và thông báo chỉ
luôn cách đóng. Phần mềm chính mặc định thu xuống khay hệ thống khi bấm nút X (`CLOSE_BUTTON_ACTION = "tray"` trong
`src/utils/constants.py`), nên "đóng cửa sổ" chưa phải là tắt.

Điều cần biết: tệp exe mang thuộc tính chỉ-đọc, hoặc tài khoản không có quyền ghi vào thư mục cài đặt, cũng rơi
vào nhánh `except OSError` và nhận thông báo "đang chạy" dù phần mềm đã tắt.

Kiểm thử: `test_running_app_is_reported_and_untouched`.

### Dòng 64–87 — `install()`: tải, kiểm, cài

```python
def install(config: UpdateConfig, install_dir: Path, release_dir: str) -> Manifest:
    """
    Tải bản mới nhất từ `release_dir`, kiểm chữ ký rồi cài vào `install_dir`. Cài đè lên bản đang có cũng
    được: lỗi giữa chừng thì tệp cũ được trả lại. Ném UpdateError/OSError nếu không cài được.
    """
    # ◄ Context riêng cho lần cài: giả như đang ở phiên bản thấp nhất, và lấy tệp từ release_dir
    ctx = Context(install_dir=install_dir, config=replace(config, current_version=NOT_INSTALLED),
                  release_dir=release_dir)
    with updater_lock(config.app_name, wait_seconds=60):     # ◄ cùng tên khóa với Updater.exe; chờ tối đa 60 giây
        # ◄ True = thư mục cài đặt chưa tồn tại, tức chính lần cài này sẽ tạo ra nó
        fresh = not install_dir.exists()    # Xét khi đã giữ khóa: không xóa nhầm thư mục của lần cài khác
        try:
            _require_closed(ctx.exe_path)                # ◄ phần mềm đang mở -> BusyError, chưa đụng tệp nào
            applying.recover_interrupted(ctx)            # ◄ còn lượt cập nhật dở: hoàn tất hoặc khôi phục
            # Người dùng chủ động cài lại: thử cả phiên bản từng bị đánh dấu lỗi trên máy này
            ctx.bad_versions_file.unlink(missing_ok=True)    # ◄ missing_ok=True: không có tệp thì thôi
            manifest = staging.stage(ctx)                # ◄ tải latest.json, kiểm chữ ký, tải gói
            # ◄ stage() trả None, hoặc apply_staged() không trả "applied": coi như nơi phát hành không có bản nào cài được
            if manifest is None or applying.apply_staged(ctx) != "applied":
                raise UpdateError("Nơi phát hành không có bản nào cài được")
            # Không giữ bản sao để rollback: "bản trước" của lần cài đầu là thư mục trống
            remove_tree(ctx.previous_dir)                # ◄ xóa .updates/previous
            return manifest
        except BaseException:                            # ◄ BaseException: bắt cả Ctrl+C (KeyboardInterrupt)
            if fresh:
                remove_tree(install_dir)    # Thư mục do chính lần cài này tạo ra
            raise                                        # ◄ ném lại nguyên lỗi để main() báo
```

**Một `Context` nói khác sự thật ở hai chỗ.** Nhờ vậy `stage.py` và `apply.py` không cần biết mình đang phục vụ
trình cài:

- `current_version = "0.dev0"`: mọi phiên bản trên nơi phát hành đều "mới hơn", nên luôn được tải và cài.
- `release_dir`: `stage.remote_root()` trả giá trị này thay cho `<server>/<app_name>` (xem `choose_source()`).

Từng bước, trên hai loại máy:

| Bước | Máy chưa có gì | Cài đè lên bản đang có |
|---|---|---|
| `_require_closed()` | Không có tệp exe: qua | Phần mềm đang mở: dừng, chưa đụng gì |
| `recover_interrupted()` | Không có nhật ký: không làm gì | Lượt cập nhật dở (nếu có) được hoàn tất hoặc khôi phục |
| Xóa `bad_versions.json` | Không có tệp: bỏ qua | Danh sách "phiên bản lỗi" của máy bị xóa |
| `stage.stage()` | Kiểm chữ ký xong mới tạo thư mục cài đặt và `.updates`, rồi tải gói | Tải gói vào `.updates/packages` |
| `apply.apply_staged()` | Mọi tệp đều là tệp "thêm mới" | Tệp trùng tên được cất vào `.updates/backup`, tệp mới vào chỗ; tệp không có trong gói thì giữ nguyên |
| Chạy thử (khi bản kê khai bật `self_test`) | Hỏng: gỡ các tệp vừa thêm | Hỏng: trả lại các tệp cũ |
| Xóa `.updates/previous` | Xóa | Xóa |
| Có lỗi ở bất kỳ bước nào | Xóa cả thư mục cài đặt vừa tạo | Các tệp của phần mềm được trả về như trước khi chạy |

**Vì sao viết như vậy.**

- *`fresh` được tính SAU khi có khóa.* Hai `Setup.exe` chạy cùng lúc: cái thứ hai đứng chờ khóa. Tới lượt nó thì
  thư mục đã do cái thứ nhất tạo, `fresh` là `False`, nên nếu nó lỗi nó không xóa mất bản cài của cái thứ nhất.
- *`except BaseException`.* `Exception` không bao gồm `KeyboardInterrupt`. Người dùng bấm Ctrl+C giữa lúc tải thì
  thư mục dở vẫn được dọn. `raise` trần ở dòng 87 ném lại đúng lỗi đó, hàm không nuốt lỗi nào.
- *Xóa `bad_versions.json`.* Tệp này do Updater ghi khi một phiên bản không chạy được trên máy. Người dùng tự tay
  chạy trình cài nghĩa là họ muốn thử lại, kể cả phiên bản ấy.
- *Xóa `.updates/previous`.* Sau lần cài đầu, "phiên bản trước" là một thư mục trống. Giữ bản sao đó lại thì lệnh
  `Updater.exe rollback` sẽ "quay về" bằng cách gỡ sạch phần mềm vừa cài.
- *Dòng 79.* `apply_staged(ctx)` được gọi không kèm `relaunch_args`, nên nó chỉ có thể trả `"nothing"` hoặc
  `"applied"`, và không có bước mở phần mềm lên theo dõi 20 giây như ở lệnh `apply --relaunch`.

Điều cần biết:

- **Trình cài không hỏi "máy này đã cài chưa".** Mỗi lần chạy là một lần tải cả gói và cài lại toàn bộ, đồng thời
  xóa danh sách phiên bản lỗi và bản sao dùng cho `rollback`. Đặt nguyên lệnh `Setup.exe --no-start --quiet` vào
  script đăng nhập thì việc đó lặp lại ở MỖI lần đăng nhập. Script nên tự kiểm trước (ví dụ: tệp exe của phần mềm
  đã có thì không gọi nữa); từ đó trở đi việc lên phiên bản là của Updater.
- Đóng cửa sổ console bằng nút X thì Windows kết thúc tiến trình ngay, khối `except` không chạy và thư mục cài dở
  còn lại. Lần chạy sau vẫn xử lý được: thư mục đã tồn tại nên `fresh` là `False`, và `recover_interrupted()` dọn
  phần dở dang.
- Sau khi cài đè, `Updater.exe rollback` báo "Không có bản sao phiên bản trước để quay lại" cho tới khi máy nhận
  một bản cập nhật tự động.

Kiểm thử: `test_installs_on_a_clean_machine`, `test_reinstall_repairs_same_version_even_if_marked_bad`,
`test_wrong_signature_installs_nothing` (sai chữ ký: thư mục cài đặt còn chưa được tạo),
`test_broken_build_leaves_machine_as_before`, `test_empty_release_folder_is_reported`,
`test_install_over_http_from_update_server`.

### Dòng 90–105 — `shortcut_folders()` và `create_shortcut()`: lối tắt

```python
def shortcut_folders(desktop: bool) -> List[Path]:
    """Start Menu, và Desktop nếu `desktop` (đúng cả khi Desktop được chuyển sang OneDrive)."""
    # ◄ thư viện pywin32. Import TRONG hàm: thiếu thư viện thì chỉ hỏng việc tạo lối tắt, không hỏng cả trình cài
    from win32com.shell import shell  # pylint: disable=import-outside-toplevel,import-error
    # ◄ FOLDERID_Programs: mục Programs trong Start Menu của người dùng; FOLDERID_Desktop: màn hình Desktop
    folders = [shell.FOLDERID_Programs] + ([shell.FOLDERID_Desktop] if desktop else [])
    # ◄ hỏi Windows đường dẫn thật của từng thư mục (0: không cờ nào; None: của người dùng đang chạy)
    return [Path(shell.SHGetKnownFolderPath(folder, 0, None)) for folder in folders]


def create_shortcut(link: Path, target: Path) -> None:
    """Tạo lối tắt .lnk trỏ tới `target` (nhận đường dẫn có dấu tiếng Việt)."""
    import pythoncom  # pylint: disable=import-outside-toplevel,import-error
    from win32com.shell import shell  # pylint: disable=import-outside-toplevel,import-error
    # ◄ tạo một đối tượng "lối tắt" của Windows ngay trong tiến trình này và lấy giao diện IShellLink của nó
    item = pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER,
                                      shell.IID_IShellLink)
    item.SetPath(str(target))                            # ◄ lối tắt trỏ tới tệp exe
    item.SetWorkingDirectory(str(target.parent))         # ◄ ô "Start in": thư mục cài đặt
    # ◄ xin giao diện IPersistFile của cùng đối tượng đó rồi ghi ra tệp .lnk
    item.QueryInterface(pythoncom.IID_IPersistFile).Save(str(link), 0)
```

- **Vì sao phải hỏi Windows đường dẫn.** Desktop không phải lúc nào cũng là `C:\Users\<tên>\Desktop`. Khi OneDrive
  được bật tính năng sao lưu thư mục, Desktop nằm trong thư mục OneDrive. `SHGetKnownFolderPath()` trả vị trí thật.
  Cả hai thư mục đều thuộc riêng người dùng đang chạy, nên không cần quyền admin.
- **COM là gì.** Đó là cách Windows cho chương trình dùng các "đối tượng" của hệ điều hành qua những giao diện có
  tên. Lối tắt là một đối tượng `ShellLink`. `IShellLink` là giao diện để đặt đích và thư mục làm việc;
  `IPersistFile` là giao diện để lưu nó thành tệp. `CLSCTX_INPROC_SERVER` nghĩa là tạo đối tượng ngay trong tiến
  trình của trình cài, không cần chương trình trung gian.
- Lối tắt không đặt biểu tượng riêng, nên Explorer hiện biểu tượng của chính tệp exe.

Kiểm thử `test_shortcut_with_vietnamese_path` tạo lối tắt tới một đường dẫn có dấu rồi đọc ngược lại. Kiểm thử này
tự bỏ qua (`pytest.importorskip`) khi máy chưa cài pywin32, nên một lượt kiểm thử "xanh" chưa chắc đã chạy nó.

### Dòng 108–114 — `_add_shortcuts()`: lỗi lối tắt không làm hỏng lần cài

```python
def _add_shortcuts(app_name: str, exe: Path, desktop: bool) -> None:
    """Lỗi tạo lối tắt không làm hỏng việc cài: chỉ báo để người dùng tự tạo."""
    try:
        for folder in shortcut_folders(desktop):
            create_shortcut(folder / f"{app_name}.lnk", exe)     # ◄ tên lối tắt = tên phần mềm
    # ◄ bắt mọi lỗi, kể cả ImportError khi exe không được đóng kèm pywin32
    except Exception as exc:  # pylint: disable=broad-except
        print(f"Không tạo được lối tắt ({exc}). Mở phần mềm tại: {exe}")
```

Tới đây phần mềm đã cài xong, nên hàm chỉ in một dòng báo và chỉ chỗ đặt tệp exe để người dùng tự mở.

Điều cần biết: vì hai lệnh `import` của pywin32 nằm trong hàm và mọi lỗi đều bị bắt ở đây, một `Setup.exe` được
đóng gói từ môi trường THIẾU pywin32 vẫn được tạo ra bình thường (PyInstaller không coi một module không tìm thấy
là lỗi) và vẫn cài được. Nó chỉ không bao giờ tạo được lối tắt, và in "Không tạo được lối tắt (No module named
...)". Chạy với `--quiet` trong script thì không ai thấy dòng đó. `update_app/requirements.txt` có ghi `pywin32`;
sau khi đóng gói nên chạy thử `Setup.exe` một lần trên máy thật và nhìn Start Menu.

### Dòng 117–125 — `_parse_args()`: tùy chọn dòng lệnh

```python
def _parse_args(argv: Optional[Sequence[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Cài đặt phần mềm cho máy này (không cần quyền admin)")
    parser.add_argument("--source", default="", help="Thư mục hoặc URL chứa latest.json")
    # ◄ r"...": chuỗi thô, dấu \ được giữ nguyên. %% là cách viết MỘT dấu % (argparse đưa chuỗi help qua phép định dạng %)
    parser.add_argument("--install-dir", type=Path, help=r"Mặc định: %%LOCALAPPDATA%%\Programs\<tên phần mềm>")
    parser.add_argument("--no-desktop-shortcut", action="store_true", help="Không tạo biểu tượng ngoài Desktop")
    parser.add_argument("--no-shortcuts", action="store_true", help="Không tạo biểu tượng nào")
    parser.add_argument("--no-start", action="store_true", help="Cài xong không mở phần mềm")
    parser.add_argument("--quiet", action="store_true", help="Lỗi thì thoát luôn, không chờ nhấn Enter")
    return parser.parse_args(argv)                       # ◄ argv=None: argparse tự lấy tham số của tiến trình
```

| Tùy chọn | Tác dụng |
|---|---|
| `--source <thư mục hoặc URL>` | Nơi chứa `latest.json`, thắng mọi lựa chọn khác |
| `--install-dir <thư mục>` | Cài vào nơi khác thay cho `%LOCALAPPDATA%\Programs\<app_name>` |
| `--no-desktop-shortcut` | Chỉ tạo lối tắt ở Start Menu |
| `--no-shortcuts` | Không tạo lối tắt nào |
| `--no-start` | Cài xong không mở phần mềm |
| `--quiet` | Lỗi thì thoát ngay, không chờ nhấn Enter |

Hàm không có docstring. Viết `%LOCALAPPDATA%` với một dấu `%` thì lệnh `--help` sẽ lỗi, vì `argparse` hiểu `%L` là
một mã định dạng. Tham số sai thì `argparse` in cách dùng và thoát với mã 2.

### Dòng 128–143 — `_run()`: trình tự của một lần cài

```python
def _run(args: argparse.Namespace) -> int:
    config = bundled_config()                            # ◄ nơi tải, tên phần mềm, khóa công khai đóng sẵn
    # ◄ thư mục chứa Setup.exe (bản đóng gói: sys.frozen là True), hoặc thư mục chứa tệp .py này (chạy từ mã nguồn)
    exe_dir = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    release_dir = choose_source(args.source, exe_dir, config)    # ◄ --source > cạnh exe > địa chỉ đóng sẵn
    # ◄ mặc định %LOCALAPPDATA%\Programs\<app_name>: nằm trong hồ sơ của người dùng, không cần quyền admin
    install_dir = args.install_dir or Path(os.environ["LOCALAPPDATA"], "Programs", config.app_name)
    install_dir = install_dir.resolve()                  # ◄ đổi thành đường dẫn tuyệt đối
    print(f"Nơi tải : {release_dir}\nCài vào : {install_dir}\nĐang tải và cài {config.app_name}, vui lòng chờ...")

    manifest = install(config, install_dir, release_dir)     # ◄ lỗi thì ném ra cho main() báo
    # ◄ đọc lại cấu hình VỪA ĐƯỢC CÀI (do gói mang tới): tên exe và phiên bản thật lấy từ đây
    installed = Context(install_dir=install_dir, config=load_config(install_dir))
    print(f"Đã cài {manifest.app_name} {manifest.version}.")
    if not args.no_shortcuts:
        # ◄ lối tắt ở Start Menu, thêm Desktop trừ khi có --no-desktop-shortcut
        _add_shortcuts(config.app_name, installed.exe_path, not args.no_desktop_shortcut)
    if not args.no_start:
        applying.launch_app(installed, [])               # ◄ mở phần mềm, không kèm tham số
    return EXIT_OK
```

Một lần cài thành công in ra:

```text
Nơi tải : \\fileserver\releases\DucQuan
Cài vào : C:\Users\an\AppData\Local\Programs\DucQuan
Đang tải và cài DucQuan, vui lòng chờ...
Đã cài DucQuan 1.0.1.
```

Trong lúc tải không có thanh tiến độ: màn hình đứng ở dòng thứ ba cho tới khi xong.

Điều cần biết:

- `os.environ["LOCALAPPDATA"]` ném `KeyError` nếu môi trường chạy không có biến này (hiếm, ví dụ một dịch vụ chạy
  với môi trường rút gọn). `main()` không bắt `KeyError`: Python in traceback và thoát với mã 1. Truyền
  `--install-dir` thì tránh được, vì vế sau của `or` không được tính.
- Dòng 142 chạy SAU khi đã cài xong. Nếu không mở được phần mềm (`OSError`), `main()` vẫn in "KHÔNG CÀI ĐƯỢC" và
  trả mã 4, dù phần mềm đã nằm đủ trên đĩa. Tương tự, cấu hình trong gói mà hỏng thì dòng 137 cho mã 2 sau khi tệp
  đã được cài.
- Hàm không có docstring.

### Dòng 146–167 — `main()`: thông báo lỗi và mã thoát

```python
def main(argv: Optional[Sequence[str]] = None) -> int:
    """Điểm vào của Setup.exe; trả mã thoát như Updater (xem updater/errors.py)."""
    # ◄ in được tiếng Việt ra console Windows (cùng việc với _force_utf8_output() ở cli.py)
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    # ◄ log của stage.py / apply.py: chỉ mức WARNING trở lên, in ra console, không ghi tệp
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    args = _parse_args(argv)                             # ◄ tham số sai: argparse tự thoát với mã 2
    try:
        return _run(args)                                # ◄ thành công: trả 0 ngay tại đây
    except BusyError as exc:                             # ◄ phải đứng TRƯỚC UpdateError (lớp cha của nó)
        code, message = EXIT_BUSY, str(exc)              # ◄ mã 3
    except ConfigError as exc:                           # ◄ cũng là lớp con của UpdateError
        code, message = EXIT_CONFIG, str(exc)            # ◄ mã 2
    except (UpdateError, OSError) as exc:                # ◄ còn lại: mạng, chữ ký, gói hỏng, lỗi đĩa
        code, message = EXIT_FAILED, str(exc)            # ◄ mã 4
    print(f"\nKHÔNG CÀI ĐƯỢC: {message}")
    # ◄ giữ cửa sổ console lại cho người nhấp đúp kịp đọc lỗi; bỏ qua khi có --quiet hoặc đầu vào không phải bàn phím
    if not args.quiet and sys.stdin is not None and sys.stdin.isatty():
        try:
            input("Nhấn Enter để đóng...")
        except EOFError:                                 # ◄ không đọc được gì từ đầu vào: thoát luôn
            pass        # stdin là NUL (chạy từ GPO...): Windows vẫn coi là bàn phím
    return code
```

| Mã thoát | Khi nào |
|---|---|
| 0 | Cài xong (không tạo được lối tắt vẫn là 0) |
| 3 | Phần mềm đang mở, hoặc một Updater / trình cài khác giữ khóa quá 60 giây |
| 2 | Cấu hình đóng sẵn trong exe thiếu hoặc sai; tham số dòng lệnh sai |
| 4 | Không tải được, sai chữ ký, gói hỏng, bản mới không qua chạy thử, lỗi đĩa |
| 1 | Lỗi không lường trước: Python in traceback rồi thoát, không qua bước chờ Enter |

**Vì sao viết như vậy.**

- *Thứ tự các `except`.* Python lấy nhánh ĐẦU TIÊN khớp. `BusyError` và `ConfigError` đều là lớp con của
  `UpdateError`; đặt nhánh `UpdateError` lên trên thì mọi lỗi đều thành mã 4.
- *Chờ Enter chỉ khi lỗi.* Nhấp đúp một exe có console thì cửa sổ đóng ngay khi chương trình kết thúc. Thành công
  thì không cần giữ lại (phần mềm tự mở); lỗi thì phải giữ để người dùng kịp đọc.
- *`isatty()` rồi vẫn bắt `EOFError`.* Script triển khai thường nối đầu vào vào thiết bị rỗng `NUL`. Windows vẫn
  báo đó là "bàn phím" (`isatty()` trả `True`), nhưng `input()` không đọc được gì và ném `EOFError`.
- *Không có tệp log.* Khác `Updater.exe`, trình cài không ghi `updater.log`: thứ duy nhất nó để lại là chữ trên
  console và mã thoát. Khi triển khai hàng loạt, muốn có dấu vết thì chuyển hướng đầu ra trong script:

```text
DucQuan-Setup.exe --no-start --quiet > "%TEMP%\DucQuan-Setup.log" 2>&1
```

Tệp thu được ở dạng UTF-8, vì dòng 148–150 đã đổi cả hai luồng ra sang UTF-8.

### Dòng 170–171 — Khối `__main__`

```python
if __name__ == "__main__":
    sys.exit(main())                                     # ◄ mã thoát của tiến trình = giá trị main() trả về
```

Bản đóng gói đi qua `update_app/setup_entry.py`. Khối này để chạy thử từ mã nguồn, đứng trong `update_app`:
`python -m updater.install --source <thư mục phát hành> --install-dir <thư mục thử> --no-shortcuts --no-start`.
Muốn lượt chạy thử đó cài được thì `data/update_information.json` của dự án phải có `public_key` (xem
`bundled_config()`).

**Tóm tắt luồng chạy**
- `setup_entry.py` → `main()` → đổi console sang UTF-8 → `logging.basicConfig()` → `_parse_args()` → `_run()`.
- `_run()` → `bundled_config()` → `choose_source()` → tính thư mục cài đặt → in ba dòng thông tin → `install()`.
- `install()` → dựng `Context` (phiên bản `0.dev0`, `release_dir`) → `updater_lock(wait_seconds=60)` →
  `_require_closed()` → `apply.recover_interrupted()` → xóa `bad_versions.json` → `stage.stage()` →
  `apply.apply_staged()` → xóa `.updates/previous`.
- Lỗi trong `install()`: máy trống thì xóa thư mục vừa tạo, rồi ném lại → `main()` in "KHÔNG CÀI ĐƯỢC", chờ Enter
  (trừ khi có `--quiet`), trả mã 3 / 2 / 4.
- Thành công: `load_config(thư mục cài đặt)` → `_add_shortcuts()` → `apply.launch_app()` → trả mã 0.

**Lưu ý khi sửa tệp này**
- Việc tải, kiểm và thay tệp phải tiếp tục đi qua `stage.stage()` và `apply.apply_staged()`. Viết một đường tắt
  "chép tệp cho nhanh" ở đây là mất kiểm chữ ký, mất nhật ký và mất khả năng tự khôi phục. Hai hàm đó chỉ làm việc
  khi bản phát hành CAO HƠN `current_version`, nên `NOT_INSTALLED` phải nhỏ hơn mọi phiên bản sẽ phát hành (phép so
  do `packaging.version` làm theo PEP 440).
- Thêm trường vào cấu hình đóng sẵn thì sửa cả `build_setup()` trong `build_exe.py` và `SETUP_FIELDS` trong
  `tools/publish.py` (danh sách các trường mà `copy_setup()` đòi phải khớp với cấu hình đang phát hành).
- Thư viện chỉ dùng ở tệp này (như pywin32) mà import trong hàm và bọc `except Exception` thì thiếu nó sẽ không ai
  báo. Thêm thư viện kiểu đó thì ghi vào `requirements.txt` và thử bằng exe thật, không chỉ bằng kiểm thử.
- Tên tùy chọn và mã thoát là giao diện với script triển khai của người quản trị: đổi là phải báo họ.

---

## `update_app/tools/audit.py`

**Vai trò.** Công cụ chạy trên MÁY PHÁT HÀNH, không đi kèm phần mềm. `tools/publish.py` gọi `audit_build()` ngay đầu
hàm `publish()`, trước khi đọc khóa ký và trước khi ghi bất cứ thứ gì ra nơi phát hành: có LỖI thì dừng phát hành,
có CẢNH BÁO thì in ra rồi đi tiếp. `update_app/run_audit.py` chạy tệp này như một chương trình riêng
(`python tools/audit.py <thư mục build>`) cho lúc muốn soi bản build mà chưa phát hành. Lý do tồn tại: gói cập nhật
được chép tới mọi máy, nên mật khẩu hay khóa nào lọt vào thư mục build đều coi như đã lộ. Kiểm thử nằm ở
`update_app/tests/test_audit.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–10 | Mục đích, hai nơi được soi, cách chạy riêng |
| Import | 11–18 | Chỉ thư viện chuẩn (PyInstaller được import muộn, trong `_exe_entries()`) |
| `FORBIDDEN_NAMES`, `ALLOWED_NAMES` | 20–34 | Tên tệp bị cấm và ngoại lệ |
| `PEM_LABEL`, `SECRET_KEYS`, `EMBEDDED_*` | 35–47 | Mẫu nhãn PEM, tên khóa JSON bí mật, module nhúng có chủ đích |
| `_only_public_certificates()` | 50–55 | Tệp PEM chỉ gồm chứng chỉ công khai? |
| `_is_forbidden()` | 58–64 | Tên tệp có thuộc danh sách cấm không |
| `_json_secrets()` | 67–88 | Tìm khóa bí mật có giá trị trong JSON |
| `_exe_entries()` | 91–113 | Liệt kê các mục nhúng trong một exe PyInstaller |
| `audit_build()` | 116–142 | Soi cả thư mục build, trả (lỗi, cảnh báo) |
| `main()`, khối `__main__` | 145–166 | Chạy từ dòng lệnh |

### Dòng 1–10 — Docstring

```python
# ◄ docstring đầu tệp; main() in nguyên đoạn này khi bị gọi thiếu hoặc thừa tham số (dòng 148)
"""
Kiểm tra bản build TRƯỚC khi phát hành: không để tệp chứa mật khẩu/khóa lọt vào gói.

Gói cập nhật được phát tán tới mọi máy (và công khai nếu dùng web tĩnh như GitHub Pages), nên mọi
thứ nằm trong gói coi như ai cũng đọc được. Hàm này soi:
- các tệp thường trong thư mục build (bản PyInstaller nhiều tệp / thư mục _internal);
- các tệp NHÚNG BÊN TRONG mỗi .exe đóng gói bằng PyInstaller (bản một tệp).

Chạy riêng:  python tools/audit.py <thư mục build>
"""
```

PyInstaller có hai kiểu đóng gói, và docstring nhắc tới cả hai:

- **Nhiều tệp**: một tệp exe nhỏ cạnh thư mục `_internal` chứa thư viện và dữ liệu ở dạng tệp thường. Soi kiểu này
  chỉ cần duyệt thư mục.
- **Một tệp**: mọi thứ được nén vào trong chính tệp exe. Phần mềm chính của dự án đóng gói kiểu này
  (`assets/pyinstaller/exe_config.json`), nên việc "mở exe ra xem" (`_exe_entries()`) mới là phần làm việc chính.

### Dòng 11–18 — Import

```python
from __future__ import annotations

import fnmatch                          # ◄ so tên tệp với mẫu có dấu * (như *.pem)
import json
import re                               # ◄ biểu thức chính quy, dùng cho PEM_LABEL
import sys
# ◄ PurePosixPath: xử lý đường dẫn dạng a/b/c như một chuỗi, không đụng tới đĩa
from pathlib import Path, PurePosixPath
from typing import Iterator, List, Tuple
```

### Dòng 20–34 — Danh sách tên tệp bị cấm

```python
# Tên tệp không bao giờ được nằm trong gói (so khớp không phân biệt hoa thường)
FORBIDDEN_NAMES = (
    "db_provision*.json",       # nguồn cấu hình CSDL của quản trị viên (có mật khẩu)
    "database.json",            # cấu hình CSDL theo máy
    "email.json",               # cấu hình gửi mail theo máy
    "scheduler.json",           # cấu hình backup (tài khoản Windows + mật khẩu)
    "scheduled_tasks.json",     # ◄ lịch tác vụ do người dùng đặt
    "app_config.json",          # ◄ tệp cấu hình theo máy của các bản cũ
    "login_information.json",   # ◄ thông tin đăng nhập đã lưu
    "secrets.json",             # kho khóa bí mật theo người dùng / theo máy (src/services/secret_store.py)
    # ◄ tệp khóa của dịch vụ ngoài, ví dụ google_client_secret.json (OAuth Google)
    "*client_secret*.json", "*app_secret*.json",
    ".env", ".env.*",           # ◄ tệp biến môi trường, kể cả .env.local...
    # ◄ tệp khóa và chứng chỉ; riêng *.pem còn được xét theo nội dung (xem _is_forbidden)
    "*.pem", "*.key", "*.pfx", "*.p12",
)
ALLOWED_NAMES = (".env.example",)    # ◄ ngoại lệ: tệp mẫu, không có giá trị thật
```

Cách so khớp (thực hiện ở `_is_forbidden()`):

- Chỉ xét TÊN tệp, không xét thư mục: `data/backup/scheduler.json` và `x/y/scheduler.json` bị chặn như nhau.
- Không phân biệt hoa thường: `Database.JSON` cũng bị chặn.
- `*` khớp một chuỗi bất kỳ, kể cả chuỗi rỗng: `db_provision*.json` khớp `db_provision.json` lẫn
  `db_provision_prod.json`; `.env.*` khớp `.env.local` nhưng không khớp `.envrc`.
- `.env.example` là ngoại lệ duy nhất, và phải trùng nguyên tên.

Phần lớn các tên trong danh sách là tệp cấu hình theo máy của chính phần mềm, khai báo ở `FILE_PATH` trong
`src/utils/constants.py`. Ví dụ gần nhất về rủi ro: khi người quản trị để `db_provision.json` trong thư mục `data/`
của dự án, nó nằm ngay cạnh `update_information.json`, tệp được đóng kèm vào exe. Chỉ cần sửa cấu hình đóng gói
thành "đưa cả thư mục `data`" là tệp có mật khẩu đi theo.

Điều cần biết: vì chỉ xét tên, một tệp vô hại của thư viện bên thứ ba mà trùng tên cũng làm dừng phát hành. Chuyện
này đã xảy ra với `certifi/cacert.pem`, và là lý do có hàm `_only_public_certificates()` bên dưới.

Kiểm thử: `test_sensitive_file_names_are_blocked`, `test_clean_build_passes` (có `.env.example`).

### Dòng 35–47 — Nhãn PEM, tên khóa bí mật, module nhúng có chủ đích

```python
# Nhãn của từng khối trong tệp PEM: "CERTIFICATE", "PRIVATE KEY", "ENCRYPTED PRIVATE KEY"...
# ◄ rb"...": mẫu trên BYTES (tệp được đọc ở dạng nhị phân); cặp ngoặc ( ) bắt lấy phần chữ nằm sau "BEGIN "
PEM_LABEL = re.compile(rb"-----BEGIN ([^\r\n]+?)-----")
# Khóa JSON mà có giá trị khác rỗng thì coi là bí mật
# ◄ so khớp CHÍNH XÁC với tên khóa đã đổi sang chữ thường, không phải kiểu "có chứa"
SECRET_KEYS = {"password", "pass", "passwd", "pwd", "sql_pass", "secret", "client_secret",
               "app_secret", "private_key", "api_key", "token"}
# Module Python nhúng giá trị bí mật vào exe (thiết kế có chủ đích): tên module -> thứ được nhúng.
# Xem src/services/db_embedded_config.py (cấu hình CSDL) và src/services/secret_store.py (khóa bí mật khác).
EMBEDDED_DB_MODULE = "core._embedded_db"                 # ◄ tên module như nó nằm trong exe
EMBEDDED_SECRETS_MODULE = "core._embedded_secrets"
EMBEDDED_MODULES = {
    EMBEDDED_DB_MODULE: "cấu hình CSDL (mật khẩu SQL)",
    EMBEDDED_SECRETS_MODULE: "khóa bí mật của ứng dụng (mật khẩu email, tài khoản dịch vụ...)",
}
```

**PEM** là dạng văn bản để lưu khóa và chứng chỉ. Mỗi khối nằm giữa hai dòng đánh dấu, và chữ sau `BEGIN` cho biết
khối đó là gì:

```text
-----BEGIN CERTIFICATE-----
MIIB...
-----END CERTIFICATE-----
```

Với nội dung trên, `PEM_LABEL.findall(data)` trả `[b"CERTIFICATE"]`. Một tệp khóa bí mật sẽ cho `b"PRIVATE KEY"`,
`b"RSA PRIVATE KEY"` hoặc `b"ENCRYPTED PRIVATE KEY"`.

**`SECRET_KEYS`** dùng cho `_json_secrets()`: `password` khớp, còn `db_password`, `access_token` hay
`connection_string` thì KHÔNG khớp, vì phép so là "trùng nguyên tên".

**`EMBEDDED_MODULES`.** Phần mềm chính có hai tính năng cố ý nhúng giá trị bí mật vào exe dưới dạng module Python
sinh tự động: `src/core/_embedded_db.py` (thông số kết nối CSDL) và `src/core/_embedded_secrets.py` (các khóa bí
mật khác). Giá trị chỉ được làm rối: người dịch ngược exe vẫn lấy ra được. Vì đây là lựa chọn có chủ đích, công cụ
không chặn mà chỉ CẢNH BÁO, để người phát hành luôn nhớ rằng tài khoản tương ứng phải có quyền tối thiểu.

### Dòng 50–64 — `_only_public_certificates()` và `_is_forbidden()`

```python
def _only_public_certificates(data: bytes | None) -> bool:
    """
    Tệp PEM chỉ gồm chứng chỉ CÔNG KHAI, ví dụ certifi/cacert.pem mà thư viện requests luôn kéo theo.
    Không đọc được, không có chứng chỉ nào, hoặc lẫn bất kỳ khối nào khác -> False (coi là nhạy cảm).
    """
    # ◄ ba điều kiện phải cùng đúng: (1) đã đọc được nội dung;
    # ◄ (2) tập các nhãn tìm thấy đúng bằng {CERTIFICATE}: có ít nhất một chứng chỉ và không có loại khối nào khác;
    # ◄ (3) chốt chặn thêm: không có cụm "PRIVATE KEY" ở bất kỳ đâu trong tệp
    return data is not None and set(PEM_LABEL.findall(data)) == {b"CERTIFICATE"} and b"PRIVATE KEY" not in data


def _is_forbidden(name: str, data: bytes | None = None) -> bool:
    """Tệp có thuộc danh sách cấm đưa vào gói không. Tệp .pem được xét thêm theo nội dung `data`."""
    # ◄ chỉ lấy TÊN tệp, đổi sang chữ thường; đổi \ thành / trước, vì tên mục trong exe dùng dấu \
    base = PurePosixPath(name.replace("\\", "/")).name.lower()
    if base in ALLOWED_NAMES:                            # ◄ ngoại lệ được phép
        return False
    # ◄ khớp MỘT mẫu bất kỳ là bị cấm; riêng mẫu "*.pem" bị bỏ qua khi nội dung chỉ gồm chứng chỉ công khai
    return any(fnmatch.fnmatch(base, pattern) for pattern in FORBIDDEN_NAMES
               if not (pattern == "*.pem" and _only_public_certificates(data)))
```

Kết quả với một tệp `.pem`:

| Nội dung | Kết quả |
|---|---|
| Chỉ gồm các khối `CERTIFICATE` (như `certifi/cacert.pem`) | Cho qua |
| Có khối `PRIVATE KEY`, `RSA PRIVATE KEY`, `ENCRYPTED PRIVATE KEY`... | Chặn |
| Chứng chỉ lẫn một khối loại khác (ví dụ `DH PARAMETERS`) | Chặn |
| Rỗng, hoặc không có dòng `BEGIN` nào | Chặn |
| Không đọc được nội dung (`data` là `None`) | Chặn |

**Vì sao viết như vậy.**

- *Vì sao có ngoại lệ cho PEM.* Thư viện `requests` luôn kéo theo `certifi/cacert.pem`, danh sách chứng chỉ gốc
  công khai. Khi luật còn là "mọi tệp `.pem` đều cấm", lần phát hành nào cũng bị dừng (ghi lại trong
  `test_public_certificates_are_allowed`).
- *Xét nội dung, không xét tên.* Cho qua theo tên `cacert.pem` thì một khóa bí mật chỉ cần đội tên đó là lọt.
  `test_pem_with_anything_but_certificates_is_blocked` kiểm đúng tình huống này.
- *Mặc định là chặn.* Mọi trường hợp không chắc (không đọc được, không có khối nào) đều bị coi là nhạy cảm.
- *Ngoại lệ chỉ áp cho mẫu `*.pem`.* Tệp `.key`, `.pfx`, `.p12` luôn bị chặn, dù bên trong chỉ là chứng chỉ.

Hai cú pháp Python trong hàm: `set(...) == {b"CERTIFICATE"}` so sánh hai TẬP HỢP (không kể thứ tự và số lần lặp);
`any(... for ... if ...)` duyệt các mẫu thỏa điều kiện sau `if` và trả `True` ngay khi có một mẫu khớp. Điều kiện
`pattern == "*.pem" and ...` đặt phép so tên mẫu trước, nên với mỗi tệp `_only_public_certificates()` được gọi
nhiều nhất một lần.

### Dòng 67–88 — `_json_secrets()`: tìm giá trị bí mật trong JSON

```python
def _json_secrets(data: bytes) -> List[str]:
    """Đường dẫn các khóa bí mật có giá trị trong một tệp JSON (bỏ qua nếu không phải JSON)."""
    try:
        value = json.loads(data.decode("utf-8-sig"))     # ◄ utf-8-sig: chấp nhận cả tệp có BOM ở đầu
    except (UnicodeDecodeError, ValueError):             # ◄ không phải UTF-8, hoặc không phải JSON
        return []                                        # ◄ coi như không có gì để báo
    found: List[str] = []

    def walk(node, path: str) -> None:                   # ◄ hàm lồng: ghi thẳng vào danh sách found bên ngoài
        """Duyệt đệ quy JSON, ghi lại đường dẫn các khóa bí mật có giá trị."""
        if isinstance(node, dict):
            for key, child in node.items():
                child_path = f"{path}.{key}" if path else str(key)   # ◄ đường dẫn kiểu "db.password"
                # ◄ tên khóa (đổi sang chữ thường) nằm trong SECRET_KEYS và giá trị không rỗng -> ghi lại đường dẫn
                if str(key).lower() in SECRET_KEYS and child not in (None, "", [], {}):
                    found.append(child_path)
                walk(child, child_path)                  # ◄ đi tiếp xuống dưới, dù khóa này có bị ghi hay không
        elif isinstance(node, list):
            for index, child in enumerate(node):
                walk(child, f"{path}[{index}]")          # ◄ phần tử của mảng: "users[0]"

    walk(value, "")
    return found
```

Ví dụ, với tệp:

```json
{"db": {"server": "sql01", "password": "abc"}, "users": [{"token": "t"}], "smtp": {"password": ""}}
```

hàm trả `["db.password", "users[0].token"]`. `smtp.password` không bị báo vì giá trị rỗng: tệp mẫu để trống mật
khẩu là hợp lệ. Hàm chỉ trả ĐƯỜNG DẪN tới khóa, không trả giá trị, nên bản thân thông báo lỗi không làm lộ gì.

Điều cần biết (đây là một tấm lưới thưa, lớp chặn chính vẫn là danh sách tên tệp):

- Tên khóa phải trùng nguyên: `db_password`, `smtp_password`, `access_token`, `connection_string` không bị bắt.
- Chỉ đọc được JSON lưu bằng UTF-8. Tệp JSON lưu bằng UTF-16 (kiểu mặc định khi ghi tệp bằng `>` trong Windows
  PowerShell 5) không giải mã được và bị bỏ qua, không có dòng báo nào.
- "Rỗng" chỉ gồm `null`, `""`, `[]`, `{}`. Số `0` và `false` được tính là CÓ giá trị: `{"token": 0}` bị báo lỗi.
- Chỉ tệp `.json` được soi nội dung. Mật khẩu trong tệp `.ini`, `.yaml`, `.txt` không bị phát hiện.

Kiểm thử: `test_secret_values_inside_json_are_blocked`.

### Dòng 91–113 — `_exe_entries()`: nhìn vào bên trong tệp exe

```python
def _exe_entries(exe: Path) -> Iterator[Tuple[str, bytes | None, str]]:
    """(tên, nội dung nếu là tệp dữ liệu, mã loại) của các mục nhúng trong exe PyInstaller."""
    # Thiếu PyInstaller thì phải dừng, không được âm thầm bỏ qua việc soi exe
    # ◄ import NẰM NGOÀI khối try: thiếu PyInstaller thì ImportError bay thẳng ra và việc phát hành dừng lại
    from PyInstaller.archive.readers import CArchiveReader  # pylint: disable=import-outside-toplevel
    try:
        reader = CArchiveReader(str(exe))                # ◄ mở phần lưu trữ gắn ở đuôi tệp exe
    except Exception:  # pylint: disable=broad-except
        return      # Không phải exe PyInstaller
    for name, entry in reader.toc.items():               # ◄ toc: mục lục, tên mục -> bộ thông tin
        typecode = entry[-1]                             # ◄ phần tử cuối của bộ: mã loại, một ký tự
        data = None
        # ◄ "x" = tệp dữ liệu, "b" = tệp nhị phân. Chỉ đọc NỘI DUNG của mục .json và .pem; mục khác chỉ được xét theo tên
        if typecode in ("x", "b") and name.lower().endswith((".json", ".pem")):
            try:
                data = reader.extract(name)              # ◄ giải nén mục đó thành bytes
            except Exception:  # pylint: disable=broad-except
                data = None
        yield name, data, typecode                       # ◄ trả từng mục một cho vòng for của nơi gọi
        if typecode == "z":     # Kho module Python (PYZ)
            try:
                # ◄ mở kho PYZ nằm trong exe và trả tên từng module, gắn mã loại riêng "module"
                for module in reader.open_embedded_archive(name).toc:
                    yield module, None, "module"
            except Exception:  # pylint: disable=broad-except
                pass                                     # ◄ không mở được kho module: bỏ qua, không báo gì
```

- **Hàm sinh (generator).** Hàm có `yield` không chạy ngay khi được gọi; nó trả về một đối tượng để vòng `for` rút
  dần từng mục. Kiểu trả về `Iterator[Tuple[str, bytes | None, str]]` nghĩa là "một dãy các bộ ba (tên, nội dung
  hoặc `None`, mã loại)". Vì vậy lệnh `import` ở dòng 94 thực ra chạy ở lần lặp đầu tiên của `audit_build()`.
- **Cấu trúc exe PyInstaller.** Tệp exe gồm một chương trình khởi chạy nhỏ, theo sau là một kho lưu trữ có mục
  lục (`toc`). Mỗi mục có một mã loại: `x` là tệp dữ liệu đóng kèm, `b` là tệp nhị phân (DLL, `.pyd`), `z` là kho
  PYZ chứa toàn bộ module Python đã biên dịch. `CArchiveReader` là lớp của chính PyInstaller để đọc kho này.
- **Tên module** trong PYZ có dạng `core._embedded_db`, là thứ `audit_build()` đem so với `EMBEDDED_MODULES`.

Điều cần biết: hàm có ba chỗ nuốt lỗi, và cả ba đều nghiêng về phía "coi như sạch":

| Dòng | Chuyện xảy ra | Hệ quả |
|---|---|---|
| 97–98 | Không mở được kho lưu trữ của exe | Coi là "không phải exe PyInstaller": không mục nào được soi, không có dòng báo |
| 105–106 | Không giải nén được một mục | Mục `.pem` vẫn bị chặn (`data` là `None`); mục `.json` chỉ còn được xét theo tên |
| 112–113 | Không mở được kho PYZ | Mất cảnh báo về module nhúng |

Dòng 97–98 là chỗ đáng để ý nhất. `except Exception` không phân biệt "tệp này không phải exe PyInstaller" (bình
thường) với "exe PyInstaller nhưng không đọc được": tệp đang bị chương trình khác khóa, hoặc định dạng kho mà bản
PyInstaller trong `.venv_update` không hiểu (phần mềm chính được đóng gói bằng một bản PyInstaller khác đời). Trường
hợp sau cho kết quả giống hệt một exe sạch. Cách tự kiểm nhanh: một exe có nhúng cấu hình CSDL phải cho ra dòng
CẢNH BÁO; đang nhúng mà không thấy dòng đó nghĩa là exe đã không được mở ra soi.

### Dòng 116–142 — `audit_build()`: soi cả thư mục build

```python
def audit_build(build_dir: Path) -> Tuple[List[str], List[str]]:
    """Trả (lỗi - phải sửa trước khi phát hành, cảnh báo - nên biết)."""
    errors: List[str] = []
    warnings: List[str] = []
    # ◄ mọi tệp trong thư mục build, kể cả trong thư mục con; sorted: thứ tự báo cáo giống nhau giữa các lần chạy
    for path in sorted(p for p in build_dir.rglob("*") if p.is_file()):
        rel = path.relative_to(build_dir).as_posix()     # ◄ đường dẫn tương đối, dùng dấu /
        # ◄ vòng 1 - theo TÊN tệp; chỉ tệp .pem mới phải đọc nội dung để xét
        if _is_forbidden(rel, path.read_bytes() if path.suffix.lower() == ".pem" else None):
            errors.append(f"{rel}: tệp nhạy cảm nằm trong thư mục build")
        elif path.suffix.lower() == ".json":             # ◄ vòng 2 - tệp JSON có tên hợp lệ: soi giá trị
            for key in _json_secrets(path.read_bytes()):
                errors.append(f"{rel}: có giá trị bí mật ở '{key}'")
        if path.suffix.lower() != ".exe":                # ◄ vòng 3 chỉ dành cho tệp .exe
            continue
        for name, data, typecode in _exe_entries(path):  # ◄ từng mục nhúng trong exe
            where = f"{rel} -> {name}"
            if typecode == "module":                     # ◄ tên module trong kho PYZ
                if name in EMBEDDED_MODULES:
                    warnings.append(
                        f"{rel} nhúng {EMBEDDED_MODULES[name]} ({name}): giá trị chỉ được LÀM RỐI, người "
                        "dịch ngược exe vẫn lấy được. Tài khoản tương ứng phải có quyền tối thiểu.")
                continue                                 # ◄ module không bao giờ thành LỖI
            if _is_forbidden(name, data):                # ◄ mục nhúng: xét tên (và nội dung .pem)
                errors.append(f"{where}: tệp nhạy cảm bị nhúng trong exe")
            elif data is not None:                       # ◄ đã đọc được nội dung .json: soi giá trị
                for key in _json_secrets(data):
                    errors.append(f"{where}: có giá trị bí mật ở '{key}'")
    return errors, warnings
```

Mỗi tệp đi qua tối đa ba vòng:

1. **Tên tệp** (`_is_forbidden()`): thuộc danh sách cấm thì ghi LỖI "tệp nhạy cảm nằm trong thư mục build".
2. **Giá trị trong JSON** (`_json_secrets()`): chỉ với tệp `.json` đã qua vòng 1.
3. **Bên trong exe** (`_exe_entries()`): mỗi mục nhúng lại qua đúng hai phép xét trên; tên module trùng
   `EMBEDDED_MODULES` thì ghi CẢNH BÁO.

Ví dụ kết quả khi chạy riêng (cảnh báo được in trước, lỗi in sau):

```text
CẢNH BÁO: DucQuan.exe nhúng cấu hình CSDL (mật khẩu SQL) (core._embedded_db): giá trị chỉ được LÀM RỐI, người dịch ngược exe vẫn lấy được. Tài khoản tương ứng phải có quyền tối thiểu.
LỖI: data/settings.json: có giá trị bí mật ở 'db.password'
LỖI: DucQuan.exe -> data\database.json: tệp nhạy cảm bị nhúng trong exe
2 lỗi.
```

Phía `tools/publish.py`: danh sách lỗi khác rỗng thì `publish()` ném `SystemExit("DỪNG PHÁT HÀNH - bản build chứa
thông tin nhạy cảm: ...")` trước khi có tệp nào được ghi ra nơi phát hành (`test_publish_refuses_build_with_secrets`
kiểm rằng `latest.json` chưa xuất hiện).

Điều cần biết về PHẠM VI:

- Hàm chỉ soi `build_dir`. `Updater.exe` (lấy từ `update_app/dist`), `<app_name>-Setup.exe` và tệp cấu hình do
  `publish.py` tự sinh không đi qua đây.
- Riêng hàm này không coi thư mục không tồn tại là lỗi: `rglob()` không trả tệp nào và hàm trả `([], [])`, tức
  "sạch". Vì vậy nơi gọi phải kiểm thư mục trước; `publish()`, `run_audit.py` và `main()` bên dưới đều đã kiểm. Gõ tay
  `python tools/audit.py <đường dẫn sai>` sẽ in "LỖI: không thấy thư mục build ..." và thoát với mã 2.
- Một tệp `.json` hay `.pem` không đọc được (đang bị khóa) làm `read_bytes()` ném `OSError`. Lỗi không bị bắt ở
  đâu cả: việc phát hành dừng với traceback. Đây là phía an toàn.

Kiểm thử: `test_clean_build_passes`, `test_public_certificates_are_allowed`,
`test_pem_with_anything_but_certificates_is_blocked`. Hai kiểm thử sau thay `_exe_entries` bằng một hàm giả, nên
phần đọc exe thật không được kiểm thử tự động.

### Dòng 145–166 — `main()` và khối `__main__`: chạy từ dòng lệnh

```python
def main() -> int:
    """Dòng lệnh: in lỗi/cảnh báo, mã thoát 1 nếu có lỗi."""
    if len(sys.argv) != 2:                               # ◄ phải có đúng MỘT tham số: thư mục build
        print(__doc__)                                   # ◄ in docstring đầu tệp làm hướng dẫn
        return 2                                         # ◄ mã 2: gọi sai cách
    build_dir = Path(sys.argv[1])
    if not build_dir.is_dir():                           # ◄ gõ sai đường dẫn, hoặc chưa build phần mềm
        # Thư mục sai/không tồn tại thì không có tệp nào để soi: phải báo lỗi, không được báo "sạch"
        print(f"LỖI: không thấy thư mục build {build_dir}.")
        return 2                                         # ◄ cùng mã với "gọi sai cách": chưa soi được gì
    errors, warnings = audit_build(build_dir)            # ◄ soi thật, trả hai danh sách câu mô tả
    for item in warnings:
        print("CẢNH BÁO:", item)
    for item in errors:
        print("LỖI:", item)
    # ◄ dòng chốt chỉ đếm LỖI: có cảnh báo mà không có lỗi thì vẫn in "Không phát hiện tệp nhạy cảm."
    print("Không phát hiện tệp nhạy cảm." if not errors else f"{len(errors)} lỗi.")
    return 1 if errors else 0                            # ◄ mã 1: có lỗi; mã 0: không có lỗi


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # ◄ in được tiếng Việt ra console Windows
    sys.exit(main())
```

| Mã thoát | Ý nghĩa |
|---|---|
| 0 | Không có LỖI (có thể vẫn có CẢNH BÁO) |
| 1 | Có ít nhất một LỖI; cũng là mã Python trả về khi chương trình dừng vì một lỗi không được bắt |
| 2 | Gọi sai cách: không đúng một tham số, hoặc thư mục build không tồn tại. Chưa soi tệp nào |

`update_app/run_audit.py` là cách chạy thường ngày: sửa `BUILD_DIR` ở đầu tệp đó rồi chạy. Nó kiểm thư mục có tồn
tại, gọi tệp này bằng Python của `.venv_update` và trả lại nguyên mã thoát (`test_audit_passes_build_folder`,
`test_audit_explains_bad_build_folder` trong `tests/test_run_scripts.py`).

**Tóm tắt luồng chạy**
- Khi phát hành: `tools/publish.py` → `publish()` → `audit_build(build_dir)` → có lỗi thì `SystemExit`, không thì
  in các cảnh báo rồi tiếp tục chạy thử, ký và ghi gói.
- Khi soi riêng: `run_audit.py` → `python tools/audit.py <BUILD_DIR>` → `main()` → `audit_build()` → in
  `CẢNH BÁO:` / `LỖI:` → mã thoát 0 hoặc 1 (mã 2 khi gọi sai cách hoặc sai thư mục).
- Trong `audit_build()`, với từng tệp: `_is_forbidden()` → (tệp `.json`) `_json_secrets()` → (tệp `.exe`)
  `_exe_entries()` → với từng mục nhúng: so tên module với `EMBEDDED_MODULES`, hoặc `_is_forbidden()` rồi
  `_json_secrets()`.
- `_is_forbidden()` → so tên với `ALLOWED_NAMES`, `FORBIDDEN_NAMES` → riêng `*.pem` hỏi thêm
  `_only_public_certificates()`.

**Lưu ý khi sửa tệp này**
- Phần mềm có thêm một tệp cấu hình chứa mật khẩu hay khóa (thường là một dòng mới trong `FILE_PATH` của
  `src/utils/constants.py`) thì thêm tên tệp vào `FORBIDDEN_NAMES` và thêm một trường hợp vào
  `test_sensitive_file_names_are_blocked`.
- Cấu hình có tên khóa bí mật mới (ví dụ `db_password`) thì thêm vào `SECRET_KEYS`, viết bằng chữ thường, vì phép
  so là trùng nguyên tên. Tương tự, thêm một module nhúng giá trị bí mật mới thì khai báo trong `EMBEDDED_MODULES`,
  nếu không sẽ không có cảnh báo.
- Giữ lệnh `import` PyInstaller ở NGOÀI khối `try` của `_exe_entries()`, và đừng thêm nhánh nuốt lỗi nào nữa vào
  hàm này: mỗi nhánh như vậy là một cách để bản build "sạch" một cách sai.
- `audit_build()` trả `(lỗi, cảnh báo)` theo đúng thứ tự đó; `tools/publish.py` và `main()` cùng dựa vào nó.
