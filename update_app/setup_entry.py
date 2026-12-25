"""Điểm vào khi đóng gói <app_name>-Setup.exe bằng PyInstaller (xem build_exe.py)."""
import sys

from updater.install import main

if __name__ == "__main__":
    sys.exit(main())
