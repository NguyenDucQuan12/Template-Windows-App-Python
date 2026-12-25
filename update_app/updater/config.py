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
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from updater.errors import ConfigError

CONFIG_RELATIVE = Path("data") / "update_information.json"
SECTION = "Update_app"
# Thư mục làm việc của trình cập nhật, nằm TRONG thư mục cài đặt để việc đổi tên tệp luôn
# cùng ổ đĩa (đổi tên = tức thời, không bao giờ để lại tệp ghi dở).
WORK_DIR_NAME = ".updates"


@dataclass(frozen=True)
class UpdateConfig:
    """Thông tin đọc từ tệp cấu hình."""
    server: str
    app_name: str
    current_version: str
    exe_name: str
    public_key: str = ""
    allow_unsigned: bool = False


@dataclass(frozen=True)
class Context:
    """Cấu hình + các đường dẫn mà mọi bước cập nhật dùng chung."""
    install_dir: Path
    config: UpdateConfig
    # Thư mục/URL chứa latest.json khi khác <server>/<app_name> (chỉ trình cài lần đầu dùng, xem install.py)
    release_dir: str = ""

    @property
    def work_dir(self) -> Path:
        """Thư mục làm việc `.updates` (ẩn) nằm trong thư mục cài đặt."""
        return self.install_dir / WORK_DIR_NAME

    @property
    def staged_file(self) -> Path:
        """Mô tả gói đã tải xong, đang chờ cài (phần mềm chính cũng đọc tệp này)."""
        return self.work_dir / "staged.json"

    @property
    def packages_dir(self) -> Path:
        """Gói zip đã tải + bản sao bản kê khai/chữ ký của gói đó."""
        return self.work_dir / "packages"

    @property
    def new_dir(self) -> Path:
        """Nơi giải nén gói trước khi đổi chỗ vào thư mục cài đặt."""
        return self.work_dir / "new"

    @property
    def backup_dir(self) -> Path:
        """Bản sao các tệp cũ TRONG LÚC đang cập nhật (kèm journal.json)."""
        return self.work_dir / "backup"

    @property
    def previous_dir(self) -> Path:
        """Bản sao các tệp của phiên bản liền trước, giữ lại để `rollback`."""
        return self.work_dir / "previous"

    @property
    def bad_versions_file(self) -> Path:
        """Các phiên bản đã cài nhưng không khởi động được: không tải lại nữa."""
        return self.work_dir / "bad_versions.json"

    @property
    def exe_path(self) -> Path:
        """Đường dẫn tệp exe của phần mềm chính."""
        return self.install_dir / self.config.exe_name


def default_install_dir() -> Path:
    """Bản đóng gói: thư mục chứa Updater.exe. Chạy mã nguồn: thư mục hiện tại."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path.cwd()


def load_config(install_dir: Path) -> UpdateConfig:
    """Đọc và kiểm tra tệp cấu hình. Ném ConfigError nếu thiếu/sai."""
    path = install_dir / CONFIG_RELATIVE
    try:
        with open(path, encoding="utf-8-sig") as stream:
            raw = json.load(stream)
    except FileNotFoundError as exc:
        raise ConfigError(f"Không thấy tệp cấu hình {path}") from exc
    except (OSError, ValueError) as exc:
        raise ConfigError(f"Không đọc được tệp cấu hình {path}: {exc}") from exc

    section = raw.get(SECTION) if isinstance(raw, dict) else None
    if not isinstance(section, dict):
        raise ConfigError(f"Tệp cấu hình thiếu mục '{SECTION}'")

    def text(key: str, required: bool = True) -> str:
        """Đọc một trường chuỗi trong mục cấu hình; `required` mà rỗng thì báo lỗi."""
        value = section.get(key, "")
        if value is None:
            value = ""
        if not isinstance(value, str):
            raise ConfigError(f"'{key}' phải là chuỗi")
        if required and not value.strip():
            raise ConfigError(f"Thiếu '{key}' trong cấu hình")
        return value.strip()

    exe_name = text("exe_name")
    if Path(exe_name).name != exe_name:
        raise ConfigError("'exe_name' chỉ được là tên tệp, không chứa thư mục")

    return UpdateConfig(
        server=text("server"),
        app_name=text("app_name"),
        current_version=text("current_version"),
        exe_name=exe_name,
        public_key=text("public_key", required=False),
        allow_unsigned=bool(section.get("allow_unsigned", False)),
    )


def load_context(install_dir: Optional[Path] = None) -> Context:
    """Tạo Context cho thư mục cài đặt (mặc định: thư mục chứa Updater.exe)."""
    base = Path(install_dir).resolve() if install_dir else default_install_dir()
    return Context(install_dir=base, config=load_config(base))
