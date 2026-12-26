# Phía phần mềm chính của việc cập nhật tự động

Tệp này là phần "mỏng" của tính năng cập nhật tự động, nằm trong chính phần mềm. Mọi việc nặng (tải gói, kiểm chữ ký, thay tệp, khôi phục khi lỗi) do `Updater.exe` làm; mã nguồn của nó ở `update_app/updater/`. `update_service.py` chỉ đọc cấu hình cập nhật, gọi `Updater.exe stage` và `Updater.exe apply` đúng thời điểm, đọc `.updates/staged.json` để biết có gói đang chờ cài hay không, và xử lý hai cờ dòng lệnh `--skip-update`, `--update-self-test`.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/services/update_service.py`](../../src/services/update_service.py) | 275 | Gọi `Updater.exe`, đọc gói đang chờ, tự kiểm tra bản mới |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

**Năm thời điểm phần mềm chính đụng tới việc cập nhật**

| Thời điểm | Hàm trong tệp này | Nơi gọi trong `src/main.py` | Lệnh gửi cho Updater |
|---|---|---|---|
| Vừa khởi động | `pop_skip_update_flag()`, `apply_on_startup()` | `run_app()` | `Updater.exe apply --wait-pid <pid> --relaunch -- <tham số>` |
| Định kỳ khi đang chạy | `UpdateService.run_stage()` | `App.get_information_from_server()` (luồng nền) | `Updater.exe stage` |
| Vừa tải xong bản vá khẩn | `UpdateService.spawn_apply(relaunch=True)` | `App.restart_for_update()` | `Updater.exe apply --wait-pid <pid> --relaunch -- <tham số>` |
| Phần mềm thoát | `staged_update()`, `spawn_apply(relaunch=False)` | `App._install_update_on_exit()` | `Updater.exe apply --wait-pid <pid>` |
| Updater chạy thử bản mới | `run_self_test()` | khối `if __name__ == "__main__"` | Updater gọi `<exe> --update-self-test` |

---

## `src/services/update_service.py`

**Vai trò.** Cung cấp lớp `UpdateService` (điều khiển `Updater.exe`) cùng bốn hàm rời: `load_update_config()`, `pop_skip_update_flag()`, `apply_on_startup()`, `run_self_test()`. Tất cả đều do `src/main.py` gọi: `_load_update_service()` tạo `UpdateService`, `run_app()` gọi `pop_skip_update_flag()` và `apply_on_startup()`, lớp `App` gọi `run_stage()`, `staged_update()`, `spawn_apply()`, còn khối `if __name__ == "__main__"` gọi `run_self_test()`. Tác vụ lập lịch `check_for_update()` trong `src/schedule_work/builtin_tasks.py` chỉ đọc thuộc tính `enabled`. Tệp dựa vào `src/core/paths.py` (vị trí thư mục cài đặt), thư viện `packaging` (so sánh số phiên bản) và `psutil` (tìm tiến trình cha). Bài kiểm thử nằm ở `tests/test_update_service.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import | 1–39 | Mô tả phân vai với Updater; thư viện |
| Hằng | 41–57 | Tên thư mục, hai cờ dòng lệnh, thời hạn, cờ tạo tiến trình |
| `UpdateConfig`, `StagedUpdate` | 60–74 | Hai lớp dữ liệu bất biến |
| `load_update_config()` | 77–101 | Đọc `data/update_information.json` |
| `_parse_version()` | 104–109 | Đọc số phiên bản, sai thì trả `None` |
| `UpdateService.__init__`, `updater_path`, `enabled`, `current_version` | 112–142 | Khởi tạo và ba thuộc tính thông tin |
| `UpdateService.staged_update()` | 144–162 | Đọc `.updates/staged.json` |
| `UpdateService.run_stage()` | 165–184 | Chạy `Updater.exe stage` và chờ |
| `UpdateService.spawn_apply()` | 186–203 | Mở `Updater.exe apply` tách rời |
| `_own_process_ids()` | 206–220 | Các PID mà Updater phải chờ thoát |
| `_spawn_detached()` | 223–234 | Mở một chương trình chạy độc lập |
| `pop_skip_update_flag()` | 237–242 | Gỡ cờ `--skip-update` khỏi `argv` |
| `apply_on_startup()` | 245–256 | Cài gói chờ trước khi mở giao diện |
| `run_self_test()` | 259–275 | Tự kiểm tra bản build, trả mã thoát |

### Dòng 1–23 — Docstring đầu tệp: bốn việc của phần mềm chính

```python
# ◄ chuỗi tài liệu của module: tóm tắt đúng những việc phần mềm chính làm cho việc cập nhật
"""
Cập nhật phần mềm TỰ ĐỘNG, người dùng không phải thao tác gì.

Việc nặng (tải, kiểm chữ ký, thay tệp, khôi phục khi lỗi) do Updater.exe đảm nhận - mã nguồn ở
thư mục `update_app/`. Phần mềm chính chỉ làm 3 việc:

1. Định kỳ gọi `Updater.exe stage` chạy ngầm (luồng nền) -> bản mới được tải sẵn vào `.updates/`.
2. Khi phần mềm THOÁT mà có gói chờ -> gọi `Updater.exe apply --wait-pid <pid>`: Updater chờ
   phần mềm tắt hẳn rồi thay tệp. Lần mở sau là bản mới.
3. Khi phần mềm KHỞI ĐỘNG mà có gói chờ (ví dụ máy bị tắt ngang) -> gọi
   `Updater.exe apply --relaunch` rồi thoát ngay; Updater cài xong tự mở lại phần mềm (chậm hơn
   bình thường 2-3 giây).
   Bản phát hành đánh dấu `force_restart` (bản vá khẩn): phần mềm đang mở tự khởi động lại ngay
   khi tải xong.

4. Khi được Updater gọi với cờ `--update-self-test` (ngay sau khi thay tệp, trước khi chốt bản mới)
   -> chỉ nạp toàn bộ mã + kiểm tra tài nguyên rồi thoát, không mở giao diện (`run_self_test`).
   Mã thoát khác 0 -> Updater trả lại bản cũ.

Tệp cấu hình dùng chung với Updater.exe: `<thư mục cài đặt>/data/update_information.json`.
Chỉ hoạt động ở bản đóng gói (exe) có Updater.exe đi kèm; chạy mã nguồn thì bỏ qua.
Hướng dẫn đầy đủ: docs/HUONG_DAN_CAP_NHAT_PHAN_MEM.md và update_app/README.md.
"""
```

Vì sao tách làm hai chương trình: Windows không cho ghi đè một tệp exe đang chạy, nên phần mềm không thể tự thay tệp của chính nó. `Updater.exe` là chương trình riêng, sống lâu hơn phần mềm, và thay tệp sau khi phần mềm đã thoát.

Một chi tiết trong docstring cần đọc cùng `src/main.py`: bản `force_restart` không khởi động lại "ngay". `App._schedule_force_restart()` báo cho người dùng trước, rồi mới gọi `restart_for_update()` sau `UPDATE_FORCE_RESTART_DELAY_MS` (2 phút, khai báo trong `src/utils/constants.py`) để người dùng kịp lưu công việc.

### Dòng 24–39 — Import và logger

```python
from __future__ import annotations         # ◄ mọi chú thích kiểu được giữ ở dạng chuỗi, không tính lúc chạy

import json                                # ◄ đọc update_information.json và staged.json
import logging
import os                                  # ◄ os.getpid(), os.getppid(), os.name
import subprocess                          # ◄ chạy Updater.exe như một tiến trình con
import sys
from dataclasses import dataclass          # ◄ tạo lớp dữ liệu gọn (UpdateConfig, StagedUpdate)
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Sequence

from packaging import version              # ◄ so sánh số phiên bản theo chuẩn PEP 440: 1.10.0 lớn hơn 1.9.0

# ◄ app_dir: thư mục cài đặt (cạnh tệp exe); app_file: tệp trong thư mục cài đặt;
# ◄ find_resource: tìm tệp tài nguyên đi kèm; is_frozen: có đang chạy bản đóng gói PyInstaller không
from core.paths import app_dir, app_file, find_resource, is_frozen

logger = logging.getLogger(__name__)       # ◄ logger tên "services.update_service"
```

### Dòng 41–57 — Hằng: tên thư mục, cờ dòng lệnh, thời hạn, cờ tạo tiến trình

```python
# Thư mục làm việc của Updater.exe trong thư mục cài đặt (xem update_app/updater/config.py)
UPDATES_DIR = ".updates"                   # ◄ phải trùng WORK_DIR_NAME bên Updater
# Updater mở lại phần mềm kèm cờ này khi cài lỗi, để phần mềm không cố cài lại -> tránh vòng lặp
SKIP_UPDATE_FLAG = "--skip-update"         # ◄ phải trùng SKIP_UPDATE_FLAG trong update_app/updater/cli.py
# Updater chạy phần mềm với cờ này ngay sau khi thay tệp để kiểm tra bản mới chạy được hay không
# (phải giống SELF_TEST_FLAG trong update_app/updater/apply.py)
SELF_TEST_FLAG = "--update-self-test"
# Một lượt tải ngầm dài nhất (mạng chậm)
STAGE_TIMEOUT_SECONDS = 30 * 60            # ◄ 1800 giây = 30 phút; quá thời gian này run_stage() dừng Updater
MAX_APPLY_ATTEMPTS = 3                     # ◄ gói đã cài hỏng đủ 3 lần thì không còn được coi là đang chờ

# Cờ tạo tiến trình trên Windows: không hiện cửa sổ console, tách hẳn khỏi phần mềm (phần mềm thoát
# thì Updater vẫn chạy tiếp), thoát khỏi Job object nếu phần mềm được mở trong một job.
_CREATE_NO_WINDOW = 0x08000000             # ◄ không tạo cửa sổ console cho tiến trình con
_DETACHED_PROCESS = 0x00000008             # ◄ tiến trình con không dùng chung console với tiến trình cha
_CREATE_NEW_PROCESS_GROUP = 0x00000200     # ◄ nhóm tiến trình riêng: Ctrl+C gửi cho phần mềm không lan sang Updater
_CREATE_BREAKAWAY_FROM_JOB = 0x01000000    # ◄ tách khỏi Job object của tiến trình cha
```

Phần mềm chính và `Updater.exe` được đóng gói thành hai tệp exe riêng nên không import chung một module hằng. Bốn giá trị `UPDATES_DIR`, `SKIP_UPDATE_FLAG`, `SELF_TEST_FLAG`, `MAX_APPLY_ATTEMPTS` vì thế được chép ở cả hai phía và phải giữ khớp bằng tay (phía Updater: `WORK_DIR_NAME` trong `config.py`, `SKIP_UPDATE_FLAG` trong `cli.py`, `SELF_TEST_FLAG` trong `apply.py`, `MAX_APPLY_ATTEMPTS` trong `stage.py`).

Job object là cơ chế của Windows gom một nhóm tiến trình lại để quản lý chung. Nhiều trình khởi chạy (terminal, công cụ lập lịch, phần mềm quản trị) đặt job ở chế độ "đóng job thì giết mọi tiến trình bên trong". Nếu Updater nằm trong job đó, nó sẽ bị giết cùng lúc với phần mềm, đúng vào lúc nó cần sống tiếp để thay tệp.

### Dòng 60–74 — `UpdateConfig` và `StagedUpdate`: hai lớp dữ liệu

```python
# ◄ decorator @dataclass sinh sẵn __init__, __repr__, __eq__ từ các trường khai báo bên dưới
# ◄ frozen=True: tạo xong thì không sửa được trường nào (gán lại sẽ ném FrozenInstanceError)
@dataclass(frozen=True)
class UpdateConfig:
    """Thông tin cập nhật đọc từ tệp data/update_information.json."""
    app_name: str                          # ◄ tên phần mềm ghi trong tệp cấu hình; phải trùng APP_NAME_SYSTEM thì mới cập nhật
    current_version: str                   # ◄ phiên bản đang cài, ví dụ "1.4.2"
    server: str                            # ◄ địa chỉ máy chủ chứa bản phát hành; chỉ Updater dùng để tải, ở đây chỉ xét khác rỗng
    exe_name: str = ""                     # ◄ tên tệp exe của phần mềm; rỗng thì coi như cấu hình chưa đủ


@dataclass(frozen=True)
class StagedUpdate:
    """Bản mới đã được Updater tải và kiểm tra xong, đang chờ cài."""
    version: str                           # ◄ số phiên bản của gói đang chờ
    force_restart: bool = False            # ◄ True: bản vá khẩn, phần mềm đang mở phải tự khởi động lại để cài
    notes: str = ""                        # ◄ ghi chú phát hành lấy từ staged.json
```

`StagedUpdate` là thứ `run_stage()` trả về cho `App._on_update_staged()` trong `src/main.py`. Ở đó chỉ `version` và `force_restart` được dùng; trường `notes` hiện chưa được hiển thị ở đâu.

### Dòng 77–101 — `load_update_config()`: đọc tệp cấu hình cập nhật

```python
def load_update_config(relative_path: str) -> Optional[UpdateConfig]:
    """
    Đọc cấu hình cập nhật.
    - Ưu tiên tệp nằm trong thư mục cài đặt (gói cập nhật mang theo tệp này với phiên bản mới),
      nếu không có thì dùng bản đi kèm chương trình.
    - Trả None nếu không có tệp. Ném ValueError/OSError nếu tệp sai định dạng hoặc không đọc được.
    """
    path = app_file(relative_path)                 # ◄ <thư mục cài đặt>\data\update_information.json (cạnh tệp exe)
    if not path.is_file():
        path = find_resource(relative_path)        # ◄ không có cạnh exe thì tìm trong gói tài nguyên đi kèm; None nếu không thấy
        if path is None:
            return None                            # ◄ không có tệp cấu hình: tính năng cập nhật tắt

    # utf-8-sig: tệp sửa bằng Notepad/PowerShell thường có BOM ở đầu
    with open(path, encoding="utf-8-sig") as stream:   # ◄ "with" là trình quản lý ngữ cảnh: tệp tự đóng khi ra khỏi khối
        raw = json.load(stream)                    # ◄ JSON sai cú pháp ném JSONDecodeError, một lớp con của ValueError
    try:
        section = raw["Update_app"]                # ◄ mọi thông tin nằm trong mục "Update_app"
        values = (section["app_name"], section["current_version"], section["server"])   # ◄ ba trường bắt buộc; thiếu thì KeyError
        exe_name = section.get("exe_name") or ""   # ◄ trường tùy chọn: thiếu hoặc null đều thành chuỗi rỗng
    except (KeyError, TypeError, AttributeError) as exc:   # ◄ thiếu khóa, hoặc raw/section không phải object JSON
        # ◄ "from exc" giữ lỗi gốc làm nguyên nhân để log còn đủ dấu vết
        raise ValueError("Cấu hình cập nhật thiếu trường bắt buộc") from exc
    if not all(isinstance(value, str) for value in (*values, exe_name)):   # ◄ cả bốn giá trị phải là chuỗi; số 1.4 không được chấp nhận
        raise ValueError("Cấu hình cập nhật phải chứa chuỗi")
    return UpdateConfig(*values, exe_name=exe_name)   # ◄ *values trải ba phần tử thành app_name, current_version, server
```

Nơi gọi là `_load_update_service()` trong `src/main.py`, với `relative_path` là `FILE_PATH["UPDATE_CONFIG"]` (`data\update_information.json`). Hàm đó bắt `OSError` và `ValueError`: tệp cấu hình lỗi thì ghi log lỗi, đặt `config = None`, và phần mềm vẫn mở bình thường với tính năng cập nhật tắt.

Tệp cấu hình có dạng sau (giá trị thật của `server` không chép vào tài liệu):

```json
{
  "Update_app": {
    "server": "<địa chỉ máy chủ cập nhật>",
    "app_name": "DucQuan",
    "current_version": "1.4.2",
    "exe_name": "DucQuan.exe",
    "public_key": ""
  }
}
```

`public_key` chỉ Updater đọc (để kiểm chữ ký); `load_update_config()` bỏ qua trường này.

**Vì sao ưu tiên tệp cạnh exe.** Mỗi gói cập nhật mang theo một tệp `update_information.json` với `current_version` mới và đặt nó vào thư mục cài đặt. Đọc tệp đó trước thì ngay sau khi cập nhật, phần mềm biết đúng phiên bản mình đang chạy.

### Dòng 104–109 — `_parse_version()`: đọc số phiên bản

```python
def _parse_version(text: str) -> Optional[version.Version]:
    """Đọc số phiên bản (PEP 440); sai định dạng thì trả None thay vì ném lỗi."""
    try:
        return version.parse(text)                 # ◄ "1.10.0" thành đối tượng Version, so sánh được bằng <, <=
    except (TypeError, version.InvalidVersion):    # ◄ chuỗi không phải số phiên bản hợp lệ, ví dụ "" hay "abc"
        return None
```

Không so sánh chuỗi trực tiếp vì theo thứ tự chữ cái `"1.10.0"` đứng trước `"1.9.0"`. `packaging.version` so sánh từng thành phần số nên cho kết quả đúng.

### Dòng 112–142 — `UpdateService`: khởi tạo và ba thuộc tính thông tin

```python
class UpdateService:
    """Điều khiển Updater.exe; mọi hàm đều không ném lỗi ra giao diện trừ khi ghi rõ."""

    def __init__(self, config: Optional[UpdateConfig], app_name_system: str,
                 updater: str = "Updater.exe") -> None:
        """`config` None = không có cấu hình (cập nhật tắt). `updater`: tên hoặc đường dẫn Updater.exe."""
        self.config = config                       # ◄ None khi không có tệp cấu hình hoặc tệp lỗi
        self.app_name_system = app_name_system     # ◄ tên của chính phần mềm này (APP_NAME_SYSTEM trong src/utils/constants.py)
        self._updater = updater                    # ◄ src/main.py truyền APP_UPDATER, tức "Updater.exe"

    # ------------------------------------------------------------------ thông tin
    @property                                      # ◄ decorator biến hàm thành thuộc tính chỉ đọc: viết service.updater_path, không có ()
    def updater_path(self) -> Path:
        """Updater.exe: đường dẫn tuyệt đối, hoặc tên tệp nằm trong thư mục cài đặt."""
        path = Path(self._updater)
        return path if path.is_absolute() else app_dir() / path   # ◄ tên tương đối thì ghép với thư mục cài đặt (cạnh tệp exe)

    @property
    def enabled(self) -> bool:
        """
        Chỉ cập nhật khi: chạy bản đóng gói, có Updater.exe, cấu hình đủ (server, exe_name) và tên
        phần mềm trong cấu hình khớp với phần mềm này.
        """
        # ◄ sáu điều kiện nối bằng "and"; Python dừng ở điều kiện sai đầu tiên,
        # ◄ nên is_file() (phải hỏi ổ đĩa) chỉ chạy khi năm điều kiện trước đã đúng
        return bool(is_frozen() and self.config and self.config.server and self.config.exe_name
                    and self.config.app_name == self.app_name_system
                    and self.updater_path.is_file())

    @property
    def current_version(self) -> str:
        """Phiên bản đang chạy (chuỗi rỗng nếu không có cấu hình)."""
        return self.config.current_version if self.config else ""
```

`enabled` là cái van chung của cả tính năng. Mọi hàm khác đều hỏi nó trước khi làm gì:

| Điều kiện | Vì sao cần |
|---|---|
| `is_frozen()` | Chạy mã nguồn trên máy lập trình thì không tự cập nhật |
| `self.config` | Không có hoặc không đọc được tệp cấu hình |
| `self.config.server`, `self.config.exe_name` | Cấu hình chưa điền đủ |
| `app_name == app_name_system` | Tệp cấu hình của phần mềm khác bị chép nhầm sang thì không tải nhầm gói của phần mềm đó |
| `updater_path.is_file()` | Bản cài không kèm `Updater.exe` |

Giá trị không được lưu lại: mỗi lần đọc `enabled` là một lần kiểm tra mới. `Updater.exe` bị xóa giữa chừng thì lần kiểm tra kế tiếp tự trả `False`.

### Dòng 144–162 — `staged_update()`: có gói nào đang chờ cài không

```python
    def staged_update(self) -> Optional[StagedUpdate]:
        """Bản mới đang chờ cài (đọc `.updates/staged.json` do Updater ghi), None nếu không có."""
        if not self.enabled:
            return None
        try:
            with open(app_dir() / UPDATES_DIR / "staged.json", encoding="utf-8-sig") as stream:
                staged = json.load(stream)
        except (OSError, ValueError):              # ◄ không có tệp (trường hợp thường gặp nhất) hoặc tệp hỏng: coi như không có gói chờ
            return None
        if not isinstance(staged, dict):
            return None
        latest = _parse_version(str(staged.get("version", "")))      # ◄ phiên bản của gói đang chờ
        current = _parse_version(self.current_version)               # ◄ phiên bản đang chạy
        if latest is None or current is None or latest <= current:   # ◄ số phiên bản hỏng, hoặc gói chờ không mới hơn bản đang chạy: bỏ qua
            return None
        # ◄ "or 0" đổi null hay chuỗi rỗng thành 0; gói đã cài hỏng đủ 3 lần thì không coi là đang chờ nữa
        if int(staged.get("attempts", 0) or 0) >= MAX_APPLY_ATTEMPTS:
            return None
        return StagedUpdate(version=str(latest), force_restart=bool(staged.get("force_restart")),
                            notes=str(staged.get("notes") or ""))
```

`staged.json` do hàm `stage()` trong `update_app/updater/stage.py` ghi ra sau khi tải và kiểm tra xong một gói:

```json
{
  "version": "1.5.0",
  "sha256": "<mã băm của gói>",
  "force_restart": false,
  "notes": "<ghi chú phát hành>",
  "attempts": 0,
  "package_file": "DucQuan-1.5.0.zip",
  "manifest_file": "DucQuan-1.5.0.json",
  "signature_file": "DucQuan-1.5.0.json.sig"
}
```

Phần mềm chính chỉ đọc bốn khóa `version`, `attempts`, `force_restart`, `notes` và **không** kiểm tra lại gói. Việc kiểm chữ ký và mã băm do Updater làm lại ngay trước khi cài (`load_verified_staged()`), nên ở đây chỉ cần trả lời nhanh câu hỏi "có gói chờ không".

Ba nơi gọi hàm: `run_stage()` (dòng 184), `apply_on_startup()` (dòng 252) và `App._install_update_on_exit()` trong `src/main.py`.

Cần biết: phép `int(...)` ở dòng 159 nằm ngoài khối `try`. Updater luôn ghi `attempts` là số nguyên, nhưng nếu tệp bị sửa tay thành một chuỗi không phải số thì hàm ném `ValueError`. `apply_on_startup()` được gọi trong `run_app()` mà không có `try` bao quanh, nên khi đó phần mềm không mở được cho tới khi xóa `.updates/staged.json`.

### Dòng 164–184 — `run_stage()`: tải ngầm bản mới

```python
    # ------------------------------------------------------------------ hành động
    def run_stage(self) -> Optional[StagedUpdate]:
        """
        Gọi `Updater.exe stage` và CHỜ nó xong. HÀM CHẶN - chỉ gọi trong luồng nền.
        Trả bản mới đang chờ cài (nếu có). Lỗi mạng... chỉ ghi log, không ném ra.
        """
        if not self.enabled:
            return None
        try:
            # ◄ subprocess.run chạy Updater và CHỜ tới khi nó kết thúc; cwd là thư mục cài đặt
            result = subprocess.run([str(self.updater_path), "stage"], cwd=str(app_dir()),
                                    creationflags=_CREATE_NO_WINDOW if os.name == "nt" else 0,   # ◄ không bật cửa sổ console
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,         # ◄ không nối luồng vào/ra nào với Updater
                                    stderr=subprocess.DEVNULL, timeout=STAGE_TIMEOUT_SECONDS,    # ◄ quá 30 phút: dừng Updater, ném TimeoutExpired
                                    check=False)                                                 # ◄ mã thoát khác 0 không ném lỗi; tự xét bên dưới
            # 0 = không có gì mới, 10 = có gói chờ cài, 3 = trình cập nhật khác đang chạy
            if result.returncode not in (0, 3, 10):
                logger.warning("Updater stage kết thúc với mã %s (xem .updates/logs/updater.log)",
                               result.returncode)
        except (OSError, subprocess.SubprocessError):   # ◄ không khởi chạy được Updater, hoặc hết thời gian (TimeoutExpired là lớp con của SubprocessError)
            logger.exception("Không chạy được Updater stage")
        return self.staged_update()                # ◄ Updater trả mã gì đi nữa, kết quả cuối cùng luôn lấy từ staged.json
```

Mã thoát của `Updater.exe stage` (khai báo trong `update_app/updater/errors.py`):

| Mã | Ý nghĩa | `run_stage()` xử lý |
|---|---|---|
| 0 | Không có bản mới | bình thường |
| 10 | Đã có gói chờ cài | bình thường |
| 3 | Một trình cập nhật khác đang chạy | bình thường, lượt sau thử lại |
| 2 | Cấu hình cập nhật lỗi | ghi cảnh báo vào log |
| 4 | Lỗi mạng, chữ ký, ghi tệp | ghi cảnh báo vào log |

**Vì sao kết quả lấy từ `staged.json` chứ không từ mã thoát.** Chỉ có một nguồn sự thật. Ví dụ lượt trước đã tải xong gói, lượt này mất mạng và Updater trả mã 4: gói cũ vẫn đang chờ và `staged_update()` vẫn báo đúng.

**Luồng chạy.** `App.get_information_from_server()` trong `src/main.py` đưa `run_stage` vào luồng nền bằng `self.ui.tasks.submit(...)`, kết quả được chuyển về luồng giao diện cho `_on_update_staged()`. Lịch gọi: lần đầu sau khi mở phần mềm 1 phút cộng thêm ngẫu nhiên 0–4 phút (để các máy mở cùng giờ không cùng tải một lúc), sau đó cứ 4 giờ một lần (`UPDATE_FIRST_CHECK_MS`, `UPDATE_CHECK_JITTER_MS`, `UPDATE_CHECK_INTERVAL_MS` trong `src/utils/constants.py`). Nếu lượt trước chưa xong thì lượt mới không được tạo. Gọi hàm này trên luồng giao diện sẽ làm cửa sổ đứng hình tới 30 phút.

### Dòng 186–203 — `spawn_apply()`: giao việc cài cho Updater

```python
    # ◄ dấu * buộc relaunch và app_args phải truyền theo tên: spawn_apply(relaunch=True, app_args=[...])
    def spawn_apply(self, *, relaunch: bool, app_args: Sequence[str] = ()) -> bool:
        """
        Mở `Updater.exe apply` tách rời, chờ phần mềm này thoát rồi cài.
        relaunch=True: Updater mở lại phần mềm (với `app_args`) sau khi xong, kể cả khi cài lỗi.
        Trả False nếu không mở được Updater.
        """
        command: List[str] = [str(self.updater_path), "apply"]
        for pid in _own_process_ids():
            command += ["--wait-pid", str(pid)]            # ◄ mỗi PID một cặp tham số: Updater chờ các tiến trình này thoát rồi mới thay tệp
        if relaunch:
            command += ["--relaunch", "--", *app_args]     # ◄ phần sau "--" được Updater chuyển nguyên cho phần mềm khi mở lại
        try:
            _spawn_detached(command, cwd=str(app_dir()))   # ◄ mở Updater rồi trở về ngay, không chờ nó
        except OSError:
            logger.exception("Không mở được Updater để cài bản mới")
            return False
        logger.info("Đã giao cho Updater cài bản mới (mở lại phần mềm: %s)", relaunch)
        return True
```

Hàm chỉ **mở** Updater rồi trở về; việc cài diễn ra sau khi phần mềm đã thoát. Vì vậy nơi gọi phải tự thoát ngay sau khi nhận `True`. Ba nơi gọi trong `src/main.py`:

| Nơi gọi | `relaunch` | Sau đó |
|---|---|---|
| `apply_on_startup()` (qua `run_app()`) | `True` | `run_app()` trả 0, phần mềm thoát trước khi mở giao diện |
| `App.restart_for_update()` | `True`, kèm `sys.argv[1:]` | đặt `_update_handed_off = True` rồi `on_closing(force_close=True)` |
| `App._install_update_on_exit()` | `False` | phần mềm vốn đang thoát; lần mở sau là bản mới |

Phía Updater (`_cmd_apply()` trong `update_app/updater/cli.py`), lệnh `apply` làm lần lượt: chờ các PID thoát và chờ tệp exe hết bị dùng (tối đa 180 giây), kiểm tra lại gói, thay tệp có sao lưu, chạy thử `<exe> --update-self-test`, rồi chốt. Có `--relaunch` thì Updater luôn mở lại phần mềm, kể cả khi cài lỗi; lúc đó nó mở bản cũ kèm cờ `--skip-update`.

### Dòng 206–220 — `_own_process_ids()`: những PID Updater phải chờ

```python
def _own_process_ids() -> List[int]:
    """
    PID cần chờ thoát. Bản PyInstaller một tệp chạy 2 tiến trình cùng exe (trình khởi chạy + Python):
    chờ cả hai để Updater không thay tệp khi trình khởi chạy còn đang dọn dẹp.
    """
    pids = [os.getpid()]                           # ◄ PID của chính tiến trình Python này
    if is_frozen():
        try:
            # ◄ nhập muộn: chỉ bản đóng gói mới cần psutil, và thiếu thư viện cũng không làm hỏng việc cập nhật
            import psutil  # pylint: disable=import-outside-toplevel
            parent = psutil.Process(os.getppid())  # ◄ tiến trình cha, tức tiến trình đã sinh ra tiến trình này
            # ◄ cha chạy cùng một tệp exe với mình: đó là trình khởi chạy của PyInstaller; normcase để so sánh không phân biệt hoa/thường
            if os.path.normcase(parent.exe()) == os.path.normcase(sys.executable):
                pids.append(parent.pid)
        except Exception:  # pylint: disable=broad-except
            pass                                   # ◄ không đọc được tiến trình cha: chỉ chờ PID của chính mình
    return pids
```

Bản exe "một tệp" của PyInstaller chạy thành hai tiến trình cùng tên. Tiến trình đầu là trình khởi chạy: nó giải nén thư viện ra thư mục tạm rồi sinh tiến trình thứ hai chạy Python. Khi Python thoát, trình khởi chạy còn phải xóa thư mục tạm, và trong lúc đó tệp exe vẫn bị khóa. Chờ cả hai PID giúp Updater không thay tệp quá sớm.

`except Exception` bắt rộng có chủ ý: đây chỉ là bước tối ưu. Phía Updater còn một lớp bảo vệ nữa (`_wait_until_closed()` thử mở tệp exe để ghi cho tới khi mở được), nên thiếu PID của tiến trình cha không gây hỏng tệp.

### Dòng 223–234 — `_spawn_detached()`: mở chương trình sống độc lập

```python
def _spawn_detached(command: Sequence[str], cwd: str) -> None:
    """Mở chương trình chạy độc lập: phần mềm này thoát thì chương trình kia vẫn chạy tiếp."""
    # ◄ close_fds=True: tiến trình con không thừa hưởng các tệp đang mở; ba luồng chuẩn được nối vào DEVNULL (bỏ đi)
    kwargs = {"cwd": cwd, "close_fds": True, "stdin": subprocess.DEVNULL,
              "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name != "nt":
        # ◄ hệ điều hành khác Windows: start_new_session=True đưa tiến trình con sang phiên riêng
        subprocess.Popen(list(command), start_new_session=True, **kwargs)  # pylint: disable=consider-using-with
        return
    flags = _DETACHED_PROCESS | _CREATE_NEW_PROCESS_GROUP   # ◄ gộp hai cờ bằng phép OR bit
    try:
        # ◄ lần 1: thêm cờ tách khỏi Job object. Popen khác subprocess.run ở chỗ KHÔNG chờ tiến trình con kết thúc
        subprocess.Popen(list(command), creationflags=flags | _CREATE_BREAKAWAY_FROM_JOB, **kwargs)  # pylint: disable=consider-using-with
    except OSError:
        # ◄ lần 2: job không cho phép tách nên Windows từ chối tạo tiến trình; thử lại không có cờ đó
        subprocess.Popen(list(command), creationflags=flags, **kwargs)  # pylint: disable=consider-using-with
```

So với `run_stage()`: ở đó phần mềm cần kết quả nên dùng `subprocess.run` và chờ. Ở đây phần mềm sắp thoát và Updater phải sống tiếp, nên dùng `subprocess.Popen` và không giữ lại đối tượng tiến trình.

Nếu lần thử thứ hai cũng lỗi, `OSError` đi lên `spawn_apply()`, hàm đó ghi log và trả `False`. Phần mềm khi ấy tiếp tục chạy (hoặc thoát) như không có bản cập nhật; gói vẫn nằm chờ cho lần sau.

### Dòng 237–256 — `pop_skip_update_flag()` và `apply_on_startup()`: lúc khởi động

```python
def pop_skip_update_flag(argv: List[str]) -> bool:
    """Gỡ cờ SKIP_UPDATE_FLAG khỏi argv (tại chỗ). True nếu có cờ."""
    found = SKIP_UPDATE_FLAG in argv               # ◄ ghi nhớ kết quả trước khi gỡ
    while SKIP_UPDATE_FLAG in argv:                # ◄ lặp để gỡ hết nếu cờ lỡ xuất hiện nhiều lần
        argv.remove(SKIP_UPDATE_FLAG)              # ◄ sửa thẳng vào danh sách được truyền vào (src/main.py truyền sys.argv)
    return found


def apply_on_startup(service: UpdateService, app_args: Sequence[str], skip: bool) -> bool:
    """
    Gọi lúc khởi động, TRƯỚC khi dựng giao diện. Có gói chờ thì giao cho Updater cài + mở lại và
    trả True (phần mềm phải thoát ngay). `skip`=True khi Updater vừa cài lỗi và mở lại phần mềm.
    """
    if skip or not service.enabled:                # ◄ vừa được Updater mở lại sau một lần cài lỗi, hoặc cập nhật đang tắt: khởi động bình thường
        return False
    staged = service.staged_update()
    if staged is None:
        return False                               # ◄ không có gói chờ
    logger.info("Có bản %s đang chờ: cài trước khi mở phần mềm", staged.version)
    return service.spawn_apply(relaunch=True, app_args=app_args)   # ◄ True: đã giao cho Updater, nơi gọi phải thoát ngay
```

Thứ tự trong `run_app()` của `src/main.py`:

1. `skip_update = pop_skip_update_flag(sys.argv)` chạy đầu tiên.
2. Kiểm tra chỉ có một phiên đang chạy, bật logging.
3. `apply_on_startup(_load_update_service(), sys.argv[1:], skip=skip_update)`; nếu trả `True` thì `run_app()` trả 0 và phần mềm thoát trước khi mở giao diện hay kết nối CSDL.

**Vì sao phải gỡ cờ khỏi `sys.argv`.** `App.restart_for_update()` chuyển `sys.argv[1:]` cho Updater để phần mềm được mở lại với đúng tham số cũ. Nếu `--skip-update` còn nằm trong `sys.argv`, nó sẽ được truyền tiếp sang lần mở lại sau, và lần ấy lại bỏ qua việc cài dù không còn lý do.

**Cờ `--skip-update` chống vòng lặp thế nào.** Không có nó: phần mềm khởi động, thấy gói chờ, giao cho Updater rồi thoát; Updater cài lỗi, mở lại phần mềm; phần mềm lại thấy gói chờ và lại thoát, lặp mãi. Có cờ: lần mở lại sau khi cài lỗi đi thẳng vào giao diện. Gói vẫn nằm chờ và sẽ được thử lại khi phần mềm thoát hoặc ở lần khởi động kế tiếp, cho tới khi `attempts` chạm `MAX_APPLY_ATTEMPTS`.

### Dòng 259–275 — `run_self_test()`: tự kiểm tra bản build

```python
def run_self_test(resources: Iterable[str], loaders: Iterable[Callable[[], object]] = ()) -> int:
    """
    Kiểm tra nhanh bản build (gọi khi phần mềm được mở với SELF_TEST_FLAG). KHÔNG mở giao diện.
    - `resources`: đường dẫn tương đối các tệp bắt buộc phải có (ảnh, icon...).
    - `loaders`: các hàm nạp trang "lười" (frame_loader) - gọi thử để chắc mọi module được đóng gói.
    Việc import mã nguồn chính đã diễn ra khi nạp main.py, nên tới được đây là phần lớn đã ổn.
    Trả 0 nếu đạt, 1 nếu thiếu thứ gì (in lý do ra stderr nếu có console).
    """
    # ◄ list comprehension: mỗi tài nguyên không tìm thấy sinh ra một dòng báo thiếu
    problems = [f"Thiếu tài nguyên: {item}" for item in resources if find_resource(item) is None]
    for loader in loaders:
        try:
            loader()                               # ◄ gọi hàm nạp trang: việc này import module của trang, thiếu module nào sẽ lộ ra ngay
        except Exception as exc:  # pylint: disable=broad-except
            # ◄ getattr(loader, '__name__', loader) lấy tên hàm nếu có; {exc!r} in cả loại lỗi lẫn nội dung
            problems.append(f"Không nạp được trang ({getattr(loader, '__name__', loader)}): {exc!r}")
    if problems and sys.stderr is not None:        # ◄ bản exe không có console thì stderr là None: không in được
        print("\n".join(problems), file=sys.stderr)
    return 1 if problems else 0                    # ◄ mã thoát 0 = đạt, 1 = không đạt; Updater dựa vào mã này
```

Khối `if __name__ == "__main__"` của `src/main.py` xét cờ này trước mọi thứ khác: thấy `--update-self-test` thì gọi `sys.exit(run_self_test(resources=..., loaders=...))`. `resources` là các đường dẫn ảnh trong `IMAGE` (`src/utils/constants.py`), `loaders` là các `frame_loader` của những mục điều hướng. Lần chạy này không mở cửa sổ, không kiểm tra phiên đang chạy, không kết nối CSDL.

Phía Updater, hàm `run_self_test()` trong `update_app/updater/apply.py` chạy `<exe> --update-self-test` ẩn, chờ tối đa 120 giây. Mã thoát khác 0 hoặc quá thời gian thì Updater trả lại các tệp của bản cũ và đánh dấu phiên bản mới là hỏng để không tải lại. Hai loại lỗi bị chặn ở đây là hai lỗi hay gặp nhất của một bản build: quên đóng gói một module, và thiếu tệp ảnh.

Muốn xem lý do không đạt, chạy `python src\main.py --update-self-test` trong cửa sổ dòng lệnh: các dòng "Thiếu tài nguyên..." hay "Không nạp được trang..." được in ra `stderr`. Lần chạy đó kiểm tra trên cây mã nguồn, không phải trên bản đã đóng gói. Với bản exe không có console, lý do không được in ra đâu cả; log của Updater chỉ ghi "Chạy thử bản mới thất bại (mã thoát 1)".

**Tóm tắt luồng chạy**

- Khởi động: `run_app()` gọi `pop_skip_update_flag()` rồi `apply_on_startup()`. Có gói chờ thì phần mềm mở `Updater.exe apply --wait-pid ... --relaunch -- <tham số>` và thoát ngay; Updater cài xong mở lại phần mềm.
- Đang chạy: sau 1–5 phút, rồi cứ 4 giờ một lần, `App.get_information_from_server()` chạy `run_stage()` trên luồng nền. `Updater.exe stage` tải gói mới vào `.updates/` và ghi `staged.json`.
- Gói thường: `_on_update_staged()` chỉ ghi log. Khi người dùng thoát, `_install_update_on_exit()` gọi `spawn_apply(relaunch=False)`; lần mở sau là bản mới.
- Gói `force_restart`: phần mềm báo người dùng, 2 phút sau `restart_for_update()` gọi `spawn_apply(relaunch=True, app_args=sys.argv[1:])` rồi tự đóng.
- Sau khi thay tệp, Updater chạy `<exe> --update-self-test`. `run_self_test()` trả 0 thì bản mới được chốt; khác 0 thì Updater trả lại bản cũ.
- Cài lỗi mà đã hứa mở lại: Updater mở bản cũ kèm `--skip-update`, `apply_on_startup()` bỏ qua, phần mềm vào giao diện bình thường.

**Lưu ý khi sửa tệp này**

- `UPDATES_DIR`, `SKIP_UPDATE_FLAG`, `SELF_TEST_FLAG`, `MAX_APPLY_ATTEMPTS` phải trùng với giá trị tương ứng trong `update_app/updater/`. Đổi một phía mà quên phía kia thì phần mềm và Updater không còn hiểu nhau, và lỗi chỉ lộ ra trên máy người dùng.
- `run_stage()` là hàm chặn, có thể kéo dài tới 30 phút. Chỉ gọi qua luồng nền như `get_information_from_server()` đang làm.
- Một gói chỉ thôi "đang chờ" khi đã cài xong hoặc khi `attempts` đủ 3. Updater chỉ tăng `attempts` khi việc thay tệp thất bại. Nếu nó bỏ cuộc vì tệp exe còn bị một bản khác của phần mềm giữ (phiên Windows khác, hoặc nhiều người chạy chung một thư mục cài đặt), `attempts` giữ nguyên. Khi đó mỗi lần khởi động `apply_on_startup()` lại giao cho Updater, và người dùng phải chờ hết thời gian chờ của Updater (180 giây) mới thấy phần mềm mở lại.
- Dòng 159 chuyển `attempts` sang số nguyên ngoài khối `try`. Nếu sửa hàm, nên đưa phép chuyển này vào trong xử lý lỗi để một tệp `staged.json` hỏng không chặn việc khởi động.
