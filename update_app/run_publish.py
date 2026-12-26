"""
Phát hành phiên bản mới: SỬA KHỐI THÔNG SỐ ngay bên dưới rồi CHẠY tệp này (nhấp đúp, hoặc nút Run của trình
soạn thảo). Không phải gõ tham số dòng lệnh.

Tệp chạy được bằng bất kỳ Python nào trên máy: nó tự gọi công cụ thật (tools/publish.py) bằng môi trường ảo
.venv_update. Hướng dẫn từng bước: docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md và docs/HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md.
"""
from __future__ import annotations

import os
from typing import List, Sequence

from launcher import ROOT, call_venv, run

# ╔════════════════════════════════════════════════════════════════════════════════════════════════════╗
# ║  THÔNG SỐ PHÁT HÀNH — sửa ở đây rồi chạy tệp                                                        ║
# ╚════════════════════════════════════════════════════════════════════════════════════════════════════╝

# Số phiên bản. "" = tự tăng số cuối của bản đang phát hành (0.0.20 -> 0.0.21).
# Ghi rõ khi muốn nhảy số ("1.0.0") hoặc ra bản thử ("1.1.0b1"). Số mới luôn phải LỚN HƠN bản đang phát hành.
VERSION = ""

# Thư mục chứa bản build của phần mềm chính (trong đó phải có <exe_name>, ví dụ DucQuan.exe).
# Đường dẫn tương đối được tính từ thư mục update_app. Dùng dấu "/" để khỏi phải viết "\\".
BUILD_DIR = "../output"

# Nơi phát hành NHÌN TỪ MÁY NÀY, tức nơi công cụ GHI tệp vào. Ví dụ:
#   "//MAYCHU/releases"            thư mục chung trên máy chủ tệp (cách A)
#   "D:/update_server/releases"    thư mục của máy chủ cập nhật khi nó chạy ngay trên máy này (cách B)
# Máy người dùng ĐỌC cùng thư mục đó qua địa chỉ "server" trong data/update_information.json.
RELEASE_ROOT = "//172.16.33.123/Quan_AIX/Releases"

# Ghi chú phát hành (người dùng không thấy; hiện trong latest.json và trang chủ của máy chủ cập nhật).
# "" = được hỏi khi chạy.
NOTES = ""

# True = bản vá khẩn: phần mềm đang mở báo trước 2 phút rồi tự khởi động lại để cài.
# Phát hành xong nhớ đặt lại False, nếu không bản sau cũng bắt mọi máy khởi động lại.
FORCE_RESTART = False

# True = in bảng tóm tắt rồi hỏi "Phát hành? [y/N]". Đặt False khi chạy tự động, không có người trông.
CONFIRM = True

# ────────────────────────────────────── Ít khi phải sửa ──────────────────────────────────────

# True = chạy thử "<exe_name> --update-self-test" trước khi phát hành, và yêu cầu Updater trên máy người dùng
# chạy thử lại sau khi thay tệp. Chỉ đặt False cho bản build cũ chưa hỗ trợ cờ này.
SELF_TEST = True

# True = kèm Updater.exe vào gói, nên Updater trên máy người dùng cũng được cập nhật.
INCLUDE_UPDATER = True

# True = chép <app_name>-Setup.exe ra nơi phát hành để cài cho máy mới.
COPY_SETUP = True

# Để "" thì dùng vị trí mặc định ghi trong chú thích. Đường dẫn tương đối được tính từ thư mục update_app.
CONFIG_FILE = ""        # mặc định: ../data/update_information.json
KEY_FILE = ""           # mặc định: keys/private_key.pem
UPDATER_EXE = ""        # mặc định: dist/Updater.exe
SETUP_EXE = ""          # mặc định: dist/<app_name>-Setup.exe

# ══════════════════════════════════ Hết phần thông số ══════════════════════════════════


def _path(value: str) -> str:
    """Đường dẫn tuyệt đối; đường dẫn tương đối được tính từ thư mục update_app."""
    return os.path.normpath(os.path.join(str(ROOT), value.strip()))


def build_arguments() -> List[str]:
    """Đổi các thông số ở đầu tệp thành tham số cho tools/publish.py."""
    for value, name in ((BUILD_DIR, "BUILD_DIR"), (RELEASE_ROOT, "RELEASE_ROOT")):
        if not value.strip():
            raise SystemExit(f"Chưa điền {name} ở đầu tệp run_publish.py.")
    arguments = ["--build-dir", _path(BUILD_DIR), "--release-root", _path(RELEASE_ROOT)]
    if VERSION.strip():
        arguments += ["--version", VERSION.strip()]
    if NOTES.strip():
        arguments += ["--notes", NOTES.strip()]
    for value, option in ((CONFIG_FILE, "--config"), (KEY_FILE, "--key"),
                          (UPDATER_EXE, "--updater"), (SETUP_EXE, "--setup")):
        if value.strip():
            arguments += [option, _path(value)]
    flags = ((FORCE_RESTART, "--force-restart"), (not SELF_TEST, "--no-self-test"),
             (not INCLUDE_UPDATER, "--no-updater"), (not COPY_SETUP, "--no-setup"),
             (CONFIRM, "--confirm"), (not CONFIRM, "--yes"))
    return arguments + [option for enabled, option in flags if enabled]


def main(argv: Sequence[str]) -> int:
    """Gọi tools/publish.py bằng .venv_update. Tham số gõ thêm trên dòng lệnh (nếu có) thắng thông số ở đầu tệp."""
    return call_venv(str(ROOT / "tools" / "publish.py"), *build_arguments(), *argv)


if __name__ == "__main__":
    run(main)
