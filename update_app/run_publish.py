"""
Phát hành phiên bản mới: nhấp đúp tệp này. Giá trị mặc định lấy từ publish_settings.json.

Chạy được bằng bất kỳ Python nào trên máy (tự dùng .venv_update). Tham số được chuyển nguyên cho
tools/publish.py, ví dụ:

    python run_publish.py --version 1.2.0 --force-restart
"""
from __future__ import annotations

from launcher import ROOT, call_venv, run

if __name__ == "__main__":
    run(lambda argv: call_venv(str(ROOT / "tools" / "publish.py"), *argv))
