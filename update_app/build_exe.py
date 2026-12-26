"""
Đóng gói các exe của phần cập nhật vào update_app/dist: sửa TARGET bên dưới (thường để nguyên "all") rồi CHẠY
tệp này (nhấp đúp, hoặc nút Run của trình soạn thảo). Không phải gõ tham số dòng lệnh.

Tệp tạo ra:
- dist/Updater.exe          đi kèm phần mềm, tự tải và cài bản mới trên máy người dùng
- dist/<app_name>-Setup.exe cài phần mềm lên máy mới (đóng sẵn nơi tải và khóa công khai)

Làm sau khi đã có khóa ký (run_keygen.py) và đã điền "server" trong data/update_information.json.
Chạy được bằng bất kỳ Python nào trên máy (tự dùng .venv_update).
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence

from launcher import ROOT, call_venv, run

# ╔════════════════════════════════════════════════════════════════════════════════════════════════════╗
# ║  THÔNG SỐ ĐÓNG GÓI — sửa ở đây rồi chạy tệp                                                         ║
# ╚════════════════════════════════════════════════════════════════════════════════════════════════════╝

# Đóng gói tệp nào:
#   "all"      cả hai tệp (dùng cho lần đầu, hoặc khi không chắc)
#   "updater"  chỉ Updater.exe: làm lại khi sửa mã trong updater/
#   "setup"    chỉ <app_name>-Setup.exe: làm lại khi sửa mã trong updater/, hoặc khi đổi
#              server / app_name / exe_name / khóa ký
TARGET = "all"

# ══════════════════════════════════ Hết phần thông số ══════════════════════════════════

TARGETS = ("all", "updater", "setup")
PROJECT_ROOT = ROOT.parent
CONFIG_FILE = PROJECT_ROOT / "data" / "update_information.json"
PUBLIC_KEY_FILE = ROOT / "keys" / "public_key.txt"
ICON = PROJECT_ROOT / "assets" / "images" / "ico" / "ico.ico"
BUILD_DIR = ROOT / "build"


def _pyinstaller(name: str, entry: str, *options: str) -> None:
    """Gọi PyInstaller tạo một tệp dist/<name>.exe."""
    code = call_venv("-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--log-level", "WARN",
                     "--name", name, "--icon", str(ICON),
                     "--distpath", str(ROOT / "dist"), "--workpath", str(BUILD_DIR), "--specpath", str(BUILD_DIR),
                     "--paths", str(ROOT),
                     # Thiếu module này thì exe không kiểm được chữ ký
                     "--hidden-import", "Crypto.Signature.eddsa",
                     *options, str(ROOT / entry))
    if code != 0:
        raise SystemExit(f"PyInstaller lỗi (mã {code}) khi đóng gói {name}.exe")
    print(f"Đã tạo {ROOT / 'dist' / name}.exe", flush=True)


def build_updater() -> None:
    """Updater.exe chạy ngầm nên không có cửa sổ console."""
    _pyinstaller("Updater", "updater_entry.py", "--noconsole")


def build_setup() -> None:
    """<app_name>-Setup.exe: đóng sẵn nơi tải và khóa công khai để máy mới biết tải ở đâu, tin chữ ký nào."""
    section = json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig"))["Update_app"]
    if not PUBLIC_KEY_FILE.is_file():
        raise SystemExit(f"Không thấy {PUBLIC_KEY_FILE}. Chưa có khóa thì chạy run_keygen.py; "
                         "đã có khóa ở máy khác thì chép cả thư mục keys sang đây.")
    bundled = {key: section[key] for key in ("server", "app_name", "exe_name")}
    bundled["current_version"] = "0"
    bundled["public_key"] = PUBLIC_KEY_FILE.read_text(encoding="ascii").strip()
    BUILD_DIR.mkdir(exist_ok=True)
    config = BUILD_DIR / "update_information.json"
    config.write_text(json.dumps({"Update_app": bundled}, ensure_ascii=False, indent=4), encoding="utf-8")
    _pyinstaller(f"{section['app_name']}-Setup", "setup_entry.py", "--console", "--add-data", f"{config};data")


def main(argv: Sequence[str]) -> int:
    """Đóng gói theo TARGET ở đầu tệp. Gõ thêm `updater` hoặc `setup` trên dòng lệnh (nếu có) thì thắng TARGET."""
    if TARGET not in TARGETS:
        raise SystemExit(f"TARGET = {TARGET!r} không hợp lệ. Chọn một trong: {', '.join(TARGETS)}.")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("target", nargs="?", choices=TARGETS, default=TARGET)
    target = parser.parse_args(argv).target
    if target in ("all", "updater"):
        build_updater()
    if target in ("all", "setup"):
        build_setup()
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    run(main)
