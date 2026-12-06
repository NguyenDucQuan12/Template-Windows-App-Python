"""
Tìm đường dẫn tệp tài nguyên (ảnh, gif, tệp cấu hình đi kèm) của ứng dụng.
"""
import logging
import os

from core.paths import bundle_dir, find_resource
from utils.constants import IMAGE

logger = logging.getLogger(__name__)

# Các đuôi tệp ảnh sẽ được thay bằng ảnh mặc định khi không tìm thấy
_IMAGE_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.ico')
# Mỗi tài nguyên thiếu chỉ cảnh báo một lần để không làm đầy tệp log
_reported_missing = set()


def resource_path(relative_path):
    """
    Trả về đường dẫn tuyệt đối tới tệp tài nguyên, dùng được cả khi chạy mã nguồn lẫn khi
    đóng gói bằng PyInstaller, và KHÔNG phụ thuộc thư mục đang đứng khi mở chương trình.

    - Tìm thấy                        -> đường dẫn tuyệt đối (str)
    - Không thấy, là ảnh png/jpg/ico  -> đường dẫn ảnh mặc định IMAGE["DEFAULT_IMG"]
    - Không thấy, loại tệp khác       -> None
    """
    found = find_resource(relative_path)
    if found is not None:
        return str(found)

    key = str(relative_path)
    if key not in _reported_missing:
        _reported_missing.add(key)
        logger.warning("Không tìm thấy tài nguyên: %s", relative_path)

    if key.lower().endswith(_IMAGE_EXTENSIONS):
        default_image = find_resource(IMAGE["DEFAULT_IMG"])
        if default_image is not None:
            return str(default_image)
        return os.path.join(str(bundle_dir()), IMAGE["DEFAULT_IMG"])

    return None
