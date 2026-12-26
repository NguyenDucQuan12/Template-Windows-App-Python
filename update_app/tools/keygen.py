"""
Tạo cặp khóa ký phát hành (chạy MỘT lần cho cả vòng đời phần mềm).

CÁCH DÙNG THƯỜNG NGÀY: không gọi trực tiếp tệp này. Mở `update_app/run_keygen.py`, xem lại khối THÔNG SỐ ở đầu
tệp (USE_PASSPHRASE, OVERWRITE_EXISTING_KEY) rồi chạy tệp đó.

Gọi trực tiếp, trong thư mục update_app đã kích hoạt .venv_update:

    python tools/keygen.py                       -> keys/private_key.pem (không mật khẩu)
    python tools/keygen.py --passphrase          -> hỏi mật khẩu bảo vệ khóa bí mật (khuyên dùng)

- keys/private_key.pem: GIỮ BÍ MẬT, sao lưu cẩn thận, KHÔNG đưa lên git (đã có trong .gitignore).
  Mất khóa này thì các máy đã cài sẽ không nhận bản cập nhật mới nữa.
- Khóa công khai được in ra; tools/publish.py tự ghi nó vào gói, bạn không cần chép tay.
"""
from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from updater.signing import generate_keypair  # noqa: E402  pylint: disable=wrong-import-position


def main() -> int:
    """Dòng lệnh tạo khóa; từ chối ghi đè khóa cũ nếu không có --force."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=ROOT / "keys" / "private_key.pem")
    parser.add_argument("--passphrase", action="store_true", help="Bảo vệ khóa bí mật bằng mật khẩu")
    parser.add_argument("--force", action="store_true", help="Ghi đè khóa đã có (NGUY HIỂM)")
    args = parser.parse_args()

    if args.out.exists() and not args.force:
        print(f"Đã có khóa tại {args.out}. Tạo khóa mới sẽ khiến các máy đã cài không nhận "
              "cập nhật nữa. Nếu thật sự muốn: đặt OVERWRITE_EXISTING_KEY = True trong run_keygen.py (hoặc --force).")
        return 1

    passphrase = None
    if args.passphrase:
        passphrase = getpass.getpass("Mật khẩu bảo vệ khóa: ")
        if passphrase != getpass.getpass("Nhập lại: "):
            print("Hai lần nhập không khớp")
            return 1
        if not passphrase:
            # Nhấn Enter hai lần: nếu cứ tạo thì khóa bí mật nằm trên đĩa KHÔNG được mã hóa mà không ai hay
            print("Mật khẩu trống: khóa bí mật sẽ không được bảo vệ. Hãy nhập một mật khẩu; nếu thật sự muốn khóa "
                  "không có mật khẩu thì đặt USE_PASSPHRASE = False trong run_keygen.py.")
            return 1

    private_pem, public_b64 = generate_keypair(passphrase)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(private_pem, encoding="ascii")
    (args.out.parent / "public_key.txt").write_text(public_b64 + "\n", encoding="ascii")
    print(f"Khóa bí mật : {args.out}")
    print(f"Khóa công khai: {public_b64}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
