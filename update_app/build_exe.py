"""
Đóng gói các exe của phần cập nhật vào update_app/dist. Nhấp đúp, hoặc:

    python build_exe.py              cả hai tệp
    python build_exe.py updater      Updater.exe: làm lại khi sửa mã trong updater/
    python build_exe.py setup        <app_name>-Setup.exe: làm lại khi sửa mã trong updater/, hoặc đổi
                                     server / app_name / exe_name / khóa ký

Chạy được bằng bất kỳ Python nào trên máy (tự dùng .venv_update).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from launcher import ROOT, call_venv, run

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
        raise SystemExit(f"Không thấy {PUBLIC_KEY_FILE}. Chưa có khóa thì chạy tools\\keygen.py --passphrase; "
                         "đã có khóa ở máy khác thì chép cả thư mục keys sang đây.")
    bundled = {key: section[key] for key in ("server", "app_name", "exe_name")}
    bundled["current_version"] = "0"
    bundled["public_key"] = PUBLIC_KEY_FILE.read_text(encoding="ascii").strip()
    BUILD_DIR.mkdir(exist_ok=True)
    config = BUILD_DIR / "update_information.json"
    config.write_text(json.dumps({"Update_app": bundled}, ensure_ascii=False, indent=4), encoding="utf-8")
    _pyinstaller(f"{section['app_name']}-Setup", "setup_entry.py", "--console", "--add-data", f"{config};data")


def main(argv: Sequence[str]) -> int:
    """Dòng lệnh đóng gói (xem docstring đầu tệp)."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("target", nargs="?", choices=("all", "updater", "setup"), default="all")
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
