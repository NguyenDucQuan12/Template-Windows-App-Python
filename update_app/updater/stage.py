"""
Bước 1 - kiểm tra và TẢI NGẦM bản mới (`Updater.exe stage`). Không đụng vào tệp đang chạy.

Kết quả là `.updates/staged.json` + gói zip + bản sao latest.json và chữ ký (để bước cài
kiểm tra lại lần nữa ngay trước khi thay tệp).
"""
from __future__ import annotations

import hashlib
import logging
from typing import Any, Dict, Optional

from updater import source
from updater.config import Context
from updater.errors import UpdateError, VerificationError
from updater.fsutil import (ensure_work_dir, file_sha256, read_json, write_bytes_atomic,
                            write_json_atomic)
from updater.manifest import Manifest, parse_version, verify_manifest

logger = logging.getLogger(__name__)

MAX_APPLY_ATTEMPTS = 3


def remote_root(ctx: Context) -> str:
    """Thư mục của phần mềm này trên nơi phát hành: <server>/<app_name>."""
    return ctx.release_dir or source.join(ctx.config.server, ctx.config.app_name)


def installed_version(ctx: Context):
    """Phiên bản đang cài (đọc từ data/update_information.json của thư mục cài đặt)."""
    return parse_version(ctx.config.current_version)


def bad_versions(ctx: Context) -> set[str]:
    """Các phiên bản đã bị đánh dấu lỗi trên máy này (không tải/cài lại)."""
    value = read_json(ctx.bad_versions_file, [])
    return {str(v) for v in value} if isinstance(value, list) else set()


def mark_bad(ctx: Context, version: str) -> None:
    """Thêm `version` vào danh sách bản lỗi."""
    versions = bad_versions(ctx) | {version}
    ensure_work_dir(ctx.work_dir)
    write_json_atomic(ctx.bad_versions_file, sorted(versions))
    logger.warning("Đánh dấu phiên bản %s là lỗi; sẽ không cài lại", version)


def fetch_manifest(ctx: Context) -> tuple[Manifest, bytes, Optional[bytes]]:
    """Tải + kiểm chữ ký latest.json. Trả (manifest, bytes gốc, chữ ký)."""
    root = remote_root(ctx)
    data = source.read_small(source.join(root, "latest.json"))
    signature = None
    if ctx.config.public_key:
        signature = source.read_small(source.join(root, "latest.json.sig"))
    return verify_manifest(data, signature, ctx.config), data, signature


def check(ctx: Context) -> Optional[Manifest]:
    """Trả bản kê khai nếu có phiên bản MỚI HƠN bản đang cài và chưa bị đánh dấu lỗi."""
    manifest, _data, _sig = fetch_manifest(ctx)
    if manifest.parsed_version <= installed_version(ctx):
        logger.info("Đang dùng bản mới nhất (%s)", ctx.config.current_version)
        return None
    if manifest.version in bad_versions(ctx):
        logger.info("Bỏ qua phiên bản %s (đã từng lỗi)", manifest.version)
        return None
    return manifest


def read_staged(ctx: Context) -> Optional[Dict[str, Any]]:
    """Nội dung staged.json (gói đang chờ cài), None nếu không có/hỏng."""
    staged = read_json(ctx.staged_file)
    return staged if isinstance(staged, dict) and staged.get("version") else None


def clear_staged(ctx: Context) -> None:
    """Xóa gói đã tải (sau khi cài xong hoặc khi gói không còn dùng được)."""
    staged = read_staged(ctx)
    for key in ("package_file", "manifest_file", "signature_file"):
        name = (staged or {}).get(key)
        if name:
            (ctx.packages_dir / name).unlink(missing_ok=True)
    ctx.staged_file.unlink(missing_ok=True)


def _staged_is_current(ctx: Context, manifest: Manifest) -> bool:
    """Gói đã tải trước đó có đúng là bản `manifest` và còn nguyên vẹn không (để khỏi tải lại)."""
    staged = read_staged(ctx)
    if not staged or staged.get("version") != manifest.version or staged.get("sha256") != manifest.sha256:
        return False
    package = ctx.packages_dir / str(staged.get("package_file", ""))
    return package.is_file() and file_sha256(package) == manifest.sha256


def _download(ctx: Context, manifest: Manifest, target_name: str) -> None:
    """Tải gói về .part, băm trong lúc tải, đúng kích thước + mã băm thì mới đổi tên."""
    location = source.join(remote_root(ctx), manifest.package)
    target = ctx.packages_dir / target_name
    part = target.with_name(target.name + ".part")
    digest = hashlib.sha256()
    received = 0

    def on_chunk(block: bytes) -> None:
        """Được gọi với từng khối tải về: đếm kích thước và cập nhật mã băm."""
        nonlocal received
        received += len(block)
        if received > manifest.size:
            raise VerificationError("Gói tải về lớn hơn kích thước công bố")
        digest.update(block)

    logger.info("Đang tải %s (%d byte)", location, manifest.size)
    try:
        with source.open_stream(location) as (stream, _size), open(part, "wb") as out:
            source.copy_to(stream, out, on_chunk)
        if received != manifest.size:
            raise VerificationError(f"Gói tải về thiếu dữ liệu ({received}/{manifest.size} byte)")
        if digest.hexdigest() != manifest.sha256:
            raise VerificationError("SHA-256 của gói tải về không khớp bản kê khai")
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)


def _remove_other_packages(ctx: Context, keep: set[str]) -> None:
    """Xóa các gói/tệp cũ trong packages_dir, chỉ giữ các tệp tên trong `keep`."""
    for item in ctx.packages_dir.iterdir():
        if item.name not in keep:
            try:
                item.unlink()
            except OSError:
                pass


def stage(ctx: Context) -> Optional[Manifest]:
    """Tải bản mới nếu có. Trả bản kê khai của gói đang chờ cài (None nếu không có bản mới)."""
    manifest, manifest_bytes, signature = fetch_manifest(ctx)
    if manifest.parsed_version <= installed_version(ctx) or manifest.version in bad_versions(ctx):
        if read_staged(ctx):
            clear_staged(ctx)     # Gói cũ không còn cần (đã cài, hoặc bị rút lại)
        logger.info("Không có bản mới (đang dùng %s, máy chủ có %s)",
                    ctx.config.current_version, manifest.version)
        return None

    ensure_work_dir(ctx.work_dir)
    ctx.packages_dir.mkdir(parents=True, exist_ok=True)
    if _staged_is_current(ctx, manifest):
        logger.info("Bản %s đã tải sẵn, đang chờ cài", manifest.version)
        return manifest

    base = f"{ctx.config.app_name}-{manifest.version}"
    names = {"package_file": base + ".zip", "manifest_file": base + ".json",
             "signature_file": base + ".json.sig" if signature else ""}
    _download(ctx, manifest, names["package_file"])
    write_bytes_atomic(ctx.packages_dir / names["manifest_file"], manifest_bytes)
    if signature:
        write_bytes_atomic(ctx.packages_dir / names["signature_file"], signature)
    write_json_atomic(ctx.staged_file, {
        "version": manifest.version,
        "sha256": manifest.sha256,
        "force_restart": manifest.force_restart,
        "notes": manifest.notes,
        "attempts": 0,
        **names,
    })
    _remove_other_packages(ctx, {n for n in names.values() if n})
    logger.info("Đã tải xong bản %s, sẽ cài khi phần mềm khởi động lại", manifest.version)
    return manifest


def load_verified_staged(ctx: Context) -> tuple[Dict[str, Any], Manifest]:
    """
    Đọc gói đang chờ và KIỂM TRA LẠI (chữ ký + mã băm) ngay trước khi cài, phòng tệp bị sửa
    trong lúc chờ. Ném UpdateError nếu không dùng được.
    """
    staged = read_staged(ctx)
    if not staged:
        raise UpdateError("Không có gói nào đang chờ cài")
    manifest_bytes = (ctx.packages_dir / str(staged.get("manifest_file", ""))).read_bytes()
    signature = None
    if staged.get("signature_file"):
        signature = (ctx.packages_dir / staged["signature_file"]).read_bytes()
    manifest = verify_manifest(manifest_bytes, signature, ctx.config)
    if manifest.version != staged.get("version"):
        raise VerificationError("staged.json không khớp bản kê khai")
    package = ctx.packages_dir / str(staged.get("package_file", ""))
    if not package.is_file() or file_sha256(package) != manifest.sha256:
        raise VerificationError("Gói đang chờ cài bị thiếu hoặc đã bị thay đổi")
    return staged, manifest


def record_attempt(ctx: Context) -> int:
    """Tăng số lần cài thất bại; quá MAX_APPLY_ATTEMPTS thì bỏ gói và đánh dấu phiên bản lỗi."""
    staged = read_staged(ctx)
    if not staged:
        return 0
    attempts = int(staged.get("attempts", 0) or 0) + 1
    if attempts >= MAX_APPLY_ATTEMPTS:
        mark_bad(ctx, str(staged["version"]))
        clear_staged(ctx)
    else:
        staged["attempts"] = attempts
        write_json_atomic(ctx.staged_file, staged)
    return attempts
