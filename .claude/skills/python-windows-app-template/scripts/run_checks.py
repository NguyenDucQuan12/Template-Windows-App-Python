#!/usr/bin/env python3
"""
Chạy toàn bộ bước kiểm tra của dự án (theo mẫu Template-Windows-App-Python) và in bảng tổng kết.

Chạy ở thư mục gốc dự án, trong môi trường ảo của dự án (.venv_source):
    python run_checks.py                 # mặc định: Windows = full, máy khác = quick
    python run_checks.py --level quick   # biên dịch + SQL + bí mật + test không cần giao diện
    python run_checks.py --level full    # quick + test giao diện (cần màn hình Windows)
    python run_checks.py --level db      # test tích hợp với CSDL THỬ NGHIỆM (cần APP_TEST_DB_*)
    python run_checks.py --lint          # thêm pylint -E (chỉ lỗi) nếu đã cài pylint
    python run_checks.py --only test_inventory_service   # chỉ chạy một/vài module test

Quy ước tên tệp test:
  tests/test_*gui*.py, tests/test_app_smoke.py   -> test giao diện (level full)
  tests/test_*integration*.py                    -> test tích hợp CSDL (level db)
  các tests/test_*.py còn lại                     -> test nhanh (level quick)
  update_app/tests (pytest)                      -> test trình cập nhật (mọi level trừ db), chạy bằng
                                                    update_app/.venv_update nếu có, không thì bỏ qua.
Mã thoát 0 khi mọi bước đạt.
"""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SECRET_RE = re.compile(r"""(password|passwd|pwd|secret)\s*=\s*['"]([^'"\s]{3,})['"]""", re.I)
# Tệp ví dụ có sẵn của mẫu (hash.py: ví dụ trong __main__; test_database_load.py: công cụ đo tải)
SECRET_ALLOW = ("hide_password.txt", "test_database_load.py", "hash.py")
PLACEHOLDERS = re.compile(r"^(x+|\*+|\.+|<.*>|your.*|viet_.*)$", re.I)
TRACKED_FORBIDDEN = (".env", "data/database.json", "data/email.json", "data/scheduled_tasks.json",
                     "src/core/_embedded_db.py", "update_app/keys", "*.pem", "*.key", "*.pfx",
                     "data/db_provision*.json")


def run(cmd, cwd, env=None):
    print(f"\n$ {' '.join(str(c) for c in cmd)}", flush=True)
    return subprocess.run(cmd, cwd=cwd, env=env).returncode == 0


def classify(name: str) -> str:
    if "integration" in name:
        return "db"
    if "gui" in name or name == "test_app_smoke":
        return "full"
    return "quick"


def check_secrets(root: Path) -> bool:
    ok = True
    for path in (root / "src").rglob("*.py"):
        if path.name in SECRET_ALLOW:
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            match = SECRET_RE.search(line)
            if match and not PLACEHOLDERS.match(match.group(2)) and "example" not in line.lower():
                print(f"  Nghi viết cứng bí mật: {path.relative_to(root)}:{number}: {stripped[:100]}")
                ok = False
    try:
        tracked = subprocess.run(["git", "ls-files", *TRACKED_FORBIDDEN], cwd=root,
                                 capture_output=True, text=True, check=False).stdout.split()
    except FileNotFoundError:
        tracked = []
    for name in tracked:
        print(f"  Tệp cấu hình theo máy đang nằm trong git: {name} (git rm --cached {name})")
        ok = False
    if ok:
        print("  Không thấy mật khẩu viết cứng hay tệp cấu hình theo máy trong git.")
    return ok


def updater_python(root: Path):
    """Python dùng để chạy test của update_app (môi trường ảo riêng của nó), None nếu không có."""
    app = root / "update_app"
    if not (app / "tests").is_dir():
        return None
    for candidate in (app / ".venv_update" / "Scripts" / "python.exe", app / ".venv_update" / "bin" / "python"):
        if candidate.is_file():
            return candidate
    return None



def _utf8_console() -> None:
    """Console Windows mặc định cp1252/cp437: chuyển sang UTF-8 để in được tiếng Việt."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass

def main() -> int:
    _utf8_console()
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--level", choices=["quick", "full", "db"],
                        default="full" if os.name == "nt" else "quick")
    parser.add_argument("--lint", action="store_true")
    parser.add_argument("--only", nargs="*", help="Tên module test (vd test_core) - bỏ qua phân loại")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    py = sys.executable
    results = []

    results.append(("Biên dịch src + tests", run([py, "-m", "compileall", "-q", "src", "tests"], root)))

    if (root / "assets" / "sql" / "migrations").is_dir():
        results.append(("Xung đột SQL", run([py, str(HERE / "check_sql_conflicts.py"), "--root", str(root)], root)))

    print("\n$ kiểm tra bí mật")
    results.append(("Bí mật / tệp cấu hình", check_secrets(root)))

    if args.lint:
        try:
            import pylint  # noqa: F401  pylint: disable=import-outside-toplevel,unused-import
            results.append(("pylint -E", run([py, "-m", "pylint", "-E", "src"], root)))
        except ImportError:
            print("\n(pylint chưa cài: python -m pip install pylint)")

    names = sorted(p.stem for p in (root / "tests").glob("test_*.py"))
    if args.only:
        selected = [n for n in names if n in args.only]
    elif args.level == "db":
        selected = [n for n in names if classify(n) == "db"]
    else:
        wanted = {"quick"} if args.level == "quick" else {"quick", "full"}
        selected = [n for n in names if classify(n) in wanted]

    env = dict(os.environ, PYTHONUTF8="1")
    if args.level == "db" and not os.environ.get("APP_TEST_DB_NAME"):
        print("\nThiếu APP_TEST_DB_SERVER / APP_TEST_DB_NAME: các test tích hợp sẽ tự bỏ qua (skipped).")
    if selected:
        results.append((f"unittest ({args.level}: {len(selected)} module)",
                        run([py, "-m", "unittest", *[f"tests.{n}" for n in selected], "-v"], root, env)))
    else:
        print("\nKhông có module test nào phù hợp.")

    if args.level != "db" and not args.only and (root / "update_app" / "tests").is_dir():
        updater_py = updater_python(root)
        if updater_py is None:
            print("\nBỏ qua test update_app: chưa có update_app/.venv_update (xem update_app/README.md).")
        else:
            results.append(("pytest update_app", run([str(updater_py), "-m", "pytest", "-q", "tests"],
                                                      root / "update_app", env)))

    if (root / "src" / "core" / "_embedded_db.py").exists() and args.level == "full":
        print("\nLưu ý: máy này có src/core/_embedded_db.py (cấu hình CSDL nhúng, có thể đã khóa). Các test "
              "test_app_smoke (setup) và DatabaseSettingsTests có thể LỖI vì tệp này chứ không phải vì mã nguồn.")

    print("\n================ TỔNG KẾT ================")
    for title, ok in results:
        print(f"  [{'ĐẠT ' if ok else 'LỖI '}] {title}")
    if os.name != "nt" and args.level != "db":
        print("  Lưu ý: không phải Windows - test DPAPI/giao diện có thể lỗi hoặc bị bỏ qua; chạy lại trên máy Windows.")
    return 0 if all(ok for _t, ok in results) else 1


if __name__ == "__main__":
    sys.exit(main())
