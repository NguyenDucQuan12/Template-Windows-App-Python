"""Điểm vào khi đóng gói Updater.exe bằng PyInstaller (xem build_updater.ps1)."""
import sys

from updater.cli import main

if __name__ == "__main__":
    sys.exit(main())
