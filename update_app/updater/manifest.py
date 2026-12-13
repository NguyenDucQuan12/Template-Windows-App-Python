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
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Dict

from packaging.version import InvalidVersion, Version

from updater import signing
from updater.config import UpdateConfig
from updater.errors import VerificationError
from updater.fsutil import safe_relative

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class Manifest:
    """Nội dung latest.json sau khi đã kiểm tra hợp lệ."""
    app_name: str
    version: str
    package: str
    sha256: str
    size: int
    force_restart: bool = False
    notes: str = ""
    released_at: str = ""
    self_test: bool = False

    @property
    def parsed_version(self) -> Version:
        """Số phiên bản dạng so sánh được (1.0.10 > 1.0.9)."""
        return Version(self.version)

    def to_dict(self) -> Dict[str, Any]:
        """Chuyển về dict để in ra (lệnh `check`)."""
        return {
            "app_name": self.app_name, "version": self.version, "package": self.package,
            "sha256": self.sha256, "size": self.size, "released_at": self.released_at,
            "force_restart": self.force_restart, "self_test": self.self_test, "notes": self.notes,
        }


def parse_version(text: str) -> Version:
    """Đọc số phiên bản theo chuẩn PEP 440 (1.0.1, 1.2.0b1...). Sai định dạng -> VerificationError."""
    try:
        return Version(text)
    except (InvalidVersion, TypeError) as exc:
        raise VerificationError(f"Phiên bản không hợp lệ: {text!r}") from exc


def parse_manifest(data: bytes) -> Manifest:
    """Đọc và kiểm tra cấu trúc bản kê khai (CHƯA kiểm chữ ký)."""
    try:
        raw = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise VerificationError("latest.json không phải JSON hợp lệ") from exc
    if not isinstance(raw, dict):
        raise VerificationError("latest.json phải là JSON object")
    try:
        manifest = Manifest(
            app_name=str(raw["app_name"]),
            version=str(raw["version"]),
            package=str(raw["package"]),
            sha256=str(raw["sha256"]).lower(),
            size=int(raw["size"]),
            force_restart=bool(raw.get("force_restart", False)),
            notes=str(raw.get("notes", "") or ""),
            released_at=str(raw.get("released_at", "") or ""),
            self_test=bool(raw.get("self_test", False)),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise VerificationError(f"latest.json thiếu/sai trường: {exc}") from exc
    parse_version(manifest.version)
    safe_relative(manifest.package)
    if not _SHA256.match(manifest.sha256):
        raise VerificationError("sha256 trong latest.json không hợp lệ")
    if manifest.size <= 0:
        raise VerificationError("size trong latest.json không hợp lệ")
    return manifest


def verify_manifest(data: bytes, signature: bytes | None, config: UpdateConfig) -> Manifest:
    """Kiểm chữ ký (theo cấu hình) rồi đọc bản kê khai; đảm bảo đúng phần mềm."""
    if config.public_key:
        if not signature:
            raise VerificationError("Thiếu chữ ký latest.json.sig")
        signing.verify(data, signature, config.public_key)
    elif not config.allow_unsigned:
        raise VerificationError(
            "Chưa cấu hình 'public_key' - từ chối cài gói không ký (đặt allow_unsigned=true khi thử nghiệm)")
    manifest = parse_manifest(data)
    if manifest.app_name != config.app_name:
        raise VerificationError(
            f"Bản kê khai dành cho '{manifest.app_name}', không phải '{config.app_name}'")
    return manifest
