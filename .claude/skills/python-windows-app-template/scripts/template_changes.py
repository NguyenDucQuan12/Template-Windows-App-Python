#!/usr/bin/env python3
"""
Liệt kê những gì dự án mẫu đã thay đổi kể từ commit mà skill được tóm tắt, để cập nhật skill
mà KHÔNG phải đọc lại toàn bộ dự án.

Ví dụ:
    python template_changes.py --since a42c35f7a98ea57f1ae9a18a23afcc90b7b556a8
    python template_changes.py --since a42c35f --source "D:/8. Project/Template-Windows-App-Python"
    python template_changes.py --since a42c35f --stat-only        # chỉ danh sách tệp
    python template_changes.py --since <commit trong TEMPLATE_VERSION.txt của app>   # cập nhật app đã tạo

Bỏ qua chính skill (.claude/), CLAUDE.md và docs/HUONG_DAN_CLAUDE.md để không tự kích hoạt cập nhật skill.

In ra: commit mới nhất, danh sách commit, thống kê tệp đổi, và diff đã lọc
(bỏ ảnh/nhị phân, __pycache__, README ảnh minh họa; diff mỗi tệp cắt ở --max-lines dòng).
"""
import argparse
import os
import subprocess
import sys
import tempfile

DEFAULT_SOURCE = "https://github.com/NguyenDucQuan12/Template-Windows-App-Python.git"
EXCLUDES = [":(exclude)assets/images", ":(exclude)assets/github", ":(exclude)*.pyc",
            ":(exclude)*/__pycache__/*", ":(exclude)*.png", ":(exclude)*.jpg", ":(exclude)*.gif",
            ":(exclude)*.ico", ":(exclude).claude", ":(exclude)_claude_skill_setup", ":(exclude)CLAUDE.md", ":(exclude)docs/HUONG_DAN_CLAUDE.md"]


def git(args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True, encoding="utf-8", errors="replace").stdout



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
    parser.add_argument("--since", required=True, help="Commit đã dùng để tóm tắt skill")
    parser.add_argument("--source", default=DEFAULT_SOURCE, help="URL git hoặc thư mục mẫu (có .git)")
    parser.add_argument("--max-lines", type=int, default=400, help="Số dòng diff tối đa mỗi tệp")
    parser.add_argument("--stat-only", action="store_true")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        if os.path.isdir(args.source):
            repo = args.source
        else:
            repo = os.path.join(tmp, "tpl")
            git(["clone", "-q", "--filter=blob:none", args.source, repo], cwd=tmp)

        head = git(["rev-parse", "HEAD"], repo).strip()
        print(f"COMMIT MỚI NHẤT: {head}")
        if head.startswith(args.since) or args.since.startswith(head):
            print("Không có thay đổi - skill đang khớp với mẫu.")
            return 0

        files = git(["diff", "--name-only", args.since, "HEAD", "--", ".", *EXCLUDES], repo).split()
        if not files:
            print("Chỉ có thay đổi ở skill/tài liệu Claude - code mẫu không đổi, skill đang khớp.")
            return 0

        print("\n=== CÁC COMMIT MỚI (có đổi code mẫu) ===")
        print(git(["log", "--date=short", "--format=%h %ad %s", f"{args.since}..HEAD", "--", ".", *EXCLUDES], repo))

        print("=== TỆP THAY ĐỔI ===")
        print(git(["diff", "--stat=160", args.since, "HEAD", "--", ".", *EXCLUDES], repo))
        if args.stat_only:
            return 0

        for name in files:
            diff = git(["diff", "--unified=2", args.since, "HEAD", "--", name], repo).splitlines()
            print(f"\n=== DIFF: {name} ({len(diff)} dòng) ===")
            print("\n".join(diff[:args.max_lines]))
            if len(diff) > args.max_lines:
                print(f"... (cắt bớt {len(diff) - args.max_lines} dòng; xem riêng tệp này nếu cần)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
