"""
Nạp ảnh cho giao diện một cách tiết kiệm bộ nhớ.

CTkImage giữ nguyên ảnh PIL gốc trong RAM suốt vòng đời của nó. Ảnh gốc của dự án rất lớn so với
kích thước hiển thị (logo 4000x4000 điểm ảnh ~ 64 MB RAM cho một biểu tượng 60x60; logo Google/
Facebook 2000x2000 cho biểu tượng 20x20). Hàm ở đây thu nhỏ ảnh về vừa đủ nét trước khi tạo
CTkImage, đóng tệp ngay sau khi đọc, và dùng lại ảnh đã nạp.
"""
import logging
from functools import lru_cache
from typing import Optional, Tuple

import customtkinter as ctk
from PIL import Image

from utils.resource import resource_path

logger = logging.getLogger(__name__)

# Giữ ảnh gốc lớn gấp bấy nhiêu lần kích thước hiển thị để vẫn nét trên màn hình DPI cao (tới 250%)
MAX_SOURCE_SCALE = 2.5


def load_pil_image(relative_path: str, size: Tuple[int, int]) -> Image.Image:
    """
    Mở ảnh theo đường dẫn tài nguyên, thu nhỏ về tối đa `size * MAX_SOURCE_SCALE` và đóng tệp.
    Ném OSError nếu không đọc được ảnh (kể cả ảnh mặc định).
    """
    path = resource_path(relative_path)
    if not path:
        raise FileNotFoundError(relative_path)
    limit = (max(1, round(size[0] * MAX_SOURCE_SCALE)), max(1, round(size[1] * MAX_SOURCE_SCALE)))
    with Image.open(path) as source:
        # Ảnh không có kênh trong suốt (JPEG...) giữ ở RGB để đỡ tốn 1/4 bộ nhớ
        has_alpha = source.mode in ("RGBA", "LA", "PA") or "transparency" in source.info
        image = source.convert("RGBA" if has_alpha else "RGB")
    if image.width > limit[0] or image.height > limit[1]:
        image.thumbnail(limit, Image.Resampling.LANCZOS)
    return image


@lru_cache(maxsize=64)
def load_ctk_image(light: str, dark: Optional[str] = None,
                   size: Tuple[int, int] = (20, 20)) -> ctk.CTkImage:
    """
    Tạo CTkImage từ đường dẫn tài nguyên (ảnh cho chế độ sáng và, nếu có, chế độ tối).
    Kết quả được lưu lại: gọi nhiều lần với cùng tham số trả về cùng một đối tượng.
    """
    light_image = load_pil_image(light, size)
    dark_image = load_pil_image(dark, size) if dark else None
    return ctk.CTkImage(light_image=light_image, dark_image=dark_image, size=size)
