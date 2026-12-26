"""
Soi bản build xem có lỡ đóng gói mật khẩu, khóa hay tệp cấu hình nhạy cảm không: sửa BUILD_DIR bên dưới rồi
CHẠY tệp này (nhấp đúp, hoặc nút Run của trình soạn thảo).

run_publish.py luôn tự làm bước này trước khi phát hành; tệp này dành cho lúc muốn kiểm tra riêng, ví dụ ngay
sau khi build, hoặc sau khi nhúng cấu hình CSDL / khóa bí mật vào exe.

- "LỖI"      : tệp/giá trị không được phép nằm trong gói -> run_publish.py sẽ DỪNG phát hành.
- "CẢNH BÁO" : exe có nhúng cấu hình đã làm rối (mật khẩu SQL, khóa bí mật của ứng dụng). Vẫn phát hành được,
               nhưng người dịch ngược exe lấy được giá trị, nên tài khoản tương ứng phải có quyền tối thiểu.

Tệp chạy được bằng bất kỳ Python nào trên máy (tự dùng .venv_update để gọi tools/audit.py).
"""
from __future__ import annotations

import os
from typing import List, Sequence

from launcher import ROOT, call_venv, run

# ╔════════════════════════════════════════════════════════════════════════════════════════════════════╗
# ║  THÔNG SỐ — sửa ở đây rồi chạy tệp                                                                  ║
# ╚════════════════════════════════════════════════════════════════════════════════════════════════════╝

# Thư mục chứa bản build cần soi (cùng giá trị với BUILD_DIR trong run_publish.py).
# Đường dẫn tương đối được tính từ thư mục update_app.
BUILD_DIR = "../output"

# ══════════════════════════════════ Hết phần thông số ══════════════════════════════════


def build_arguments() -> List[str]:
    """Đổi thông số ở đầu tệp thành tham số cho tools/audit.py."""
    if not BUILD_DIR.strip():
        raise SystemExit("Chưa điền BUILD_DIR ở đầu tệp run_audit.py.")
    build_dir = os.path.normpath(os.path.join(str(ROOT), BUILD_DIR.strip()))
    if not os.path.isdir(build_dir):
        raise SystemExit(f"Không thấy thư mục build {build_dir}. Build phần mềm trước, hoặc sửa BUILD_DIR.")
    return [build_dir]


def main(_argv: Sequence[str]) -> int:
    """Gọi tools/audit.py bằng .venv_update; mã thoát 1 nếu có lỗi."""
    return call_venv(str(ROOT / "tools" / "audit.py"), *build_arguments())


if __name__ == "__main__":
    run(main)
