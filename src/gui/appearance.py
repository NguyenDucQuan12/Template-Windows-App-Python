"""
Giao diện sáng / tối: áp dụng và GHI NHỚ lựa chọn của người dùng giữa các lần mở phần mềm.

Trước đây phần mềm luôn mở ở giao diện tối, người thích giao diện sáng phải chọn lại mỗi lần. Giờ lựa chọn
được lưu vào %APPDATA%/<APP_FOLDER_DATA>/data/ui_settings.json:

    {"appearance_mode": "light"}

Giá trị lúc mới cài lấy từ DEFAULT_APPEARANCE_MODE trong utils/constants.py.

Cách dùng (main.py đã gọi sẵn, trang mới không cần làm gì):

    mode = appearance.apply_saved_mode()        # lúc khởi động, trước khi tạo cửa sổ đăng nhập
    appearance.set_mode("Light")                # khi người dùng đổi ở cuối thanh điều hướng

Màu trong mã nguồn: widget CustomTkinter nhận cặp (màu cho nền sáng, màu cho nền tối), ví dụ
fg_color=("#f2f2f2", "#2b2b2b"), nên tự đổi theo chế độ mà không cần viết thêm gì. Ảnh thì dùng
gui.images.load_ctk_image(ảnh_sáng, ảnh_tối, kích_thước).
"""
import json
import logging
from pathlib import Path
from typing import Optional

import customtkinter as ctk

from core.paths import data_path
from utils.constants import DEFAULT_APPEARANCE_MODE, FILE_PATH
from utils.secure_session_store import atomic_write

logger = logging.getLogger(__name__)

MODES = ("dark", "light", "system")
# Chữ hiển thị trong ô chọn ở cuối thanh điều hướng
MENU_LABELS = {"dark": "Dark", "light": "Light", "system": "System"}
_SETTING_KEY = "appearance_mode"


def normalize_mode(value, default: str = DEFAULT_APPEARANCE_MODE) -> str:
    """Đưa "Dark"/" LIGHT "/... về một trong ba giá trị dark, light, system (sai thì dùng `default`)."""
    mode = str(value or "").strip().lower()
    if mode in MODES:
        return mode
    fallback = str(default or "").strip().lower()
    return fallback if fallback in MODES else "dark"


def menu_label(mode: str) -> str:
    """Chữ tương ứng với chế độ trong ô chọn ("dark" -> "Dark")."""
    return MENU_LABELS[normalize_mode(mode)]


def menu_values() -> list:
    """Danh sách lựa chọn của ô chọn chế độ, theo thứ tự hiển thị."""
    return [MENU_LABELS[mode] for mode in MODES]


def settings_path() -> Path:
    """Tệp lưu lựa chọn giao diện của người dùng trên máy này."""
    return data_path(FILE_PATH["UI_SETTINGS"], for_write=True)


def load_mode(path: Optional[Path] = None) -> str:
    """Chế độ đã lưu; chưa lưu hoặc tệp hỏng thì trả giá trị mặc định (không ném lỗi)."""
    path = Path(path) if path else settings_path()
    try:
        with open(path, "r", encoding="utf-8-sig") as stream:
            raw = json.load(stream)
    except FileNotFoundError:
        return normalize_mode(None)
    except (OSError, ValueError) as exc:
        logger.warning("Không đọc được lựa chọn giao diện %s: %s", path, exc)
        return normalize_mode(None)
    return normalize_mode(raw.get(_SETTING_KEY) if isinstance(raw, dict) else None)


def save_mode(mode: str, path: Optional[Path] = None) -> bool:
    """Lưu lựa chọn. Trả False nếu không ghi được (đã ghi cảnh báo vào log; phần mềm vẫn chạy bình thường)."""
    path = Path(path) if path else settings_path()
    try:
        try:
            with open(path, "r", encoding="utf-8-sig") as stream:
                stored = json.load(stream)
        except (OSError, ValueError):
            stored = {}
        if not isinstance(stored, dict):
            stored = {}
        # Giữ lại các thiết lập giao diện khác (nếu sau này thêm vào cùng tệp)
        stored[_SETTING_KEY] = normalize_mode(mode)
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(path, json.dumps(stored, ensure_ascii=False, indent=2).encode("utf-8"))
    except OSError as exc:
        logger.warning("Không lưu được lựa chọn giao diện vào %s: %s", path, exc)
        return False
    return True


def apply_saved_mode(path: Optional[Path] = None) -> str:
    """Áp dụng chế độ đã lưu (gọi một lần lúc khởi động). Trả về chế độ vừa áp dụng."""
    mode = load_mode(path)
    ctk.set_appearance_mode(mode)
    return mode


def set_mode(mode: str, *, remember: bool = True, path: Optional[Path] = None) -> str:
    """Đổi chế độ ngay lập tức và (mặc định) ghi nhớ cho lần mở sau. Trả về chế độ đã chuẩn hóa."""
    mode = normalize_mode(mode)
    ctk.set_appearance_mode(mode)
    if remember:
        save_mode(mode, path)
    return mode


def is_dark() -> bool:
    """Giao diện đang hiển thị là tối hay sáng (đã tính cả chế độ "system")."""
    return str(ctk.get_appearance_mode()).lower() == "dark"
