"""
Đóng gói + ký + phát hành một phiên bản mới.

    python tools/publish.py --version 1.0.1 ^
        --build-dir ..\\output ^
        --release-root \\\\fileserver\\releases ^
        --notes "Sửa lỗi đăng nhập"

Không muốn gõ tham số: điền `build_dir`, `release_root` vào `update_app/publish_settings.json` rồi chạy
`python tools/publish.py` (hoặc nhấp đúp `publish.cmd`). Bỏ trống --version thì số cuối của bản đang
phát hành được tự tăng (0.0.20 -> 0.0.21). Tham số dòng lệnh luôn thắng tệp cài đặt.

Các bước:
0. Kiểm tra bản build: không chứa mật khẩu/khóa (tools/audit.py) và chạy thử được
   (`<exe_name> --update-self-test`, bỏ qua bằng --no-self-test).
1. Gom tệp trong --build-dir (kết quả PyInstaller, phải có <exe_name>) + Updater.exe.
2. Sinh `data/update_information.json` cho gói: lấy từ --config, đặt current_version = --version
   và public_key = khóa công khai của khóa ký (nên máy cài luôn có đúng khóa để kiểm chữ ký).
3. Ghi gói vào <release-root>/<app_name>/packages/<app_name>-<version>.zip
4. Ghi bản kê khai + chữ ký: latest.json, latest.json.sig (và bản lưu history/<version>.json).
5. Chép install.ps1 (đã điền sẵn nguồn = <server>/<app_name> lấy từ cấu hình) + install.cmd để cài
   lần đầu cho máy người dùng.

--release-root là thư mục (ổ đĩa hoặc thư mục chia sẻ \\\\server\\share). Nếu máy khách tải
qua HTTP thì cho máy chủ web phục vụ tĩnh chính thư mục này.
"""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# pylint: disable=wrong-import-position
from updater import signing  # noqa: E402
from updater.apply import SELF_TEST_FLAG, SELF_TEST_TIMEOUT  # noqa: E402
from updater.config import SECTION, WORK_DIR_NAME  # noqa: E402
from updater.manifest import parse_manifest, parse_version  # noqa: E402
from updater.source import join as source_join  # noqa: E402
from audit import audit_build  # noqa: E402  (tools/audit.py, cùng thư mục)

PROJECT_ROOT = ROOT.parent
SKIP_DIRS = {WORK_DIR_NAME, "__pycache__"}
SETTINGS_FILE = ROOT / "publish_settings.json"
# Dòng trong install.ps1 mà publish.py thay bằng nguồn thật khi chép ra nơi phát hành
INSTALL_SOURCE_LINE = '$DefaultSource = ""'
INSTALL_CMD = """@echo off
rem Cai dat lan dau: nhap dup tep nay (khong can quyen admin). Tham so (neu co) duoc chuyen cho install.ps1.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
if errorlevel 1 pause
"""


def _read_private_key(path: Path, passphrase: Optional[str]) -> tuple[str, Optional[str]]:
    """Đọc khóa bí mật; khóa có mật khẩu mà chưa truyền thì lấy từ UPDATE_KEY_PASSPHRASE hoặc hỏi."""
    pem = path.read_text(encoding="ascii")
    if "ENCRYPTED" in pem and passphrase is None:
        passphrase = os.environ.get("UPDATE_KEY_PASSPHRASE") or getpass.getpass("Mật khẩu khóa ký: ")
    return pem, passphrase


def self_test_build(exe: Path) -> None:
    """
    Chạy thử bản build trên máy phát hành: `<exe> --update-self-test` phải thoát với mã 0.
    Bắt lỗi thiếu module/tài nguyên TRƯỚC khi gói tới tay người dùng.
    """
    try:
        result = subprocess.run([str(exe), SELF_TEST_FLAG], cwd=str(exe.parent), capture_output=True,
                                timeout=SELF_TEST_TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SystemExit(f"DỪNG PHÁT HÀNH - không chạy thử được {exe.name}: {exc}") from exc
    if result.returncode != 0:
        output = (result.stdout + result.stderr).decode("utf-8", errors="replace").strip()
        raise SystemExit(f"DỪNG PHÁT HÀNH - {exe.name} {SELF_TEST_FLAG} trả mã {result.returncode}.\n"
                         f"{output[-2000:]}\nKiểm tra lại hiddenimports/datas khi đóng gói. Nếu bản build "
                         "chưa hỗ trợ cờ này (phần mềm cũ), dùng --no-self-test.")


def build_package(build_dir: Path, updater_exe: Optional[Path], config: dict, target: Path) -> None:
    """Tạo tệp zip của gói cập nhật."""
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        config_rel = "data/update_information.json"
        for path in sorted(build_dir.rglob("*")):
            rel_parts = path.relative_to(build_dir).parts
            if path.is_dir() or any(part in SKIP_DIRS for part in rel_parts):
                continue
            rel = "/".join(rel_parts)
            if rel.lower() == config_rel or (updater_exe and rel.lower() == updater_exe.name.lower()):
                continue    # Hai tệp này do công cụ tự thêm bên dưới
            archive.write(path, rel)
        if updater_exe:
            archive.write(updater_exe, updater_exe.name)
        archive.writestr(config_rel, json.dumps(config, ensure_ascii=False, indent=4))


def _sha256(path: Path) -> str:
    """Mã băm SHA-256 (hex) của tệp."""
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_atomic(path: Path, data: bytes) -> None:
    """Ghi tệp tạm rồi đổi tên: máy khách không bao giờ đọc phải tệp ghi dở."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def publish(*, version: str, build_dir: Path, release_root: Path, config_path: Path,
            key_path: Path, updater_exe: Optional[Path], notes: str = "",
            force_restart: bool = False, passphrase: Optional[str] = None,
            self_test: bool = False) -> dict:
    """
    Phát hành; trả bản kê khai đã ghi. Dùng được từ mã (kiểm thử) lẫn dòng lệnh.
    `self_test`=True: chạy thử bản build ngay trên máy này, và yêu cầu Updater trên máy người dùng
    chạy thử sau khi thay tệp (dòng lệnh bật mặc định; hàm để False cho kiểm thử dùng exe giả).
    """
    parse_version(version)
    raw_config = json.loads(config_path.read_text(encoding="utf-8"))
    section = dict(raw_config[SECTION])
    app_name = section["app_name"]
    exe_name = section.get("exe_name")
    if not exe_name:
        raise SystemExit(f"{config_path} thiếu 'exe_name'")
    if not (build_dir / exe_name).is_file():
        raise SystemExit(f"Không thấy {exe_name} trong {build_dir}")
    if updater_exe is not None and not updater_exe.is_file():
        raise SystemExit(f"Không thấy {updater_exe} (chạy build_updater.ps1 trước)")

    # Gói được phát tán tới mọi máy: không để mật khẩu/khóa lọt vào
    audit_errors, audit_warnings = audit_build(build_dir)
    for warning in audit_warnings:
        print("CẢNH BÁO:", warning)
    if audit_errors:
        raise SystemExit("DỪNG PHÁT HÀNH - bản build chứa thông tin nhạy cảm:\n  "
                         + "\n  ".join(audit_errors)
                         + "\nSửa cấu hình đóng gói (assets/pyinstaller/exe_config.json) rồi build lại.")

    if self_test:
        self_test_build(build_dir / exe_name)

    pem, passphrase = _read_private_key(key_path, passphrase)
    section["current_version"] = version
    section["public_key"] = signing.public_key_of(pem, passphrase)
    section.pop("allow_unsigned", None)
    package_config = {**raw_config, SECTION: section}

    app_root = release_root / app_name
    latest_file = app_root / "latest.json"
    if latest_file.exists():
        current = parse_manifest(latest_file.read_bytes())
        if parse_version(version) <= current.parsed_version:
            raise SystemExit(f"Phiên bản {version} phải lớn hơn bản đang phát hành {current.version}")

    packages = app_root / "packages"
    packages.mkdir(parents=True, exist_ok=True)
    package_name = f"{app_name}-{version}.zip"
    package_path = packages / package_name
    if package_path.exists():
        raise SystemExit(f"Đã có gói {package_path}")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_zip = Path(tmp) / package_name
        build_package(build_dir, updater_exe, package_config, tmp_zip)
        shutil.copyfile(tmp_zip, package_path.with_name(package_name + ".tmp"))
        os.replace(package_path.with_name(package_name + ".tmp"), package_path)

    manifest = {
        "app_name": app_name,
        "version": version,
        "package": f"packages/{package_name}",
        "sha256": _sha256(package_path),
        "size": package_path.stat().st_size,
        "released_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "force_restart": force_restart,
        "self_test": self_test,
        "notes": notes,
    }
    data = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
    signature = signing.sign(data, pem, passphrase).encode("ascii")
    parse_manifest(data)    # Tự kiểm lại trước khi công bố

    history = app_root / "history"
    history.mkdir(exist_ok=True)
    _write_atomic(history / f"{version}.json", data)
    _write_atomic(history / f"{version}.json.sig", signature)
    # Ghi chữ ký trước bản kê khai: máy khách đọc lệch nhịp chỉ thấy chữ ký sai và thử lại sau
    _write_atomic(app_root / "latest.json.sig", signature)
    _write_atomic(latest_file, data)

    write_installer(app_root, source_join(section["server"], app_name))
    return manifest


def write_installer(app_root: Path, default_source: str) -> None:
    """
    Chép install.ps1 ra nơi phát hành, điền sẵn nguồn mặc định (để chạy không cần -Source kể cả khi
    tệp được chép đi nơi khác), kèm install.cmd để người dùng chỉ cần nhấp đúp.
    """
    installer = ROOT / "tools" / "install.ps1"
    if not installer.is_file():
        return
    script = installer.read_text(encoding="utf-8-sig")
    if INSTALL_SOURCE_LINE in script:
        quoted = default_source.replace("'", "''")   # chuỗi nháy đơn của PowerShell
        script = script.replace(INSTALL_SOURCE_LINE, f"$DefaultSource = '{quoted}'", 1)
    # PowerShell 5.1 cần BOM để đọc đúng tiếng Việt; .cmd cần CRLF
    script = script.replace("\r\n", "\n").replace("\n", "\r\n")
    _write_atomic(app_root / "install.ps1", script.encode("utf-8-sig"))
    _write_atomic(app_root / "install.cmd", INSTALL_CMD.replace("\n", "\r\n").encode("ascii"))


def load_settings(path: Path) -> dict:
    """Đọc publish_settings.json (không có thì trả {})."""
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        raise SystemExit(f"{path} không phải JSON hợp lệ: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"{path} phải là một đối tượng JSON")
    return data


def next_version(release_root: Path, app_name: str, fallback: str) -> str:
    """
    Phiên bản kế tiếp = tăng số cuối của bản đang phát hành (latest.json). Chưa phát hành lần nào thì
    tăng từ `fallback` (current_version trong cấu hình). Bản thử (1.1.0b1...) phải ghi rõ --version.
    """
    latest = release_root / app_name / "latest.json"
    base = parse_manifest(latest.read_bytes()).parsed_version if latest.exists() else parse_version(fallback)
    if base.pre or base.dev is not None or base.post is not None or base.local:
        raise SystemExit(f"Bản hiện tại {base} không phải dạng số thuần; hãy ghi rõ --version")
    release = list(base.release)
    release[-1] += 1
    return ".".join(str(part) for part in release)


def _ask(prompt: str) -> str:
    """Hỏi một dòng; không đọc được (stdin là NUL/đã đóng) thì coi như trả lời trống."""
    try:
        return input(prompt).strip()
    except EOFError:
        print()
        return ""


def main() -> int:
    """Dòng lệnh phát hành (xem docstring đầu tệp)."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version",
                        help="Bỏ trống: tự tăng số cuối của bản đang phát hành (0.0.20 -> 0.0.21)")
    parser.add_argument("--build-dir", type=Path,
                        help="Thư mục chứa kết quả build của phần mềm (có exe_name). Mặc định: build_dir "
                             "trong publish_settings.json")
    parser.add_argument("--release-root", type=Path,
                        help="Mặc định: release_root trong publish_settings.json")
    parser.add_argument("--settings", type=Path, default=SETTINGS_FILE,
                        help="Tệp giá trị mặc định (đường dẫn tương đối tính từ thư mục chứa tệp)")
    parser.add_argument("--config", type=Path, default=PROJECT_ROOT / "data" / "update_information.json")
    parser.add_argument("--key", type=Path, default=ROOT / "keys" / "private_key.pem")
    parser.add_argument("--updater", type=Path, default=ROOT / "dist" / "Updater.exe")
    parser.add_argument("--no-updater", action="store_true", help="Không kèm Updater.exe vào gói")
    parser.add_argument("--notes", default=None, help="Bỏ trống khi chạy tay: được hỏi trước khi phát hành")
    parser.add_argument("--force-restart", action="store_true",
                        help="Bản vá khẩn: phần mềm đang mở tự khởi động lại ngay khi tải xong")
    parser.add_argument("--no-self-test", action="store_true",
                        help=f"Không chạy thử '{SELF_TEST_FLAG}' (chỉ dùng cho bản build cũ chưa hỗ trợ cờ này)")
    parser.add_argument("-y", "--yes", action="store_true", help="Không hỏi xác nhận")
    args = parser.parse_args()

    settings = load_settings(args.settings)

    def from_settings(key: str) -> Optional[Path]:
        value = settings.get(key)
        return (args.settings.parent / value).resolve() if isinstance(value, str) and value.strip() else None

    build_dir = args.build_dir or from_settings("build_dir")
    release_root = args.release_root or from_settings("release_root")
    for value, option, key in ((build_dir, "--build-dir", "build_dir"),
                               (release_root, "--release-root", "release_root")):
        if value is None:
            raise SystemExit(f"Thiếu {option}: truyền tham số này hoặc điền '{key}' trong {args.settings}")

    version = args.version
    asked = sys.stdin.isatty() and not args.yes
    if version is None:
        section = json.loads(args.config.read_text(encoding="utf-8-sig"))[SECTION]
        version = next_version(release_root, section["app_name"], section.get("current_version", "0.0.0"))
    notes = args.notes
    if notes is None:
        notes = str(settings.get("notes", ""))
        if asked:
            notes = _ask("Ghi chú phát hành (Enter để bỏ trống): ") or notes
    if asked and (args.version is None or args.build_dir is None or args.release_root is None):
        print(f"  Phiên bản   : {version}\n  Bản build   : {build_dir}\n  Nơi phát hành: {release_root}\n"
              f"  Ghi chú     : {notes or '(trống)'}\n  Khởi động lại ngay: {'có' if args.force_restart else 'không'}")
        if _ask("Phát hành? [y/N] ").lower() not in ("y", "yes", "c", "co", "có"):
            print("Đã hủy (chạy không người trông thì thêm -y).")
            return 1

    manifest = publish(
        version=version, build_dir=build_dir.resolve(),
        release_root=release_root, config_path=args.config, key_path=args.key,
        updater_exe=None if args.no_updater else args.updater.resolve(),
        notes=notes, force_restart=args.force_restart, self_test=not args.no_self_test)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"Đã phát hành {manifest['app_name']} {manifest['version']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
