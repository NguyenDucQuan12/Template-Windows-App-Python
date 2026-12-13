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
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import List, Optional, Sequence

from updater import __version__, apply as applying, stage as staging
from updater.config import Context, load_context, default_install_dir, WORK_DIR_NAME
from updater.errors import (EXIT_BUSY, EXIT_CONFIG, EXIT_FAILED, EXIT_OK, EXIT_ROLLED_BACK,
                            EXIT_UPDATE, BusyError, ConfigError, UpdateError)
from updater.fsutil import ensure_work_dir, read_json
from updater.winapi import updater_lock, wait_for_exit

logger = logging.getLogger("updater")

# Phần mềm chính nhận cờ này thì KHÔNG cố cài gói chờ lúc khởi động (tránh vòng lặp khi cài lỗi)
SKIP_UPDATE_FLAG = "--skip-update"
COMMANDS = ("stage", "check", "status", "apply", "update", "rollback")


def _setup_logging(install_dir: Path, verbose: bool) -> None:
    """Ghi log vào .updates/logs/updater.log (xoay vòng 1 MB x 3 tệp) và ra stderr nếu có console."""
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(process)d] %(levelname)s %(name)s: %(message)s")
    try:
        log_dir = ensure_work_dir(install_dir / WORK_DIR_NAME) / "logs"
        log_dir.mkdir(exist_ok=True)
        handler = RotatingFileHandler(log_dir / "updater.log", maxBytes=1_000_000, backupCount=3,
                                      encoding="utf-8")
        handler.setFormatter(fmt)
        root.addHandler(handler)
    except OSError:
        pass    # Không ghi được log thì vẫn cập nhật bình thường
    if sys.stderr is not None:   # Bản đóng gói không có console thì stderr = None
        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(fmt)
        root.addHandler(console)


def _build_parser() -> argparse.ArgumentParser:
    """Khai báo các lệnh con và tùy chọn dòng lệnh (xem docstring đầu tệp)."""
    parser = argparse.ArgumentParser(prog="Updater", description="Trình cập nhật tự động")
    parser.add_argument("--install-dir", type=Path, default=None)
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("stage", help="Kiểm tra và tải ngầm bản mới")
    sub.add_parser("check", help="Chỉ kiểm tra, in bản mới nhất")
    sub.add_parser("status", help="In trạng thái cập nhật trên máy này")
    for name in ("apply", "update", "rollback"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--wait-pid", type=int, action="append", default=[],
                         help="Chờ tiến trình này thoát trước khi thay tệp (lặp lại được)")
        cmd.add_argument("--wait-timeout", type=float, default=180.0)
        cmd.add_argument("--relaunch", action="store_true", help="Mở lại phần mềm sau khi xong")
        cmd.add_argument("--health-seconds", type=float, default=20.0)
    return parser


def _split_app_args(argv: Sequence[str]) -> tuple[List[str], List[str]]:
    """Phần sau `--` là tham số chuyển nguyên cho phần mềm khi mở lại."""
    argv = list(argv)
    if "--" in argv:
        index = argv.index("--")
        return argv[:index], argv[index + 1:]
    return argv, []


def _wait_until_closed(ctx: Context, pids: Sequence[int], timeout: float) -> None:
    """
    Chờ các tiến trình được chỉ định thoát, rồi chờ tệp exe hết bị dùng (phòng khi phần mềm đang
    chạy ở phiên khác, hoặc bản cũ mở Updater.exe mà không truyền --wait-pid).
    Windows cho phép ĐỔI TÊN exe đang chạy nên phải tự kiểm tra bằng cách mở để ghi.
    """
    deadline = time.monotonic() + timeout
    for pid in pids:
        if not wait_for_exit(pid, max(deadline - time.monotonic(), 0)):
            raise BusyError(f"Phần mềm (pid {pid}) chưa thoát sau {timeout:.0f} giây")
    exe = ctx.exe_path
    while exe.exists():
        try:
            with open(exe, "r+b"):
                return
        except PermissionError:
            if time.monotonic() >= deadline:
                raise BusyError(f"{exe.name} vẫn đang chạy") from None
            time.sleep(0.5)
        except OSError:
            return


def _cmd_apply(ctx: Context, args, app_args: List[str], *, stage_first: bool) -> int:
    """
    Lệnh `apply` (cài gói đang chờ) và `update` (stage_first=True: tải rồi cài ngay).

    Đã yêu cầu mở lại phần mềm (--relaunch / update) thì LUÔN mở lại, kể cả khi lỗi: người dùng
    không bao giờ bị bỏ lại với phần mềm đã tắt.
    """
    relaunch = args.relaunch or args.command in (None, "update")
    relaunched = False
    try:
        # Chờ tối đa 10 phút nếu một lượt tải ngầm đang chạy dở
        with updater_lock(ctx.config.app_name, wait_seconds=600):
            if stage_first:
                staging.stage(ctx)
            _wait_until_closed(ctx, args.wait_pid, args.wait_timeout)
            result = applying.apply_staged(
                ctx, relaunch_args=app_args if relaunch else None,
                health_seconds=args.health_seconds)
            if result == "nothing":
                return EXIT_OK
            relaunched = relaunch
            return EXIT_UPDATE if result == "applied" else EXIT_ROLLED_BACK
    except BusyError as exc:
        logger.warning("Chưa cập nhật được: %s", exc)
        return EXIT_BUSY
    except UpdateError as exc:
        logger.error("Cập nhật thất bại: %s", exc)
        return EXIT_FAILED
    except Exception:  # pylint: disable=broad-except
        logger.exception("Lỗi không mong đợi khi cập nhật")
        return EXIT_FAILED
    finally:
        # Đã hứa mở lại phần mềm thì luôn mở lại, kể cả khi cập nhật lỗi
        if relaunch and not relaunched:
            _relaunch_old(ctx, app_args)


def _relaunch_old(ctx: Context, app_args: List[str]) -> None:
    """Mở lại phần mềm (bản đang có) kèm cờ --skip-update để nó không cố cài lại ngay -> tránh vòng lặp."""
    try:
        applying.launch_app(ctx, [SKIP_UPDATE_FLAG, *app_args])
    except OSError:
        logger.exception("Không mở lại được phần mềm")


def _cmd_rollback(ctx: Context, args, app_args: List[str]) -> int:
    """Lệnh `rollback`: quay về phiên bản liền trước và không tự tải lại phiên bản vừa gỡ."""
    try:
        with updater_lock(ctx.config.app_name, wait_seconds=60):
            _wait_until_closed(ctx, args.wait_pid, args.wait_timeout)
            applying.recover_interrupted(ctx)
            previous = read_json(ctx.previous_dir / applying.JOURNAL, {}) or {}
            applying.rollback(ctx)
            # Không tự tải lại đúng phiên bản vừa gỡ
            if previous.get("to_version"):
                staging.mark_bad(ctx, str(previous["to_version"]))
            staging.clear_staged(ctx)
        return EXIT_OK
    except (UpdateError, OSError) as exc:
        logger.error("Không quay lại được: %s", exc)
        return EXIT_FAILED
    finally:
        if args.relaunch:
            _relaunch_old(ctx, app_args)


def _cmd_stage(ctx: Context) -> int:
    """Lệnh `stage` (phần mềm chính gọi định kỳ): tải ngầm bản mới. Mã 10 = có gói chờ cài."""
    try:
        # Không chờ: nếu đang có trình cập nhật khác chạy thì lượt này bỏ qua
        with updater_lock(ctx.config.app_name, wait_seconds=0):
            applying.recover_interrupted(ctx)
            return EXIT_UPDATE if staging.stage(ctx) else EXIT_OK
    except BusyError:
        return EXIT_BUSY
    except (UpdateError, OSError) as exc:
        logger.error("Kiểm tra/tải bản mới thất bại: %s", exc)
        return EXIT_FAILED


def _cmd_check(ctx: Context) -> int:
    """Lệnh `check`: chỉ hỏi máy chủ có bản mới không, in bản kê khai (không tải)."""
    try:
        manifest = staging.check(ctx)
    except (UpdateError, OSError) as exc:
        print(f"Lỗi: {exc}")
        return EXIT_FAILED
    if manifest is None:
        print(f"Đang dùng bản mới nhất: {ctx.config.current_version}")
        return EXIT_OK
    print(json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2))
    return EXIT_UPDATE


def _cmd_status(ctx: Context) -> int:
    """Lệnh `status`: in trạng thái cập nhật trên máy này dạng JSON (dùng khi xử lý sự cố)."""
    previous = read_json(ctx.previous_dir / applying.JOURNAL, {}) or {}
    print(json.dumps({
        "install_dir": str(ctx.install_dir),
        "app_name": ctx.config.app_name,
        "installed_version": ctx.config.current_version,
        "server": ctx.config.server,
        "signed": bool(ctx.config.public_key),
        "staged": staging.read_staged(ctx),
        "rollback_available_to": previous.get("from_version"),
        "bad_versions": sorted(staging.bad_versions(ctx)),
    }, ensure_ascii=False, indent=2))
    return EXIT_OK


def _force_utf8_output() -> None:
    """Console Windows mặc định cp1252/cp437: in tiếng Việt sẽ lỗi nếu không chuyển sang UTF-8."""
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Điểm vào dòng lệnh; trả mã thoát (xem updater/errors.py)."""
    _force_utf8_output()
    own_args, app_args = _split_app_args(sys.argv[1:] if argv is None else argv)
    parser = _build_parser()
    if not any(arg in COMMANDS for arg in own_args):
        own_args = [*own_args, "update"]      # Không có lệnh -> cập nhật ngay (tương thích bản cũ)
    args = parser.parse_args(own_args)

    install_dir = (args.install_dir or default_install_dir()).resolve()
    _setup_logging(install_dir, args.verbose)
    logger.info("Updater %s: %s (thư mục %s)", __version__, args.command, install_dir)
    try:
        ctx = load_context(install_dir)
    except ConfigError as exc:
        logger.error("%s", exc)
        return EXIT_CONFIG

    if args.command == "stage":
        return _cmd_stage(ctx)
    if args.command == "check":
        return _cmd_check(ctx)
    if args.command == "status":
        return _cmd_status(ctx)
    if args.command == "rollback":
        return _cmd_rollback(ctx, args, app_args)
    return _cmd_apply(ctx, args, app_args, stage_first=args.command == "update")
