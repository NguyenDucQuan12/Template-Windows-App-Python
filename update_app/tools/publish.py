"""
Đóng gói + ký + phát hành một phiên bản mới.

CÁCH DÙNG THƯỜNG NGÀY: không gọi trực tiếp tệp này. Mở `update_app/run_publish.py`, sửa khối THÔNG SỐ ở đầu
tệp (BUILD_DIR, RELEASE_ROOT, VERSION, NOTES...) rồi chạy tệp đó. run_publish.py đổi các thông số ấy thành
tham số bên dưới và gọi tệp này bằng môi trường ảo .venv_update.

Gọi trực tiếp (máy build tự động, kiểm thử), trong thư mục update_app đã kích hoạt .venv_update:

    python tools/publish.py --build-dir ..\\output --release-root \\\\fileserver\\releases ^
        --version 1.0.1 --notes "Sửa lỗi đăng nhập"

Bỏ trống --version thì số cuối của bản đang phát hành được tự tăng (0.0.20 -> 0.0.21).

Các bước:
0. Kiểm tra bản build: không chứa mật khẩu/khóa (tools/audit.py) và chạy thử được
   (`<exe_name> --update-self-test`, bỏ qua bằng --no-self-test).
1. Gom tệp trong --build-dir (kết quả PyInstaller, phải có <exe_name>) + Updater.exe.
2. Sinh `data/update_information.json` cho gói: lấy từ --config, đặt current_version = --version
   và public_key = khóa công khai của khóa ký (nên máy cài luôn có đúng khóa để kiểm chữ ký).
3. Chép <app_name>-Setup.exe (build_exe.py tạo) ra <release-root>/<app_name>/ để cài lần đầu cho máy
   người dùng. Dừng nếu nơi tải hoặc khóa đóng sẵn trong đó khác cấu hình hiện tại.
4. Ghi gói vào <release-root>/<app_name>/packages/<app_name>-<version>.zip
5. Ghi bản kê khai + chữ ký: latest.json, latest.json.sig (và bản lưu history/<version>.json).

--release-root là thư mục (ổ đĩa hoặc thư mục chia sẻ \\\\server\\share). Nếu máy khách tải
qua HTTP thì cho máy chủ web phục vụ tĩnh chính thư mục này.
"""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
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
from updater.fsutil import file_sha256, retry  # noqa: E402
from updater.manifest import parse_manifest, parse_version  # noqa: E402
from audit import audit_build  # noqa: E402  (tools/audit.py, cùng thư mục)

PROJECT_ROOT = ROOT.parent
SKIP_DIRS = {WORK_DIR_NAME, "__pycache__"}
# Các trường đóng sẵn trong Setup.exe phải khớp với cấu hình đang phát hành
SETUP_FIELDS = ("server", "app_name", "exe_name", "public_key")


def _read_private_key(path: Path, passphrase: Optional[str]) -> tuple[str, Optional[str]]:
    """Đọc khóa bí mật; khóa có mật khẩu mà chưa truyền thì lấy từ UPDATE_KEY_PASSPHRASE hoặc hỏi."""
    if not path.is_file():
        raise SystemExit(f"Không thấy khóa ký {path}.\n- Đã có khóa ở máy khác: chép cả thư mục keys sang đây."
                         "\n- Chưa từng tạo khóa: chạy run_keygen.py (gọi tools\\keygen.py)")
    pem = path.read_text(encoding="ascii")
    if "ENCRYPTED" in pem and passphrase is None:
        passphrase = os.environ.get("UPDATE_KEY_PASSPHRASE") or getpass.getpass("Mật khẩu khóa ký: ")
    try:
        signing.public_key_of(pem, passphrase)
    except ValueError as exc:
        raise SystemExit("Sai mật khẩu khóa ký, hoặc tệp khóa bị hỏng.") from exc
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
                         "chưa hỗ trợ cờ này (phần mềm cũ), đặt SELF_TEST = False ở đầu run_publish.py "
                         "(gọi thẳng tools/publish.py thì thêm --no-self-test).")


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


def _write_atomic(path: Path, data: bytes) -> None:
    """
    Ghi tệp tạm rồi đổi tên: máy khách không bao giờ đọc phải tệp ghi dở. Có thử lại, vì Windows không
    cho thay tệp đúng lúc một máy khách đang đọc nó.
    """
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    retry(lambda: os.replace(tmp, path))


def read_setup_config(setup_exe: Path) -> dict:
    """Cấu hình đóng sẵn trong <app_name>-Setup.exe (build_exe.py đưa vào)."""
    from PyInstaller.archive.readers import CArchiveReader  # pylint: disable=import-outside-toplevel
    try:
        reader = CArchiveReader(str(setup_exe))
        name = next(item for item in reader.toc if item.replace("\\", "/") == "data/update_information.json")
        return json.loads(reader.extract(name))[SECTION]
    except Exception as exc:  # pylint: disable=broad-except
        raise SystemExit(f"{setup_exe} không phải trình cài đặt do build_exe.py tạo: {exc}") from exc


def copy_setup(setup_exe: Path, app_root: Path, section: dict) -> None:
    """Chép trình cài đặt ra nơi phát hành; từ chối bản đóng gói với nơi tải hoặc khóa đã cũ."""
    bundled = read_setup_config(setup_exe)
    changed = [f"{key}: {bundled.get(key)!r} -> {section.get(key)!r}"
               for key in SETUP_FIELDS if bundled.get(key) != section.get(key)]
    if changed:
        raise SystemExit(f"{setup_exe.name} được đóng gói với cấu hình cũ:\n  " + "\n  ".join(changed)
                         + "\nĐóng gói lại: chạy build_exe.py (TARGET = \"setup\")")
    target = app_root / setup_exe.name
    if target.is_file() and file_sha256(target) == file_sha256(setup_exe):
        return      # Không đổi thì không đụng vào (có thể đang có người chạy nó)
    app_root.mkdir(parents=True, exist_ok=True)
    try:
        _write_atomic(target, setup_exe.read_bytes())
    except PermissionError as exc:
        raise SystemExit(f"Không thay được {target}: đang có máy chạy trình cài đặt. Chờ một lát rồi "
                         "phát hành lại.") from exc


def publish(*, version: str, build_dir: Path, release_root: Path, config_path: Path,
            key_path: Path, updater_exe: Optional[Path], notes: str = "",
            force_restart: bool = False, passphrase: Optional[str] = None,
            self_test: bool = False, setup_exe: Optional[Path] = None) -> dict:
    """
    Phát hành; trả bản kê khai đã ghi. Dùng được từ mã (kiểm thử) lẫn dòng lệnh.
    `self_test`=True: chạy thử bản build ngay trên máy này, và yêu cầu Updater trên máy người dùng
    chạy thử sau khi thay tệp (dòng lệnh bật mặc định; hàm để False cho kiểm thử dùng exe giả).
    """
    parse_version(version)
    raw_config = json.loads(config_path.read_text(encoding="utf-8-sig"))
    section = dict(raw_config[SECTION])
    app_name = section["app_name"]
    exe_name = section.get("exe_name")
    if not exe_name:
        raise SystemExit(f"{config_path} thiếu 'exe_name'")
    if not (build_dir / exe_name).is_file():
        raise SystemExit(f"Không thấy {exe_name} trong {build_dir}")
    if updater_exe is not None and not updater_exe.is_file():
        raise SystemExit(f"Không thấy {updater_exe}. Đóng gói trước: chạy build_exe.py (TARGET = \"updater\")")
    if setup_exe is not None and not setup_exe.is_file():
        raise SystemExit(f"Không thấy {setup_exe}. Đóng gói trước: chạy build_exe.py (TARGET = \"setup\")")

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
    public_key = signing.public_key_of(pem, passphrase)
    if section.get("public_key") and section["public_key"] != public_key:
        print(f"CẢNH BÁO: khóa đang ký khác 'public_key' trong {config_path.name}. Các máy đã cài bằng khóa "
              "cũ sẽ KHÔNG nhận bản này, phải cài lại bằng Setup.exe. Nếu chủ ý đổi khóa, hãy ghi khóa "
              f"công khai mới vào tệp đó: {public_key}")
    section["current_version"] = version
    section["public_key"] = public_key
    section.pop("allow_unsigned", None)
    package_config = {**raw_config, SECTION: section}

    app_root = release_root / app_name
    latest_file = app_root / "latest.json"
    if latest_file.exists():
        current = parse_manifest(latest_file.read_bytes())
        if parse_version(version) <= current.parsed_version:
            raise SystemExit(f"Phiên bản {version} phải lớn hơn bản đang phát hành {current.version}. "
                             "Để trống số phiên bản (VERSION = \"\" trong run_publish.py) thì công cụ tự tăng.")

    packages = app_root / "packages"
    packages.mkdir(parents=True, exist_ok=True)
    package_name = f"{app_name}-{version}.zip"
    package_path = packages / package_name
    if package_path.exists():
        raise SystemExit(f"Đã có gói {package_path}")

    if setup_exe is not None:
        copy_setup(setup_exe, app_root, section)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_zip = Path(tmp) / package_name
        build_package(build_dir, updater_exe, package_config, tmp_zip)
        shutil.copyfile(tmp_zip, package_path.with_name(package_name + ".tmp"))
        retry(lambda: os.replace(package_path.with_name(package_name + ".tmp"), package_path))

    manifest = {
        "app_name": app_name,
        "version": version,
        "package": f"packages/{package_name}",
        "sha256": file_sha256(package_path),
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
    return manifest


def next_version(release_root: Path, app_name: str, fallback: str) -> str:
    """
    Phiên bản kế tiếp = tăng số cuối của bản đang phát hành (latest.json). Chưa phát hành lần nào thì
    tăng từ `fallback` (current_version trong cấu hình). Bản thử (1.1.0b1...) phải ghi rõ số phiên bản.
    """
    latest = release_root / app_name / "latest.json"
    base = parse_manifest(latest.read_bytes()).parsed_version if latest.exists() else parse_version(fallback)
    if base.pre or base.dev is not None or base.post is not None or base.local:
        raise SystemExit(f"Bản hiện tại {base} không phải dạng số thuần; hãy ghi rõ số phiên bản "
                         "(VERSION trong run_publish.py, hoặc --version)")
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
                        help="Thư mục chứa kết quả build của phần mềm (có exe_name). BUILD_DIR trong run_publish.py")
    parser.add_argument("--release-root", type=Path,
                        help="Nơi phát hành nhìn từ máy này. RELEASE_ROOT trong run_publish.py")
    parser.add_argument("--config", type=Path, default=PROJECT_ROOT / "data" / "update_information.json")
    parser.add_argument("--key", type=Path, default=ROOT / "keys" / "private_key.pem")
    parser.add_argument("--updater", type=Path, default=ROOT / "dist" / "Updater.exe")
    parser.add_argument("--no-updater", action="store_true", help="Không kèm Updater.exe vào gói")
    parser.add_argument("--setup", type=Path, help="Trình cài lần đầu. Mặc định: dist/<app_name>-Setup.exe")
    parser.add_argument("--no-setup", action="store_true", help="Không chép trình cài lần đầu ra nơi phát hành")
    parser.add_argument("--notes", default=None, help="Bỏ trống khi chạy tay: được hỏi trước khi phát hành")
    parser.add_argument("--force-restart", action="store_true",
                        help="Bản vá khẩn: phần mềm đang mở tự khởi động lại ngay khi tải xong")
    parser.add_argument("--no-self-test", action="store_true",
                        help=f"Không chạy thử '{SELF_TEST_FLAG}' (chỉ dùng cho bản build cũ chưa hỗ trợ cờ này)")
    parser.add_argument("--confirm", action="store_true",
                        help="Luôn in bảng tóm tắt và hỏi xác nhận (run_publish.py dùng khi CONFIRM = True)")
    parser.add_argument("-y", "--yes", action="store_true", help="Không hỏi gì (chạy tự động)")
    args = parser.parse_args()

    build_dir, release_root = args.build_dir, args.release_root
    for value, option, name in ((build_dir, "--build-dir", "BUILD_DIR"), (release_root, "--release-root", "RELEASE_ROOT")):
        if value is None:
            raise SystemExit(f"Thiếu {option}: điền {name} ở đầu tệp run_publish.py (hoặc truyền tham số này)")

    version = args.version
    interactive = sys.stdin is not None and sys.stdin.isatty()
    asked = interactive and not args.yes
    if args.confirm and not args.yes and not interactive:
        # Được yêu cầu "luôn hỏi" mà không có bàn phím để hỏi: dừng lại, không lặng lẽ phát hành
        raise SystemExit("CONFIRM = True nhưng nơi chạy không nhận được bàn phím (ví dụ khung Output của trình soạn "
                         "thảo) nên không hỏi xác nhận được. Hãy chạy trong cửa sổ lệnh (Terminal) hoặc nhấp đúp "
                         "tệp; nếu chấp nhận phát hành không hỏi thì đặt CONFIRM = False trong run_publish.py.")
    section = json.loads(args.config.read_text(encoding="utf-8-sig"))[SECTION]
    if version is None:
        version = next_version(release_root, section["app_name"], section.get("current_version", "0.0.0"))
    notes = args.notes
    if notes is None:
        notes = _ask("Ghi chú phát hành (Enter để bỏ trống): ") if asked else ""
    # Số phiên bản do công cụ tự chọn, hoặc người chạy yêu cầu (--confirm): cho xem lại trước khi phát hành
    if asked and (args.confirm or args.version is None):
        print(f"  Phiên bản   : {version}\n  Bản build   : {build_dir}\n  Nơi phát hành: {release_root}\n"
              f"  Ghi chú     : {notes or '(trống)'}\n"
              f"  Khởi động lại ngay: {'CÓ (bản vá khẩn)' if args.force_restart else 'không'}")
        if _ask("Phát hành? [y/N] ").lower() not in ("y", "yes", "c", "co", "có"):
            print("Đã hủy.")
            return 1

    setup_exe = args.setup or ROOT / "dist" / f"{section['app_name']}-Setup.exe"
    manifest = publish(
        version=version, build_dir=build_dir.resolve(),
        release_root=release_root, config_path=args.config, key_path=args.key,
        updater_exe=None if args.no_updater else args.updater.resolve(),
        setup_exe=None if args.no_setup else setup_exe.resolve(),
        notes=notes, force_restart=args.force_restart, self_test=not args.no_self_test)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"Đã phát hành {manifest['app_name']} {manifest['version']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
