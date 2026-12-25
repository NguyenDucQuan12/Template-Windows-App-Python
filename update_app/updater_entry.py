"""Điểm vào khi đóng gói Updater.exe bằng PyInstaller (xem build_exe.py)."""
import sys

from updater.cli import main

if __name__ == "__main__":
    sys.exit(main())
