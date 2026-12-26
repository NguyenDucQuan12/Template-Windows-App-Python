"""
Tạo cặp khóa ký phát hành: xem lại KHỐI THÔNG SỐ bên dưới rồi CHẠY tệp này (nhấp đúp, hoặc nút Run của trình
soạn thảo). Làm MỘT lần cho cả vòng đời của mỗi phần mềm.

Kết quả nằm trong update_app/keys:
- private_key.pem : khóa BÍ MẬT, dùng để ký mỗi bản phát hành. Sao lưu ra nơi an toàn, không đưa lên git,
                    không gửi cho ai. Mất khóa này thì các máy đã cài không nhận bản mới nữa.
- public_key.txt  : khóa công khai, tools/publish.py tự ghi vào gói; không phải chép tay.

Tệp chạy được bằng bất kỳ Python nào trên máy (tự dùng .venv_update để gọi tools/keygen.py).
Khóa dùng để làm gì: docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md mục 1.3; giữ khóa, mất hoặc lộ khóa thì sao: mục 10.
"""
from __future__ import annotations

import os
from typing import List, Sequence

from launcher import ROOT, call_venv, run

# ╔════════════════════════════════════════════════════════════════════════════════════════════════════╗
# ║  THÔNG SỐ TẠO KHÓA — sửa ở đây rồi chạy tệp                                                         ║
# ╚════════════════════════════════════════════════════════════════════════════════════════════════════╝

# True = hỏi một mật khẩu để bảo vệ tệp khóa bí mật (khuyên dùng). Mỗi lần phát hành sẽ phải nhập lại mật khẩu này.
# False = khóa không có mật khẩu: ai chép được tệp private_key.pem là ký được bản phát hành.
USE_PASSPHRASE = True

# True = GHI ĐÈ khóa đang có. NGUY HIỂM: mọi máy đã cài chỉ tin khóa cũ, nên sẽ không nhận bản mới nữa và phải
# cài lại từng máy bằng Setup.exe. Chỉ bật khi mất khóa, lộ khóa hoặc chưa máy nào cài; xong đặt lại False.
OVERWRITE_EXISTING_KEY = False

# Nơi ghi khóa bí mật. "" = update_app/keys/private_key.pem (public_key.txt nằm cùng thư mục).
# Đường dẫn tương đối được tính từ thư mục update_app.
KEY_FILE = ""

# ══════════════════════════════════ Hết phần thông số ══════════════════════════════════


def build_arguments() -> List[str]:
    """Đổi các thông số ở đầu tệp thành tham số cho tools/keygen.py."""
    arguments = []
    if USE_PASSPHRASE:
        arguments.append("--passphrase")
    if OVERWRITE_EXISTING_KEY:
        arguments.append("--force")
    if KEY_FILE.strip():
        arguments += ["--out", os.path.normpath(os.path.join(str(ROOT), KEY_FILE.strip()))]
    return arguments


def main(argv: Sequence[str]) -> int:
    """Gọi tools/keygen.py bằng .venv_update. Tham số gõ thêm trên dòng lệnh (nếu có) được chuyển tiếp nguyên văn."""
    return call_venv(str(ROOT / "tools" / "keygen.py"), *build_arguments(), *argv)


if __name__ == "__main__":
    run(main)
