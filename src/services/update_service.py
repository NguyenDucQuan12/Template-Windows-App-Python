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
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Sequence

from packaging import version

from core.paths import app_dir, app_file, find_resource, is_frozen

logger = logging.getLogger(__name__)

# Thư mục làm việc của Updater.exe trong thư mục cài đặt (xem update_app/updater/config.py)
UPDATES_DIR = ".updates"
# Updater mở lại phần mềm kèm cờ này khi cài lỗi, để phần mềm không cố cài lại -> tránh vòng lặp
SKIP_UPDATE_FLAG = "--skip-update"
# Updater chạy phần mềm với cờ này ngay sau khi thay tệp để kiểm tra bản mới chạy được hay không
# (phải giống SELF_TEST_FLAG trong update_app/updater/apply.py)
SELF_TEST_FLAG = "--update-self-test"
# Một lượt tải ngầm dài nhất (mạng chậm)
STAGE_TIMEOUT_SECONDS = 30 * 60
MAX_APPLY_ATTEMPTS = 3

# Cờ tạo tiến trình trên Windows: không hiện cửa sổ console, tách hẳn khỏi phần mềm (phần mềm thoát
# thì Updater vẫn chạy tiếp), thoát khỏi Job object nếu phần mềm được mở trong một job.
_CREATE_NO_WINDOW = 0x08000000
_DETACHED_PROCESS = 0x00000008
_CREATE_NEW_PROCESS_GROUP = 0x00000200
_CREATE_BREAKAWAY_FROM_JOB = 0x01000000


@dataclass(frozen=True)
class UpdateConfig:
    """Thông tin cập nhật đọc từ tệp data/update_information.json."""
    app_name: str
    current_version: str
    server: str
    exe_name: str = ""


@dataclass(frozen=True)
class StagedUpdate:
    """Bản mới đã được Updater tải và kiểm tra xong, đang chờ cài."""
    version: str
    force_restart: bool = False
    notes: str = ""


def load_update_config(relative_path: str) -> Optional[UpdateConfig]:
    """
    Đọc cấu hình cập nhật.
    - Ưu tiên tệp nằm trong thư mục cài đặt (gói cập nhật mang theo tệp này với phiên bản mới),
      nếu không có thì dùng bản đi kèm chương trình.
    - Trả None nếu không có tệp. Ném ValueError/OSError nếu tệp sai định dạng hoặc không đọc được.
    """
    path = app_file(relative_path)
    if not path.is_file():
        path = find_resource(relative_path)
        if path is None:
            return None

    # utf-8-sig: tệp sửa bằng Notepad/PowerShell thường có BOM ở đầu
    with open(path, encoding="utf-8-sig") as stream:
        raw = json.load(stream)
    try:
        section = raw["Update_app"]
        values = (section["app_name"], section["current_version"], section["server"])
        exe_name = section.get("exe_name") or ""
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("Cấu hình cập nhật thiếu trường bắt buộc") from exc
    if not all(isinstance(value, str) for value in (*values, exe_name)):
        raise ValueError("Cấu hình cập nhật phải chứa chuỗi")
    return UpdateConfig(*values, exe_name=exe_name)


def _parse_version(text: str) -> Optional[version.Version]:
    """Đọc số phiên bản (PEP 440); sai định dạng thì trả None thay vì ném lỗi."""
    try:
        return version.parse(text)
    except (TypeError, version.InvalidVersion):
        return None


class UpdateService:
    """Điều khiển Updater.exe; mọi hàm đều không ném lỗi ra giao diện trừ khi ghi rõ."""

    def __init__(self, config: Optional[UpdateConfig], app_name_system: str,
                 updater: str = "Updater.exe") -> None:
        """`config` None = không có cấu hình (cập nhật tắt). `updater`: tên hoặc đường dẫn Updater.exe."""
        self.config = config
        self.app_name_system = app_name_system
        self._updater = updater

    # ------------------------------------------------------------------ thông tin
    @property
    def updater_path(self) -> Path:
        """Updater.exe: đường dẫn tuyệt đối, hoặc tên tệp nằm trong thư mục cài đặt."""
        path = Path(self._updater)
        return path if path.is_absolute() else app_dir() / path

    @property
    def enabled(self) -> bool:
        """
        Chỉ cập nhật khi: chạy bản đóng gói, có Updater.exe, cấu hình đủ (server, exe_name) và tên
        phần mềm trong cấu hình khớp với phần mềm này.
        """
        return bool(is_frozen() and self.config and self.config.server and self.config.exe_name
                    and self.config.app_name == self.app_name_system
                    and self.updater_path.is_file())

    @property
    def current_version(self) -> str:
        """Phiên bản đang chạy (chuỗi rỗng nếu không có cấu hình)."""
        return self.config.current_version if self.config else ""

    def staged_update(self) -> Optional[StagedUpdate]:
        """Bản mới đang chờ cài (đọc `.updates/staged.json` do Updater ghi), None nếu không có."""
        if not self.enabled:
            return None
        try:
            with open(app_dir() / UPDATES_DIR / "staged.json", encoding="utf-8-sig") as stream:
                staged = json.load(stream)
        except (OSError, ValueError):
            return None
        if not isinstance(staged, dict):
            return None
        latest = _parse_version(str(staged.get("version", "")))
        current = _parse_version(self.current_version)
        if latest is None or current is None or latest <= current:
            return None
        if int(staged.get("attempts", 0) or 0) >= MAX_APPLY_ATTEMPTS:
            return None
        return StagedUpdate(version=str(latest), force_restart=bool(staged.get("force_restart")),
                            notes=str(staged.get("notes") or ""))

    # ------------------------------------------------------------------ hành động
    def run_stage(self) -> Optional[StagedUpdate]:
        """
        Gọi `Updater.exe stage` và CHỜ nó xong. HÀM CHẶN - chỉ gọi trong luồng nền.
        Trả bản mới đang chờ cài (nếu có). Lỗi mạng... chỉ ghi log, không ném ra.
        """
        if not self.enabled:
            return None
        try:
            result = subprocess.run([str(self.updater_path), "stage"], cwd=str(app_dir()),
                                    creationflags=_CREATE_NO_WINDOW if os.name == "nt" else 0,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=STAGE_TIMEOUT_SECONDS,
                                    check=False)
            # 0 = không có gì mới, 10 = có gói chờ cài, 3 = trình cập nhật khác đang chạy
            if result.returncode not in (0, 3, 10):
                logger.warning("Updater stage kết thúc với mã %s (xem .updates/logs/updater.log)",
                               result.returncode)
        except (OSError, subprocess.SubprocessError):
            logger.exception("Không chạy được Updater stage")
        return self.staged_update()

    def spawn_apply(self, *, relaunch: bool, app_args: Sequence[str] = ()) -> bool:
        """
        Mở `Updater.exe apply` tách rời, chờ phần mềm này thoát rồi cài.
        relaunch=True: Updater mở lại phần mềm (với `app_args`) sau khi xong, kể cả khi cài lỗi.
        Trả False nếu không mở được Updater.
        """
        command: List[str] = [str(self.updater_path), "apply"]
        for pid in _own_process_ids():
            command += ["--wait-pid", str(pid)]
        if relaunch:
            command += ["--relaunch", "--", *app_args]
        try:
            _spawn_detached(command, cwd=str(app_dir()))
        except OSError:
            logger.exception("Không mở được Updater để cài bản mới")
            return False
        logger.info("Đã giao cho Updater cài bản mới (mở lại phần mềm: %s)", relaunch)
        return True


def _own_process_ids() -> List[int]:
    """
    PID cần chờ thoát. Bản PyInstaller một tệp chạy 2 tiến trình cùng exe (trình khởi chạy + Python):
    chờ cả hai để Updater không thay tệp khi trình khởi chạy còn đang dọn dẹp.
    """
    pids = [os.getpid()]
    if is_frozen():
        try:
            import psutil  # pylint: disable=import-outside-toplevel
            parent = psutil.Process(os.getppid())
            if os.path.normcase(parent.exe()) == os.path.normcase(sys.executable):
                pids.append(parent.pid)
        except Exception:  # pylint: disable=broad-except
            pass
    return pids


def _spawn_detached(command: Sequence[str], cwd: str) -> None:
    """Mở chương trình chạy độc lập: phần mềm này thoát thì chương trình kia vẫn chạy tiếp."""
    kwargs = {"cwd": cwd, "close_fds": True, "stdin": subprocess.DEVNULL,
              "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name != "nt":
        subprocess.Popen(list(command), start_new_session=True, **kwargs)  # pylint: disable=consider-using-with
        return
    flags = _DETACHED_PROCESS | _CREATE_NEW_PROCESS_GROUP
    try:
        subprocess.Popen(list(command), creationflags=flags | _CREATE_BREAKAWAY_FROM_JOB, **kwargs)  # pylint: disable=consider-using-with
    except OSError:
        subprocess.Popen(list(command), creationflags=flags, **kwargs)  # pylint: disable=consider-using-with


def pop_skip_update_flag(argv: List[str]) -> bool:
    """Gỡ cờ SKIP_UPDATE_FLAG khỏi argv (tại chỗ). True nếu có cờ."""
    found = SKIP_UPDATE_FLAG in argv
    while SKIP_UPDATE_FLAG in argv:
        argv.remove(SKIP_UPDATE_FLAG)
    return found


def apply_on_startup(service: UpdateService, app_args: Sequence[str], skip: bool) -> bool:
    """
    Gọi lúc khởi động, TRƯỚC khi dựng giao diện. Có gói chờ thì giao cho Updater cài + mở lại và
    trả True (phần mềm phải thoát ngay). `skip`=True khi Updater vừa cài lỗi và mở lại phần mềm.
    """
    if skip or not service.enabled:
        return False
    staged = service.staged_update()
    if staged is None:
        return False
    logger.info("Có bản %s đang chờ: cài trước khi mở phần mềm", staged.version)
    return service.spawn_apply(relaunch=True, app_args=app_args)


def run_self_test(resources: Iterable[str], loaders: Iterable[Callable[[], object]] = ()) -> int:
    """
    Kiểm tra nhanh bản build (gọi khi phần mềm được mở với SELF_TEST_FLAG). KHÔNG mở giao diện.
    - `resources`: đường dẫn tương đối các tệp bắt buộc phải có (ảnh, icon...).
    - `loaders`: các hàm nạp trang "lười" (frame_loader) - gọi thử để chắc mọi module được đóng gói.
    Việc import mã nguồn chính đã diễn ra khi nạp main.py, nên tới được đây là phần lớn đã ổn.
    Trả 0 nếu đạt, 1 nếu thiếu thứ gì (in lý do ra stderr nếu có console).
    """
    problems = [f"Thiếu tài nguyên: {item}" for item in resources if find_resource(item) is None]
    for loader in loaders:
        try:
            loader()
        except Exception as exc:  # pylint: disable=broad-except
            problems.append(f"Không nạp được trang ({getattr(loader, '__name__', loader)}): {exc!r}")
    if problems and sys.stderr is not None:
        print("\n".join(problems), file=sys.stderr)
    return 1 if problems else 0
