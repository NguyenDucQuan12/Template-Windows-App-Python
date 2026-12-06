# -*- coding: utf-8 -*-
"""
Tiện ích đọc/ghi JSON cấu hình dùng chung cho GUI
- Lưu trữ các thông số: server, driver, auth_mode, username (không lưu password kết nối),
  danh sách DB được chọn, thư mục backup, lịch backup (FULL/DIFF/LOG) v.v.
- Thiết kế "an toàn": nếu file chưa tồn tại -> trả về mặc định; nếu lỗi -> ghi log và trả mặc định.
- Ghi tệp theo kiểu "nguyên tử" (ghi tệp tạm rồi thay thế) nên mất điện giữa chừng không làm hỏng cấu hình.
- Mật khẩu của Task Scheduler (`per_db.<DB>.scheduler.pass / sql_pass`) được mã hóa bằng Windows DPAPI
  trước khi ghi ra đĩa; trong bộ nhớ vẫn là chuỗi thường để giao diện sử dụng.
"""
import copy
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, Optional

from utils.secret_box import protect_text, unprotect_text
from utils.secure_session_store import atomic_write

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "connection": {
        "driver": None,
        "server": None,
        "auth_mode": "sql",   # hoặc "windows"
        "username": None,
    },
    "storage": {
        "backup_dir": None,    # thư mục lưu trên máy SQL Server (ổ cục bộ/UNC)
    },
    "databases": [],            # danh sách DB được chọn backup
    "schedule": {
        "full": "0 0 * * 0",     # Chủ nhật 00:00 (CRON)
        "diff": "30 0 * * 1-6",   # T2-T7 00:30
        "log":  "*/15 * * * *",   # mỗi 15 phút
    },
    "per_db": {},               # cấu hình riêng cho từng DB (thư mục, lịch, Task Scheduler)
}

# Các trường bí mật trong per_db.<DB>.scheduler cần mã hóa khi ghi ra đĩa
_SECRET_FIELDS = ("pass", "sql_pass")
# Mục đích mã hóa (xem utils/secret_box.py)
_SECRET_PURPOSE = "BackupConfig"


def _transform_secrets(config: Dict[str, Any], *, encrypt: bool) -> None:
    """Mã hóa/giải mã tại chỗ các trường bí mật trong nhánh per_db."""
    per_db = config.get("per_db")
    if not isinstance(per_db, dict):
        return
    for db_config in per_db.values():
        scheduler = db_config.get("scheduler") if isinstance(db_config, dict) else None
        if not isinstance(scheduler, dict):
            continue
        for field in _SECRET_FIELDS:
            value = scheduler.get(field)
            if not isinstance(value, str) or not value:
                continue
            if encrypt:
                scheduler[field] = protect_text(value, _SECRET_PURPOSE)
            else:
                scheduler[field] = unprotect_text(value, _SECRET_PURPOSE)


def ensure_parent(path: str) -> None:
    """Đảm bảo thư mục cha tồn tại trước khi ghi file."""
    d = os.path.dirname(os.path.abspath(path))
    if d and not os.path.exists(d):
        os.makedirs(d, exist_ok=True)


def load_config(path: Optional[str]) -> Dict[str, Any]:
    """Đọc JSON config nếu có; nếu không có/ lỗi -> trả về bản sao của DEFAULT_CONFIG."""
    config = copy.deepcopy(DEFAULT_CONFIG)
    if not path or not os.path.exists(path):
        return config

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("Tệp cấu hình phải là một JSON object")
    except (OSError, ValueError) as exc:
        logger.error("Không đọc được tệp cấu hình %s, dùng cấu hình mặc định: %s", path, exc)
        return config

    # Hợp nhất với mặc định để không bao giờ thiếu key
    for key, value in data.items():
        config[key] = value
    for section in ("connection", "storage", "schedule"):
        merged = copy.deepcopy(DEFAULT_CONFIG[section])
        if isinstance(config.get(section), dict):
            merged.update(config[section])
        config[section] = merged
    if not isinstance(config.get("databases"), list):
        config["databases"] = []
    if not isinstance(config.get("per_db"), dict):
        config["per_db"] = {}

    _transform_secrets(config, encrypt=False)
    return config


def save_config(path: str, data: Dict[str, Any]) -> None:
    """Ghi JSON config ra đĩa (tạo thư mục nếu cần). Ném OSError nếu không ghi được."""
    # Mã hóa trên BẢN SAO để dữ liệu đang dùng trong bộ nhớ vẫn là chuỗi thường
    to_store = copy.deepcopy(data)
    _transform_secrets(to_store, encrypt=True)
    payload = json.dumps(to_store, ensure_ascii=False, indent=2).encode("utf-8")
    atomic_write(Path(path), payload)
