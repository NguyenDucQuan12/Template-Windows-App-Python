"""Dùng chung cho build_exe.py và run_publish.py: tìm Python của .venv_update, giữ cửa sổ khi nhấp đúp."""
from __future__ import annotations

import os
import subprocess
import sys
import traceback
from pathlib import Path
from typing import Callable, Sequence

ROOT = Path(__file__).resolve().parent
VENV_PYTHON = ROOT / ".venv_update" / "Scripts" / "python.exe"


def call_venv(*args: str) -> int:
    """Chạy `python <args>` bằng môi trường ảo .venv_update, trả mã thoát."""
    if not VENV_PYTHON.is_file():
        raise SystemExit("Chưa có môi trường ảo .venv_update. Mở PowerShell trong thư mục update_app rồi chạy:\n"
                         "    py -3 -m venv .venv_update\n"
                         r"    .venv_update\Scripts\python -m pip install -r requirements.txt")
    # Thiếu PYTHONIOENCODING thì in tiếng Việt ra tệp/pipe sẽ lỗi cp1252
    return subprocess.call([str(VENV_PYTHON), *args], env={**os.environ, "PYTHONIOENCODING": "utf-8"})


def run(main: Callable[[Sequence[str]], int]) -> None:
    """Chạy `main(tham số)` rồi thoát; chờ nhấn Enter để kịp đọc kết quả, trừ khi có -y hoặc --no-pause."""
    argv = [arg for arg in sys.argv[1:] if arg != "--no-pause"]
    wait = sys.stdin is not None and sys.stdin.isatty() and "-y" not in argv and len(argv) == len(sys.argv) - 1
    try:
        code = main(argv)
    except SystemExit as exc:
        code = exc.code
        if isinstance(code, str):
            print(code, file=sys.stderr)
            code = 1
    except Exception:  # pylint: disable=broad-except
        # Lỗi chưa lường trước (thiếu tệp, cấu hình sai...): in ra rồi VẪN dừng chờ Enter bên dưới,
        # nếu không cửa sổ mở bằng nhấp đúp sẽ đóng ngay và không ai đọc được lỗi.
        traceback.print_exc()
        code = 1
    if wait:
        try:
            input("\nNhấn Enter để đóng...")
        except EOFError:
            pass        # stdin là NUL: Windows vẫn coi là bàn phím
    sys.exit(code)
