"""
Dùng chung cho các tệp "sửa thông số rồi chạy" trong thư mục tools:

- chạy lại bằng Python của môi trường ảo .venv_source (nơi đã cài thư viện của phần mềm) khi tệp được nhấp
  đúp hoặc chạy bằng một Python khác trên máy;
- thêm thư mục src vào đường tìm module để import được `services...`, `utils...`, `core...`;
- giữ cửa sổ lại khi chạy bằng cách nhấp đúp, để kịp đọc kết quả.
"""
from __future__ import annotations

import os
import subprocess
import sys
import traceback
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
VENV_PYTHON = ROOT / ".venv_source" / "Scripts" / "python.exe"
# Cờ nội bộ: tiến trình con (đã chạy bằng .venv_source) không chờ Enter lần nữa
NO_PAUSE_FLAG = "--no-pause"


def _same_file(first: Path, second: Path) -> bool:
    """Hai đường dẫn có trỏ tới cùng một tệp không (đường dẫn không tồn tại -> False)."""
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


def needs_project_python() -> bool:
    """True nếu có môi trường ảo .venv_source mà tệp lại đang được chạy bằng một Python khác."""
    return VENV_PYTHON.is_file() and not _same_file(Path(sys.executable), VENV_PYTHON)


def run(main: Callable[[], int], script: str) -> None:
    """
    Chạy `main()` của tệp `script` rồi thoát với mã nó trả về (0 = thành công).
    Đang chạy bằng Python khác .venv_source thì chạy lại chính tệp đó bằng .venv_source.
    Chờ nhấn Enter trước khi đóng cửa sổ, trừ khi có --no-pause hoặc không có bàn phím.
    """
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            # In tiếng Việt ra tệp/pipe không bị lỗi bảng mã cp1252
            stream.reconfigure(encoding="utf-8", errors="replace")
    pause = NO_PAUSE_FLAG not in sys.argv[1:] and sys.stdin is not None and sys.stdin.isatty()
    if needs_project_python():
        try:
            code = subprocess.call([str(VENV_PYTHON), script, NO_PAUSE_FLAG],
                                   env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        except KeyboardInterrupt:
            # Ctrl+C tới cả tiến trình con lẫn tiến trình này; tiến trình con đã tự in "Đã hủy."
            code = 1
    else:
        if str(SRC) not in sys.path:
            sys.path.insert(0, str(SRC))
        try:
            code = main()
        except SystemExit as exc:
            code = exc.code
            if isinstance(code, str):       # raise SystemExit("lời giải thích") = dừng kèm thông báo
                print(code, file=sys.stderr)
                code = 1
        except KeyboardInterrupt:
            print("\nĐã hủy.")
            code = 1
        except Exception:  # pylint: disable=broad-except
            # Lỗi ngoài dự kiến: in ra rồi vẫn chờ Enter, nếu không cửa sổ nhấp đúp đóng ngay, không kịp đọc lỗi
            traceback.print_exc()
            code = 1
    if pause:
        try:
            input("\nNhấn Enter để đóng...")
        except EOFError:
            pass        # stdin là NUL: Windows vẫn coi là bàn phím
    sys.exit(code)
