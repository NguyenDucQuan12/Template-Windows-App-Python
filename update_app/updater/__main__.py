"""Cho phép chạy `python -m updater ...` khi phát triển (bản đóng gói là Updater.exe)."""
import sys

from updater.cli import main

if __name__ == "__main__":
    sys.exit(main())
