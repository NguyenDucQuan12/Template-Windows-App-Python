#!/usr/bin/env python3
"""
Tạo dự án app mới từ dự án mẫu Template-Windows-App-Python mà KHÔNG cần đọc nội dung mẫu.

Ví dụ:
    python new_app.py --name QLKho --title "Quản lý kho" --db QLKhoDB --out ./QLKho
    python new_app.py --name QLKho --title "Quản lý kho" --out ./QLKho --source "D:/8. Project/Template-Windows-App-Python"
    python new_app.py ... --hide-nav database,chat      # bỏ các trang demo khỏi thanh điều hướng

Việc script làm:
  1. Lấy mẫu: git clone --depth 1 từ GitHub (mặc định) hoặc từ thư mục --source. Thư mục --source là
     repo git thì cũng `git clone` (chỉ lấy tệp ĐÃ COMMIT -> không bao giờ chép nhầm khóa ký, .env,
     cấu hình CSDL nhúng... đang nằm trên máy); không phải repo git thì sao chép rồi xóa các tệp bí mật.
  2. Bỏ .git, __pycache__, .venv*, .env, ảnh minh họa README (assets/github) và README dài của mẫu.
  3. Đổi tên app trong utils/constants.py, tên CSDL mặc định, tên exe, update_information.json
     (app_name, exe_name, phiên bản 0.0.1, XÓA public_key của mẫu: app mới phải tự tạo khóa ký riêng).
  4. (Tùy chọn) bỏ các trang demo khỏi build_nav_items() – mã nguồn của trang vẫn giữ nguyên.
  5. Ghi TEMPLATE_VERSION.txt (commit của mẫu), git init (trừ khi --no-git-init).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_SOURCE = "https://github.com/NguyenDucQuan12/Template-Windows-App-Python.git"
IGNORE_NAMES = {".git", "__pycache__", ".venv", ".venv_source", ".env", ".vscode", "output", "build", "dist",
                "settings.local.json", "CLAUDE.local.md", "_claude_skill_setup"}
# Tệp/thư mục bí mật hoặc theo máy, có thể nằm trong thư mục mẫu trên máy (bị .gitignore nhưng vẫn ở đó).
# Chỉ cần khi --source là thư mục KHÔNG phải repo git (repo git thì clone, không chép các tệp này).
SECRET_PATHS = ("update_app/keys", "update_app/build", "update_app/dist", "update_app/releases",
                "update_app/.pytest_cache", "update_server/logs", "src/core/_embedded_db.py", "data/database.json",
                "data/email.json", "data/scheduled_tasks.json", "data/backup/scheduler.json",
                "app_config.json", "src/config/login_information.json",
                "assets/config/google_client_secret.json", "assets/config/facebook_app_secret.json")
SECRET_GLOBS = ("data/db_provision*.json", "update_server/releases/*/**/*", "**/*.pem", "**/*.key", "**/*.pfx", "**/*.bak")
# Không đổi tên trong các thư mục này (skill + tài liệu Claude giữ nguyên để còn đối chiếu với mẫu)
NO_RENAME_DIRS = {".claude", "docs"}
TEXT_SUFFIXES = {".py", ".json", ".md", ".txt", ".example", ".sql", ".cfg", ".ini"}

# Trang demo có thể bỏ khỏi thanh điều hướng: khóa -> (tên hằng NAV, dòng import của lớp trang)
NAV_DEMOS = {
    "database": ("DATABASE_NAV", "from gui.database_window import DatabasePage\n"),
    "chat": ("CHAT_NAV", None),
    "schedule": ("SCHEDULE_NAV", "from gui.schedule_window import SchedulePage\n"),
    "home": ("HOME_NAV", "from gui.home_window import HomePage\n"),
}


def run(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def fetch_template(source: str, ref: str, workdir: Path) -> tuple[Path, str]:
    """Trả về (thư mục mẫu, commit). Không đọc nội dung tệp."""
    dest = workdir / "template"
    if os.path.isdir(source):
        src = Path(source)
        try:
            commit = run(["git", "rev-parse", "HEAD"], cwd=src)
        except (subprocess.CalledProcessError, FileNotFoundError):
            return src, "(không xác định - thư mục không phải git)"
        # Repo git trên máy: clone để chỉ lấy tệp đã commit (thay đổi chưa commit KHÔNG được lấy)
        if run(["git", "status", "--porcelain"], cwd=src):
            print("Lưu ý: thư mục mẫu có thay đổi chưa commit - app mới chỉ lấy phần đã commit.")
        cmd = ["git", "clone", "-q", "--no-hardlinks"]
        if ref:
            cmd += ["--branch", ref]
        run(cmd + [str(src.resolve()), str(dest)])
        return dest, run(["git", "rev-parse", "HEAD"], cwd=dest)
    cmd = ["git", "clone", "-q", "--depth", "1"]
    if ref:
        cmd += ["--branch", ref]
    run(cmd + [source, str(dest)])
    return dest, run(["git", "rev-parse", "HEAD"], cwd=dest)


def copy_tree(src: Path, out: Path) -> None:
    def ignore(_dir, names):
        return [n for n in names if n in IGNORE_NAMES or n.startswith(".venv") or
                (n.startswith(".env") and n != ".env.example")]
    shutil.copytree(src, out, ignore=ignore)
    remove_secrets(out)


def remove_secrets(out: Path) -> None:
    """Xóa tệp bí mật/theo máy lỡ được chép theo (khóa ký phát hành, cấu hình CSDL nhúng...)."""
    for rel in SECRET_PATHS:
        target = out / rel
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        elif target.exists():
            target.unlink()
    for pattern in SECRET_GLOBS:
        for target in out.glob(pattern):
            if target.is_file() and ".claude" not in target.parts:
                target.unlink()


def sub_file(path: Path, pattern: str, repl: str, *, count: int = 0, flags: int = 0) -> int:
    text = path.read_text(encoding="utf-8")
    new, n = re.subn(pattern, repl, text, count=count, flags=flags)
    if n:
        path.write_text(new, encoding="utf-8")
    return n


def py_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def rename_app(out: Path, name: str, title: str, db: str) -> list[str]:
    notes = []
    constants = out / "src" / "utils" / "constants.py"
    replacements = {
        "APP_NAME_SYSTEM": py_str(name),
        "APP_TITLE": py_str(title),
        "APP_FOLDER_LOG": py_str(f"{name}_logs"),
        "APP_FOLDER_DATA": py_str(name),
        "APP_MUTEX_NAME": 'r"Local\\' + name + '.SingleInstance"',
    }
    for key, value in replacements.items():
        if not sub_file(constants, rf"^{key}\s*=.*$", lambda _m, k=key, v=value: f"{k} = {v}",
                        count=1, flags=re.M):
            notes.append(f"Không tìm thấy {key} trong constants.py - cần sửa tay")

    # Tên exe / tên chương trình trên SQL Server trước, rồi tới tên CSDL mặc định
    for path in out.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES or path.name == "README.md":
            continue
        if NO_RENAME_DIRS & set(path.relative_to(out).parts):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        new = (text.replace("DucQuan.exe", f"{name}.exe")
                   .replace("DucQuanApp.Backup", f"{name}.Backup")
                   .replace("DucQuanApp.Benchmark", f"{name}.Benchmark")
                   .replace('prog="DucQuan"', f'prog="{name}"')
                   .replace("DucQuanApp", db))
        if new != text:
            path.write_text(new, encoding="utf-8")

    update = out / "data" / "update_information.json"
    if update.exists():
        info = json.loads(update.read_text(encoding="utf-8"))
        block = info.get("Update_app", {})
        block["app_name"] = name
        block["current_version"] = "0.0.1"
        block["exe_name"] = f"{name}.exe"
        # Khóa công khai của MẪU không được dùng cho app mới: ai giữ khóa bí mật của mẫu sẽ đẩy được
        # bản cập nhật xuống máy cài app mới. Tạo khóa riêng: update_app/tools/keygen.py
        block["public_key"] = ""
        update.write_text(json.dumps(info, ensure_ascii=False, indent=4), encoding="utf-8")
        notes.append("data/update_information.json: sửa 'server' (nơi phát hành), rồi tạo khóa ký riêng "
                     "(update_app/tools/keygen.py) - xem docs/HUONG_DAN_CAP_NHAT_PHAN_MEM.md")

    # Nơi phát hành của mẫu là máy chủ thật của người khác: app mới phải tự điền, không phát hành nhầm vào đó
    publish = out / "update_app" / "publish_settings.json"
    if publish.exists():
        settings = json.loads(publish.read_text(encoding="utf-8"))
        settings["release_root"] = ""
        publish.write_text(json.dumps(settings, ensure_ascii=False, indent=4), encoding="utf-8")
        notes.append("update_app/publish_settings.json: điền 'release_root' (nơi publish.py ghi bản phát hành)")

    exe = out / "assets" / "pyinstaller" / "exe_config.json"
    if exe.exists():
        cfg = json.loads(exe.read_text(encoding="utf-8"))
        for option in cfg.get("pyinstallerOptions", []):
            if option.get("optionDest") == "name":
                option["value"] = name
        exe.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
        notes.append("assets/pyinstaller/exe_config.json: sửa các đường dẫn tuyệt đối D:/Project/... theo máy đóng gói")
    if (out / "assets" / "pyinstaller" / "exe_config_updater.json").exists():
        notes.append("assets/pyinstaller/exe_config_updater.json (đóng gói Updater.exe): sửa đường dẫn "
                     "filenames, icon_file, pathex theo thư mục app mới")
    return notes


def hide_nav(out: Path, keys: list[str]) -> list[str]:
    """Bỏ NavItem của các trang demo khỏi build_nav_items(); giữ nguyên mã nguồn trang."""
    notes = []
    nav = out / "src" / "gui" / "navigation.py"
    text = nav.read_text(encoding="utf-8")
    for key in keys:
        if key not in NAV_DEMOS:
            notes.append(f"--hide-nav: không biết trang '{key}' (chọn trong {', '.join(NAV_DEMOS)})")
            continue
        const, import_line = NAV_DEMOS[key]
        marker = text.find(f"name={const},")
        start = text.rfind("NavItem(", 0, marker) if marker >= 0 else -1
        if start < 0:
            notes.append(f"--hide-nav: không thấy NavItem của {const}")
            continue
        depth, i = 0, start + len("NavItem")
        while i < len(text):
            depth += {"(": 1, ")": -1}.get(text[i], 0)
            i += 1
            if depth == 0:
                break
        if text[i:i + 1] == ",":
            i += 1
        line_start = text.rfind("\n", 0, start) + 1
        line_end = text.find("\n", i)
        text = text[:line_start] + text[line_end + 1:]
        if import_line:
            text = text.replace(import_line, "")
        text = re.sub(rf"^\s+{const},\n", "", text, count=1, flags=re.M)
        notes.append(f"Đã bỏ trang '{key}' khỏi thanh điều hướng")
    nav.write_text(text, encoding="utf-8")
    return notes


def write_readme(out: Path, title: str, name: str, commit: str) -> None:
    (out / "README.md").write_text(
        f"# {title}\n\n"
        f"Phần mềm Windows viết bằng Python (CustomTkinter + SQL Server), tạo từ dự án mẫu\n"
        f"[Template-Windows-App-Python](https://github.com/NguyenDucQuan12/Template-Windows-App-Python)"
        f" (commit `{commit[:7]}`).\n\n"
        "Tài liệu: `docs/database/` (tạo CSDL bằng SSMS), `docs/HUONG_DAN_CAP_NHAT_PHAN_MEM.md` (đóng gói,\n"
        "phát hành, cập nhật tự động), `docs/HUONG_DAN_CLAUDE.md` (làm việc với Claude).\n\n"
        "## Chạy mã nguồn\n\n"
        "```\n"
        "python -m venv .venv_source --prompt=\"virtual environment source\"\n"
        ".venv_source\\Scripts\\activate\n"
        "python -m pip install -r requirements.txt\n"
        "copy .env.example .env   & rem rồi điền thông số\n"
        "python src/main.py\n"
        "```\n\n"
        "## Kiểm thử\n\n"
        "```\npython -m unittest discover -s tests -t . -v\n```\n",
        encoding="utf-8")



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
    parser = argparse.ArgumentParser(description="Tạo app mới từ Template-Windows-App-Python")
    parser.add_argument("--name", required=True, help="Tên hệ thống, không dấu, không cách (vd QLKho)")
    parser.add_argument("--title", required=True, help="Tên hiển thị (vd 'Quản lý kho')")
    parser.add_argument("--db", help="Tên CSDL mặc định (mặc định: <name>App)")
    parser.add_argument("--out", required=True, help="Thư mục dự án mới (chưa tồn tại)")
    parser.add_argument("--source", default=DEFAULT_SOURCE, help="URL git hoặc thư mục mẫu trên máy")
    parser.add_argument("--ref", default="", help="Nhánh/tag của mẫu (mặc định nhánh chính)")
    parser.add_argument("--hide-nav", default="", help="Bỏ trang demo khỏi điều hướng: database,chat,schedule,home")
    parser.add_argument("--keep-readme", action="store_true", help="Giữ README dài và ảnh assets/github của mẫu")
    parser.add_argument("--no-git-init", action="store_true")
    args = parser.parse_args()

    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", args.name):
        parser.error("--name chỉ gồm chữ không dấu, số, dấu gạch dưới và bắt đầu bằng chữ")
    out = Path(args.out).resolve()
    if out.exists() and any(out.iterdir()):
        parser.error(f"Thư mục {out} đã tồn tại và không rỗng")
    if out.exists():
        out.rmdir()
    db = args.db or f"{args.name}App"

    with tempfile.TemporaryDirectory() as tmp:
        src, commit = fetch_template(args.source, args.ref, Path(tmp))
        copy_tree(src, out)

    notes = rename_app(out, args.name, args.title, db)
    if args.hide_nav:
        notes += hide_nav(out, [k.strip() for k in args.hide_nav.split(",") if k.strip()])
    if not args.keep_readme:
        shutil.rmtree(out / "assets" / "github", ignore_errors=True)
        write_readme(out, args.title, args.name, commit)
    (out / "TEMPLATE_VERSION.txt").write_text(
        f"source={args.source}\ncommit={commit}\n"
        "# Commit của dự án mẫu lúc tạo app. Dùng với template_changes.py --since <commit> để lấy thay đổi mới.\n",
        encoding="utf-8")
    if not args.no_git_init:
        try:
            run(["git", "init", "-q", "-b", "main"], cwd=out)
        except (subprocess.CalledProcessError, FileNotFoundError):
            notes.append("Không chạy được git init")

    print(f"Đã tạo: {out}")
    print(f"Mẫu: {args.source} @ {commit}")
    print(f"APP_NAME_SYSTEM={args.name}  APP_TITLE={args.title}  CSDL={db}")
    for note in notes:
        print(f"- {note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
