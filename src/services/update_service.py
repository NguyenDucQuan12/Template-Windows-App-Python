"""
Kiểm tra phiên bản mới và khởi chạy trình cập nhật phần mềm.

Tách khỏi main.py để phần giao diện chỉ còn việc hỏi người dùng; phần gọi mạng/đọc tệp
nằm ở đây và chạy được trong luồng nền (không chạm vào Tk).
"""
from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from packaging import version

from core.paths import app_dir, app_file, find_resource

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class UpdateConfig:
    """Thông tin cập nhật đọc từ tệp data/update_information.json."""
    app_name: str
    current_version: str
    server: str


def load_update_config(relative_path: str) -> Optional[UpdateConfig]:
    """
    Đọc cấu hình cập nhật.
    - Ưu tiên tệp nằm trong thư mục cài đặt (trình cập nhật sửa tệp này sau mỗi lần cập nhật),
      nếu không có thì dùng bản đi kèm chương trình.
    - Trả None nếu không có tệp. Ném ValueError/OSError nếu tệp sai định dạng hoặc không đọc được.
    """
    path = app_file(relative_path)
    if not path.is_file():
        path = find_resource(relative_path)
        if path is None:
            return None

    with open(path, encoding="utf-8") as stream:
        raw = json.load(stream)
    try:
        section = raw["Update_app"]
        values = (section["app_name"], section["current_version"], section["server"])
    except (KeyError, TypeError) as exc:
        raise ValueError("Cấu hình cập nhật thiếu trường bắt buộc") from exc
    if not all(isinstance(value, str) for value in values):
        raise ValueError("Cấu hình cập nhật phải chứa chuỗi")
    return UpdateConfig(*values)


class UpdateService:
    """Hỏi server phiên bản mới nhất và so sánh với phiên bản đang chạy."""

    def __init__(self, config: Optional[UpdateConfig], app_name_system: str) -> None:
        self.config = config
        self.app_name_system = app_name_system

    @property
    def enabled(self) -> bool:
        """Chỉ kiểm tra cập nhật khi có server và tên phần mềm trong cấu hình khớp với phần mềm này."""
        return bool(self.config and self.config.server
                    and self.config.app_name == self.app_name_system)

    @property
    def current_version(self) -> str:
        """Phiên bản đang chạy (chuỗi rỗng nếu không có cấu hình)."""
        return self.config.current_version if self.config else ""

    @property
    def endpoint(self) -> str:
        """Địa chỉ API trả về phiên bản mới nhất."""
        return f"{self.config.server.rstrip('/')}/update/{self.app_name_system}/latest-version"

    def fetch_latest(self) -> Optional[Dict[str, Any]]:
        """
        Gọi server lấy thông tin phiên bản mới nhất. HÀM CHẶN - chỉ gọi trong luồng nền.
        Trả None nếu server báo không có thông tin (HTTP 204).
        """
        # Nạp requests khi cần để không làm chậm lúc khởi động
        import requests  # pylint: disable=import-outside-toplevel

        with requests.get(self.endpoint, timeout=(5, 10)) as response:
            if response.status_code == 204:
                return None
            response.raise_for_status()
            info = response.json()
        if not isinstance(info, dict):
            raise ValueError("Thông tin cập nhật không phải JSON object")
        return info

    def is_newer(self, version_info: Dict[str, Any]) -> bool:
        """True nếu `version_info["latest_version"]` mới hơn phiên bản đang chạy."""
        try:
            latest = version.parse(version_info["latest_version"])
            current = version.parse(self.current_version)
        except (KeyError, TypeError, version.InvalidVersion) as exc:
            raise ValueError("Dữ liệu phiên bản không hợp lệ") from exc
        return latest > current


def launch_updater(updater: str) -> Path:
    """
    Mở trình cập nhật. `updater` là đường dẫn tuyệt đối hoặc tên tệp nằm trong thư mục cài đặt.
    Ném OSError nếu không tìm thấy/không mở được. Trình cập nhật phải tự chờ ứng dụng thoát.
    """
    path = Path(updater)
    if not path.is_absolute():
        path = app_dir() / path
    if not path.is_file():
        raise FileNotFoundError(str(path))
    subprocess.Popen([str(path)], cwd=str(path.parent))  # pylint: disable=consider-using-with
    return path
