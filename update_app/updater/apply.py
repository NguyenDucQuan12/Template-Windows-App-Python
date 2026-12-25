"""
Bước 2 - CÀI gói đã tải (`Updater.exe apply`). Chạy khi phần mềm chính đã/đang thoát.

Cách thay tệp an toàn:
1. Giải nén gói vào `.updates/new` (cùng ổ đĩa với thư mục cài đặt).
2. Ghi NHẬT KÝ `.updates/backup/journal.json` liệt kê mọi tệp sẽ thay TRƯỚC khi đụng vào tệp nào.
3. Với từng tệp: đổi tên tệp cũ sang `.updates/backup/files/...` rồi đổi tên tệp mới vào chỗ.
   Đổi tên (không ghi đè) nên làm được cả với Updater.exe đang chạy, và không bao giờ có tệp ghi dở.
4. Lỗi giữa chừng -> khôi phục theo nhật ký. Mất điện giữa chừng -> lần chạy sau thấy nhật ký
   chưa xong và tự khôi phục (recover_interrupted).
5. Chạy thử bản mới (`<exe> --update-self-test`, nếu bản kê khai bật `self_test`): lỗi thì khôi
   phục ngay bản cũ và đánh dấu phiên bản đó là lỗi (không tải lại nữa).
6. Xong -> `backup` đổi thành `previous` (giữ một bản để `Updater.exe rollback`).
7. Nếu được yêu cầu mở lại phần mềm: theo dõi vài giây, phần mềm mới thoát với mã lỗi thì tự quay
   về bản cũ và đánh dấu phiên bản đó là lỗi.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
import zipfile
from pathlib import Path
from typing import List, Optional, Sequence

from updater import stage as staging
from updater.config import Context
from updater.errors import UpdateError, VerificationError
from updater.fsutil import (ensure_work_dir, read_json, remove_tree, retry, safe_relative,
                            write_json_atomic)
from updater.winapi import CREATE_NO_WINDOW, spawn_detached

logger = logging.getLogger(__name__)

JOURNAL = "journal.json"
FILES = "files"
MAX_UNPACKED_BYTES = 4 * 1024 ** 3     # Chặn "zip bomb": 4 GB sau giải nén là quá đủ
# Phần mềm chính nhận cờ này thì chỉ nạp mã + kiểm tra tài nguyên rồi thoát (mã 0 = ổn), không mở
# giao diện. Xem _run_update_self_test() trong src/main.py.
SELF_TEST_FLAG = "--update-self-test"
# Bản PyInstaller một tệp phải giải nén trước khi chạy: máy chậm có thể mất vài chục giây
SELF_TEST_TIMEOUT = 120


# ---------------------------------------------------------------------------
# Giải nén
# ---------------------------------------------------------------------------

def extract_package(package: Path, target: Path) -> List[str]:
    """Giải nén gói, trả danh sách tệp (đường dẫn tương đối dạng a/b.c)."""
    remove_tree(target)
    target.mkdir(parents=True)
    files: List[str] = []
    total = 0
    with zipfile.ZipFile(package) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            rel = safe_relative(info.filename)
            total += info.file_size
            if total > MAX_UNPACKED_BYTES:
                raise VerificationError("Gói giải nén quá lớn")
            destination = target.joinpath(*rel.parts)
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as src, open(destination, "wb") as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
            files.append(rel.as_posix())
    if not files:
        raise VerificationError("Gói cập nhật rỗng")
    return files


# ---------------------------------------------------------------------------
# Đổi chỗ tệp có nhật ký
# ---------------------------------------------------------------------------

def _install_path(ctx: Context, rel: str) -> Path:
    """Đường dẫn thật trong thư mục cài đặt của tệp `rel` (dạng a/b.c trong gói)."""
    return ctx.install_dir.joinpath(*rel.split("/"))


def _swap(ctx: Context, files: Sequence[str], from_version: str, to_version: str) -> None:
    """
    Thay toàn bộ tệp theo danh sách `files` (đã giải nén ở new_dir), có nhật ký để khôi phục.

    Thứ tự an toàn: ghi nhật ký (state=swapping) -> với từng tệp: chuyển tệp cũ vào backup rồi đưa tệp
    mới vào chỗ -> ghi nhật ký state=done. Mất điện ở bất kỳ đâu, recover_interrupted() biết phải làm gì.
    """
    backup = ctx.backup_dir
    remove_tree(backup)
    (backup / FILES).mkdir(parents=True)
    journal = {
        "state": "swapping",
        "from_version": from_version,
        "to_version": to_version,
        # Ghi trước toàn bộ kế hoạch: khôi phục chỉ cần đọc danh sách này
        "replaced": [rel for rel in files if _install_path(ctx, rel).exists()],
        "added": [rel for rel in files if not _install_path(ctx, rel).exists()],
    }
    write_json_atomic(backup / JOURNAL, journal)

    for rel in files:
        current = _install_path(ctx, rel)
        saved = backup.joinpath(FILES, *rel.split("/"))
        new = ctx.new_dir.joinpath(*rel.split("/"))
        if current.exists():
            saved.parent.mkdir(parents=True, exist_ok=True)
            retry(lambda c=current, s=saved: os.replace(c, s))
        current.parent.mkdir(parents=True, exist_ok=True)
        retry(lambda n=new, c=current: os.replace(n, c))

    journal["state"] = "done"
    write_json_atomic(backup / JOURNAL, journal)


def _undo(ctx: Context, snapshot: Path) -> None:
    """Đưa thư mục cài đặt về trạng thái trước khi cập nhật, theo nhật ký trong `snapshot`."""
    journal = read_json(snapshot / JOURNAL)
    if not isinstance(journal, dict):
        raise UpdateError(f"Không đọc được nhật ký trong {snapshot}")
    errors: List[str] = []
    for rel in journal.get("added", []):
        target = _install_path(ctx, rel)
        try:
            if target.exists():
                retry(target.unlink)
        except OSError as exc:
            errors.append(f"{rel}: {exc}")
    for rel in journal.get("replaced", []):
        saved = snapshot.joinpath(FILES, *rel.split("/"))
        if not saved.exists():
            continue    # Chưa kịp di chuyển -> tệp cũ vẫn nằm nguyên chỗ
        target = _install_path(ctx, rel)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                # Đổi tên tệp mới ra chỗ khác trước (đề phòng đang bị chạy) rồi mới đặt tệp cũ vào
                trash = ctx.work_dir / "trash" / f"{time.time_ns()}-{target.name}"
                trash.parent.mkdir(parents=True, exist_ok=True)
                retry(lambda t=target, d=trash: os.replace(t, d))
            retry(lambda s=saved, t=target: os.replace(s, t))
        except OSError as exc:
            errors.append(f"{rel}: {exc}")
    if errors:
        raise UpdateError("Khôi phục chưa trọn vẹn: " + "; ".join(errors))
    remove_tree(snapshot)
    remove_tree(ctx.work_dir / "trash")
    logger.info("Đã khôi phục về phiên bản %s", journal.get("from_version"))


def _finalize(ctx: Context) -> None:
    """Cập nhật đã xong: giữ bản sao làm `previous` cho lệnh rollback."""
    remove_tree(ctx.previous_dir)
    try:
        os.replace(ctx.backup_dir, ctx.previous_dir)
    except OSError:
        # previous cũ còn sót tệp bị khóa: không ảnh hưởng gì, chỉ mất khả năng rollback thủ công
        logger.warning("Không giữ được bản sao phiên bản cũ", exc_info=True)
        remove_tree(ctx.backup_dir)
    remove_tree(ctx.new_dir)
    remove_tree(ctx.work_dir / "trash")


def recover_interrupted(ctx: Context) -> None:
    """Gọi đầu mỗi lần chạy: hoàn tất/khôi phục lượt cập nhật bị ngắt (mất điện, bị tắt ngang)."""
    journal = read_json(ctx.backup_dir / JOURNAL)
    if not isinstance(journal, dict):
        remove_tree(ctx.backup_dir)
        return
    if journal.get("state") == "done":
        logger.info("Hoàn tất lượt cập nhật lên %s bị ngắt trước đó", journal.get("to_version"))
        _finalize(ctx)
    else:
        logger.warning("Lượt cập nhật lên %s bị ngắt giữa chừng -> khôi phục bản %s",
                       journal.get("to_version"), journal.get("from_version"))
        _undo(ctx, ctx.backup_dir)


# ---------------------------------------------------------------------------
# Chạy thử bản mới, mở lại phần mềm và theo dõi
# ---------------------------------------------------------------------------

def run_self_test(ctx: Context) -> bool:
    """
    Chạy `<exe> --update-self-test` ẩn và chờ kết quả. True nếu thoát với mã 0.
    Bắt được lỗi hay gặp nhất của một bản build hỏng: thiếu module/thư viện, thiếu tệp tài nguyên.
    """
    command = [str(ctx.exe_path), SELF_TEST_FLAG]
    try:
        result = subprocess.run(command, cwd=str(ctx.install_dir),
                                creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=SELF_TEST_TIMEOUT, check=False)
    except subprocess.TimeoutExpired:
        logger.error("Chạy thử bản mới quá %d giây", SELF_TEST_TIMEOUT)
        return False
    except OSError:
        logger.exception("Không chạy thử được %s", ctx.exe_path)
        return False
    if result.returncode != 0:
        logger.error("Chạy thử bản mới thất bại (mã thoát %s)", result.returncode)
        return False
    logger.info("Chạy thử bản mới: đạt")
    return True


def launch_app(ctx: Context, args: Sequence[str]) -> subprocess.Popen:
    """Mở phần mềm chính (tách rời khỏi trình cập nhật)."""
    return spawn_detached([str(ctx.exe_path), *args], cwd=str(ctx.install_dir))


def launch_and_watch(ctx: Context, args: Sequence[str], health_seconds: float) -> bool:
    """
    Mở phần mềm mới và theo dõi `health_seconds` giây.
    False nếu không mở được hoặc nó thoát với mã lỗi trong khoảng đó (coi như bản mới hỏng).
    """
    try:
        process = launch_app(ctx, args)
    except OSError:
        logger.exception("Không mở được %s", ctx.exe_path)
        return False
    deadline = time.monotonic() + health_seconds
    while time.monotonic() < deadline:
        code = process.poll()
        if code is not None:
            if code != 0:
                logger.error("Phiên bản mới thoát với mã lỗi %s sau khi cập nhật", code)
                return False
            return True     # Người dùng tự đóng sớm - không phải lỗi
        time.sleep(0.25)
    return True


# ---------------------------------------------------------------------------
# Lệnh apply / rollback
# ---------------------------------------------------------------------------

def apply_staged(ctx: Context, *, relaunch_args: Optional[Sequence[str]] = None,
                 health_seconds: float = 20.0) -> str:
    """
    Cài gói đang chờ. `relaunch_args` khác None = mở lại phần mềm sau khi cài.
    Trả "nothing" | "applied" | "rolled_back". Ném UpdateError nếu không cài được
    (khi đó thư mục cài đặt đã được đưa về nguyên trạng).
    """
    ensure_work_dir(ctx.work_dir)
    recover_interrupted(ctx)
    if not staging.read_staged(ctx):
        return "nothing"

    try:
        staged, manifest = staging.load_verified_staged(ctx)
    except (UpdateError, OSError) as exc:
        logger.error("Gói đang chờ không dùng được, bỏ đi: %s", exc)
        staging.clear_staged(ctx)
        raise UpdateError(str(exc)) from exc

    if manifest.parsed_version <= staging.installed_version(ctx):
        logger.info("Bản %s đã được cài, xóa gói chờ", manifest.version)
        staging.clear_staged(ctx)
        return "nothing"

    from_version = ctx.config.current_version
    package = ctx.packages_dir / staged["package_file"]
    try:
        files = extract_package(package, ctx.new_dir)
        _swap(ctx, files, from_version, manifest.version)
    except Exception as exc:  # pylint: disable=broad-except
        logger.exception("Cài bản %s thất bại, khôi phục bản %s", manifest.version, from_version)
        try:
            if (ctx.backup_dir / JOURNAL).exists():
                _undo(ctx, ctx.backup_dir)
        except UpdateError:
            # Nhật ký vẫn còn -> lần chạy sau recover_interrupted() sẽ thử khôi phục tiếp
            logger.critical("Khôi phục chưa xong, sẽ thử lại ở lần chạy sau", exc_info=True)
        finally:
            remove_tree(ctx.new_dir)
            staging.record_attempt(ctx)
        raise UpdateError(f"Cài bản {manifest.version} thất bại: {exc}") from exc

    # Tệp mới đã vào chỗ nhưng chưa "chốt" (backup vẫn còn): chạy thử trước, hỏng thì trả lại ngay
    if manifest.self_test and not run_self_test(ctx):
        _discard_broken_version(ctx, manifest.version, from_version)
        raise UpdateError(f"Bản {manifest.version} không chạy được trên máy này, đã khôi phục như trước khi cài")

    _finalize(ctx)
    staging.clear_staged(ctx)
    logger.info("Đã cập nhật %s -> %s", from_version, manifest.version)

    if relaunch_args is None:
        return "applied"
    if launch_and_watch(ctx, relaunch_args, health_seconds):
        return "applied"

    # Bản mới không khởi động được: quay lại bản cũ, không tải lại bản này nữa
    staging.mark_bad(ctx, manifest.version)
    try:
        rollback(ctx)
    except UpdateError:
        logger.critical("Không quay về được bản cũ sau khi bản mới lỗi", exc_info=True)
    try:
        launch_app(ctx, relaunch_args)
    except OSError:
        logger.exception("Không mở lại được phiên bản cũ")
    return "rolled_back"


def _discard_broken_version(ctx: Context, version: str, from_version: str) -> None:
    """
    Bản mới không qua chạy thử: khôi phục bản cũ theo nhật ký, bỏ gói và KHÔNG thử lại phiên bản
    này (bản build hỏng thì thử bao nhiêu lần cũng hỏng). Người phát hành cần ra bản mới hơn.
    """
    logger.error("Bản %s hỏng, khôi phục bản %s", version, from_version)
    try:
        _undo(ctx, ctx.backup_dir)
    except UpdateError:
        # Nhật ký vẫn còn -> lần chạy sau recover_interrupted() sẽ thử khôi phục tiếp
        logger.critical("Khôi phục chưa xong, sẽ thử lại ở lần chạy sau", exc_info=True)
    remove_tree(ctx.new_dir)
    staging.mark_bad(ctx, version)
    staging.clear_staged(ctx)


def rollback(ctx: Context) -> None:
    """Quay về phiên bản liền trước (dùng bản sao trong `.updates/previous`)."""
    if not (ctx.previous_dir / JOURNAL).exists():
        raise UpdateError("Không có bản sao phiên bản trước để quay lại")
    _undo(ctx, ctx.previous_dir)
