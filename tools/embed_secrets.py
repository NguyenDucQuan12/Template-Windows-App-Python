"""
Nhúng các KHÓA BÍ MẬT (mật khẩu hộp thư gửi mail, tài khoản dịch vụ, API key...) vào exe để người dùng cuối
không cần biết: SỬA KHỐI THÔNG SỐ bên dưới rồi CHẠY tệp này (nhấp đúp, hoặc nút Run của trình soạn thảo)
TRƯỚC khi đóng gói exe. Không phải gõ tham số dòng lệnh.

Với ACTION = "create", tệp này:
  1. Lấy GIÁ TRỊ của từng khóa trong SECRET_NAMES: từ biến môi trường / tệp .env của máy lập trình nếu có,
     còn thiếu thì hỏi. Giá trị KHÔNG bao giờ được ghi vào tệp này, nên tệp này đưa lên git được.
  2. Mã hóa tất cả bằng một khóa ngẫu nhiên mới rồi ghi src/core/_embedded_secrets.py (đã nằm trong .gitignore).
  3. Lần đóng gói exe kế tiếp, PyInstaller tự đưa tệp đó vào exe. Trong phần mềm, lấy giá trị bằng:
         from services.secret_store import get_secret
         password = get_secret("PASSWORD_EMAIL_SENDER")

GIỚI HẠN — ĐỌC KỸ: khóa giải mã buộc phải nằm trong exe, nên đây là LÀM RỐI chứ không phải bí mật tuyệt đối.
Người dùng thường, công cụ tìm chuỗi và kho git không thấy giá trị, nhưng người biết dịch ngược exe Python
vẫn lấy được. Chỉ nhúng khóa của tài khoản có QUYỀN TỐI THIỂU (hộp thư chỉ để gửi, tài khoản dịch vụ riêng),
và khi nghi bị lộ thì đổi khóa ở nơi cấp, chạy lại tệp này rồi phát hành bản mới.
Hướng dẫn đầy đủ, kể cả cách thêm một khóa mới: docs/HUONG_DAN_KHOA_BI_MAT.md.
"""
from __future__ import annotations

import getpass
from typing import Callable, Dict, Iterable, List, Optional

from _runner import run

# ╔════════════════════════════════════════════════════════════════════════════════════════════════════╗
# ║  THÔNG SỐ — sửa ở đây rồi chạy tệp                                                                  ║
# ╚════════════════════════════════════════════════════════════════════════════════════════════════════╝

# Việc cần làm:
#   "create"  mã hóa các khóa trong SECRET_NAMES rồi ghi tệp nhúng (ghi đè tệp cũ)
#   "show"    xem TÊN các khóa đang nhúng và nguồn đang cung cấp từng khóa trên máy này (không hiện giá trị)
#   "remove"  xóa tệp nhúng: bản exe đóng gói sau đó không mang khóa nào
ACTION = "create"

# TÊN các khóa cần nhúng: chữ IN HOA, số và gạch dưới, giống tên biến trong .env.
# Đây phải là TOÀN BỘ danh sách, vì mỗi lần chạy tệp nhúng được tạo lại từ đầu.
# Chỉ ghi TÊN ở đây, KHÔNG ghi giá trị.
SECRET_NAMES = [
    # --- Gửi email: services/email_service.py tự đọc các tên này từ kho khóa ---
    "EMAIL_SERVICES",           # gmail | outlook | internal
    "EMAIL_SENDER",             # địa chỉ hộp thư gửi
    "PASSWORD_EMAIL_SENDER",    # Gmail: "Mật khẩu ứng dụng" 16 ký tự, không phải mật khẩu đăng nhập
    # --- Khóa băm mã OTP: phải giống nhau trên mọi máy dùng chung một CSDL ---
    "OTP_HMAC_KEY",
    # --- Máy chủ thông báo (services/notification_service.py): bỏ dấu # nếu dùng ---
    # "NOTIFICATION_API_URL",
    # "NOTIFICATION_WS_URL",
    # "NOTIFICATION_USERNAME",
    # "NOTIFICATION_PASSWORD",
    # --- Khóa của bạn: thêm tên vào đây, rồi gọi get_secret("TEN_KHOA") ở nơi cần dùng ---
]

# Khóa không bắt buộc: chưa có giá trị (nhấn Enter khi được hỏi) thì bỏ qua khóa đó thay vì dừng lại.
OPTIONAL_NAMES = [
    "OTP_HMAC_KEY",
]

# True  = khóa nào đã có trong biến môi trường / tệp .env thì dùng luôn giá trị đó, chỉ hỏi những khóa còn thiếu.
# False = luôn hỏi từng khóa (dùng khi giá trị phát hành khác giá trị đang thử nghiệm trong .env).
USE_ENV_VALUES = True

# Tên các khóa KHÔNG nhạy cảm: khi hỏi, giá trị hiện ra lúc gõ cho dễ kiểm tra (địa chỉ máy chủ, hộp thư gửi...).
# Mọi khóa khác được hỏi kiểu mật khẩu: không hiện khi gõ.
VISIBLE_NAMES = [
    "EMAIL_SERVICES", "EMAIL_SENDER", "SMTP_HOST", "SMTP_PORT", "SMTP_SECURITY", "SMTP_USERNAME",
    "NOTIFICATION_API_URL", "NOTIFICATION_WS_URL", "NOTIFICATION_USERNAME",
]

# ══════════════════════════════════ Hết phần thông số ══════════════════════════════════

ACTIONS = ("create", "show", "remove")


def collect_values(names: Iterable[str], *, use_env: bool, optional: Iterable[str] = (),
                   visible: Iterable[str] = (), from_env: Optional[Callable[[str], Optional[str]]] = None,
                   ask_hidden: Callable[[str], str] = getpass.getpass,
                   ask_visible: Callable[[str], str] = input) -> Dict[str, str]:
    """
    Giá trị của từng khóa: lấy từ biến môi trường / .env (khi use_env), còn thiếu thì hỏi.
    Khóa bắt buộc mà để trống -> dừng kèm lời giải thích; khóa trong `optional` để trống -> bỏ qua.
    Các tham số from_env / ask_* để kiểm thử thay bằng hàm giả.
    """
    optional, visible = set(optional), set(visible)
    values: Dict[str, str] = {}
    for name in names:
        value = (from_env(name) or "") if (use_env and from_env is not None) else ""
        if value:
            print(f"  {name}: lấy từ biến môi trường / .env ({len(value)} ký tự)")
        else:
            if name in visible:
                value = ask_visible(f"  {name}: ").strip()
            else:
                value = ask_hidden(f"  {name} (không hiện khi gõ): ")
        if value:
            values[name] = value
        elif name in optional:
            print(f"  {name}: để trống -> bỏ qua (khóa không bắt buộc)")
        else:
            raise SystemExit(f"Khóa {name} chưa có giá trị. Nhập giá trị, hoặc bỏ tên này khỏi SECRET_NAMES, "
                             "hoặc thêm nó vào OPTIONAL_NAMES.")
    return values


def check_settings() -> List[str]:
    """Kiểm tra khối THÔNG SỐ; trả danh sách tên khóa (đã bỏ trùng, giữ thứ tự)."""
    from services.secret_store import SecretStoreError, check_name  # pylint: disable=import-outside-toplevel

    if ACTION not in ACTIONS:
        raise SystemExit(f"ACTION = {ACTION!r} không hợp lệ. Chọn một trong: {', '.join(ACTIONS)}.")
    names: List[str] = []
    for name in SECRET_NAMES:
        try:
            check_name(name)
        except SecretStoreError as exc:
            raise SystemExit(f"SECRET_NAMES: {exc}") from exc
        if name not in names:
            names.append(name)
    return names


def show(names: List[str]) -> int:
    """In tên các khóa đang nhúng và nguồn đang cung cấp từng khóa trên máy này. Không in giá trị."""
    from services import secret_store  # pylint: disable=import-outside-toplevel

    embedded = secret_store.embedded_names()
    print(f"Tệp nhúng: {secret_store.EMBEDDED_FILE}")
    print("  " + (", ".join(embedded) if embedded else "(chưa có: bản exe đóng gói lúc này không mang khóa nào)"))
    print("\nTrên máy này, phần mềm đang lấy từng khóa từ đâu:")
    for name, source in secret_store.describe(dict.fromkeys(names + embedded)):
        print(f"  {name:<28} {source}")
    return 0


def create(names: List[str]) -> int:
    """Hỏi/lấy giá trị, mã hóa và ghi tệp nhúng."""
    from core.env import env_secret  # pylint: disable=import-outside-toplevel
    from services import secret_store  # pylint: disable=import-outside-toplevel

    if not names:
        raise SystemExit("SECRET_NAMES đang trống: chưa có khóa nào để nhúng.")
    before = secret_store.embedded_names()
    print("Nhập giá trị cho từng khóa:")
    values = collect_values(names, use_env=USE_ENV_VALUES, optional=OPTIONAL_NAMES, visible=VISIBLE_NAMES,
                            from_env=env_secret)
    try:
        path = secret_store.create_embedded_secrets(values)
    except secret_store.SecretStoreError as exc:
        raise SystemExit(f"LỖI: {exc}") from exc
    print(f"\nĐã tạo {path} (đã mã hóa, nằm trong .gitignore).")
    print("Các khóa đã nhúng: " + ", ".join(sorted(values)))
    dropped = sorted(set(before) - set(values))
    if dropped:
        print("Không còn trong tệp nhúng so với lần trước: " + ", ".join(dropped))
    print("Bước tiếp theo: đóng gói exe như bình thường rồi phát hành. Khi phát hành, công cụ sẽ in một CẢNH BÁO "
          "nhắc rằng exe đang mang khóa đã làm rối: đó là điều mong đợi.")
    return 0


def remove() -> int:
    """Xóa tệp nhúng."""
    from services import secret_store  # pylint: disable=import-outside-toplevel

    if secret_store.remove_embedded_secrets():
        print(f"Đã xóa {secret_store.EMBEDDED_FILE}. Bản exe đóng gói sau này không mang khóa nào.")
    else:
        print("Chưa có tệp nhúng nào để xóa.")
    return 0


def main() -> int:
    """Làm theo ACTION ở đầu tệp."""
    names = check_settings()
    if ACTION == "show":
        return show(names)
    if ACTION == "remove":
        return remove()
    return create(names)


if __name__ == "__main__":
    run(main, __file__)
