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
from __future__ import annotations

import argparse
import logging
import os
import sys
from dataclasses import replace
from pathlib import Path
from typing import List, Optional, Sequence

from updater import apply as applying, source, stage as staging
from updater.config import Context, UpdateConfig, load_config
from updater.errors import EXIT_BUSY, EXIT_CONFIG, EXIT_FAILED, EXIT_OK, BusyError, ConfigError, UpdateError
from updater.fsutil import remove_tree
from updater.manifest import Manifest
from updater.winapi import updater_lock

# Nhỏ hơn mọi phiên bản thật: cài lại đúng bản đang có vẫn được (sửa bản cài bị hỏng/thiếu tệp)
NOT_INSTALLED = "0.dev0"


def bundled_config() -> UpdateConfig:
    """Cấu hình đóng sẵn trong exe. Chạy từ mã nguồn thì đọc data/update_information.json của dự án."""
    return load_config(Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2])))


def choose_source(explicit: str, exe_dir: Path, config: UpdateConfig) -> str:
    """Thư mục/URL chứa latest.json (thứ tự ưu tiên: xem docstring đầu tệp)."""
    if explicit:
        return explicit
    if (exe_dir / "latest.json").is_file():
        return str(exe_dir)
    return source.join(config.server, config.app_name)


def _require_closed(exe: Path) -> None:
    """Windows cho đổi tên exe đang chạy, nên phải tự kiểm tra bằng cách mở để ghi."""
    try:
        with open(exe, "r+b"):
            pass
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise BusyError(f"{exe.name} đang chạy. Hãy đóng hẳn phần mềm (chuột phải biểu tượng ở khay hệ "
                        "thống, chọn 'Đóng chương trình') rồi chạy lại trình cài đặt.") from exc


def install(config: UpdateConfig, install_dir: Path, release_dir: str) -> Manifest:
    """
    Tải bản mới nhất từ `release_dir`, kiểm chữ ký rồi cài vào `install_dir`. Cài đè lên bản đang có cũng
    được: lỗi giữa chừng thì tệp cũ được trả lại. Ném UpdateError/OSError nếu không cài được.
    """
    ctx = Context(install_dir=install_dir, config=replace(config, current_version=NOT_INSTALLED),
                  release_dir=release_dir)
    with updater_lock(config.app_name, wait_seconds=60):
        fresh = not install_dir.exists()    # Xét khi đã giữ khóa: không xóa nhầm thư mục của lần cài khác
        try:
            _require_closed(ctx.exe_path)
            applying.recover_interrupted(ctx)
            # Người dùng chủ động cài lại: thử cả phiên bản từng bị đánh dấu lỗi trên máy này
            ctx.bad_versions_file.unlink(missing_ok=True)
            manifest = staging.stage(ctx)
            if manifest is None or applying.apply_staged(ctx) != "applied":
                raise UpdateError("Nơi phát hành không có bản nào cài được")
            # Không giữ bản sao để rollback: "bản trước" của lần cài đầu là thư mục trống
            remove_tree(ctx.previous_dir)
            return manifest
        except BaseException:
            if fresh:
                remove_tree(install_dir)    # Thư mục do chính lần cài này tạo ra
            raise


def shortcut_folders(desktop: bool) -> List[Path]:
    """Start Menu, và Desktop nếu `desktop` (đúng cả khi Desktop được chuyển sang OneDrive)."""
    from win32com.shell import shell  # pylint: disable=import-outside-toplevel,import-error
    folders = [shell.FOLDERID_Programs] + ([shell.FOLDERID_Desktop] if desktop else [])
    return [Path(shell.SHGetKnownFolderPath(folder, 0, None)) for folder in folders]


def create_shortcut(link: Path, target: Path) -> None:
    """Tạo lối tắt .lnk trỏ tới `target` (nhận đường dẫn có dấu tiếng Việt)."""
    import pythoncom  # pylint: disable=import-outside-toplevel,import-error
    from win32com.shell import shell  # pylint: disable=import-outside-toplevel,import-error
    item = pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER,
                                      shell.IID_IShellLink)
    item.SetPath(str(target))
    item.SetWorkingDirectory(str(target.parent))
    item.QueryInterface(pythoncom.IID_IPersistFile).Save(str(link), 0)


def _add_shortcuts(app_name: str, exe: Path, desktop: bool) -> None:
    """Lỗi tạo lối tắt không làm hỏng việc cài: chỉ báo để người dùng tự tạo."""
    try:
        for folder in shortcut_folders(desktop):
            create_shortcut(folder / f"{app_name}.lnk", exe)
    except Exception as exc:  # pylint: disable=broad-except
        print(f"Không tạo được lối tắt ({exc}). Mở phần mềm tại: {exe}")


def _parse_args(argv: Optional[Sequence[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Cài đặt phần mềm cho máy này (không cần quyền admin)")
    parser.add_argument("--source", default="", help="Thư mục hoặc URL chứa latest.json")
    parser.add_argument("--install-dir", type=Path, help=r"Mặc định: %%LOCALAPPDATA%%\Programs\<tên phần mềm>")
    parser.add_argument("--no-desktop-shortcut", action="store_true", help="Không tạo biểu tượng ngoài Desktop")
    parser.add_argument("--no-shortcuts", action="store_true", help="Không tạo biểu tượng nào")
    parser.add_argument("--no-start", action="store_true", help="Cài xong không mở phần mềm")
    parser.add_argument("--quiet", action="store_true", help="Lỗi thì thoát luôn, không chờ nhấn Enter")
    return parser.parse_args(argv)


def _run(args: argparse.Namespace) -> int:
    config = bundled_config()
    exe_dir = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    release_dir = choose_source(args.source, exe_dir, config)
    install_dir = args.install_dir or Path(os.environ["LOCALAPPDATA"], "Programs", config.app_name)
    install_dir = install_dir.resolve()
    print(f"Nơi tải : {release_dir}\nCài vào : {install_dir}\nĐang tải và cài {config.app_name}, vui lòng chờ...")

    manifest = install(config, install_dir, release_dir)
    installed = Context(install_dir=install_dir, config=load_config(install_dir))
    print(f"Đã cài {manifest.app_name} {manifest.version}.")
    if not args.no_shortcuts:
        _add_shortcuts(config.app_name, installed.exe_path, not args.no_desktop_shortcut)
    if not args.no_start:
        applying.launch_app(installed, [])
    return EXIT_OK


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Điểm vào của Setup.exe; trả mã thoát như Updater (xem updater/errors.py)."""
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    args = _parse_args(argv)
    try:
        return _run(args)
    except BusyError as exc:
        code, message = EXIT_BUSY, str(exc)
    except ConfigError as exc:
        code, message = EXIT_CONFIG, str(exc)
    except (UpdateError, OSError) as exc:
        code, message = EXIT_FAILED, str(exc)
    print(f"\nKHÔNG CÀI ĐƯỢC: {message}")
    if not args.quiet and sys.stdin is not None and sys.stdin.isatty():
        try:
            input("Nhấn Enter để đóng...")
        except EOFError:
            pass        # stdin là NUL (chạy từ GPO...): Windows vẫn coi là bàn phím
    return code


if __name__ == "__main__":
    sys.exit(main())
