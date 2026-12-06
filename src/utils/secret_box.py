"""
Mã hóa các chuỗi bí mật (mật khẩu) trước khi ghi ra tệp cấu hình bằng Windows DPAPI.

- Chuỗi đã mã hóa có dạng  "dpapi:<base64>"  và CHỈ giải mã được bởi đúng tài khoản Windows
  trên đúng máy đã mã hóa nó. Sao chép tệp cấu hình sang máy khác thì phải nhập lại mật khẩu.
- `purpose` tách biệt các loại dữ liệu: chuỗi mã hóa cho mục đích này không giải mã được bằng
  mục đích khác.
- load_protected_json() / save_protected_json(): đọc/ghi tệp cấu hình JSON có các trường bí mật.
  Mật khẩu viết dạng thường trong tệp sẽ được TỰ ĐỘNG mã hóa ngay ở lần đọc đầu tiên.

Tạo chuỗi mã hóa để dán vào tệp .env (ví dụ DB_PASSWORD=dpapi:....):

    cd src
    python -m utils.secret_box

Lưu ý về mức độ bảo vệ: DPAPI chống được việc lộ mật khẩu khi tệp cấu hình bị sao chép, sao lưu,
đẩy nhầm lên git hay bị tài khoản Windows KHÁC đọc. Nó KHÔNG chống được chính người đang đăng nhập
Windows (chương trình chạy dưới quyền của họ thì giải mã được). Vì vậy tài khoản SQL cấp cho máy
người dùng vẫn phải là tài khoản quyền tối thiểu.
"""
import base64
import json
import logging
import sys
from pathlib import Path
from typing import Any, Dict, Iterable

SRC_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC_DIR))

from utils.secure_session_store import DPAPIProtector, StoreError, atomic_write

logger = logging.getLogger(__name__)

# Tiền tố nhận biết giá trị đã mã hóa bằng DPAPI
PROTECTED_PREFIX = "dpapi:"
# Mục đích dùng cho các giá trị bí mật đặt trong biến môi trường / tệp .env (xem core/env.py)
ENV_SECRET_PURPOSE = "Env"


class SecretUnavailableError(ValueError):
    """Trường bí mật trong tệp cấu hình không giải mã được (tệp tạo trên máy/tài khoản Windows khác)."""

    def __init__(self, field: str, path: Path) -> None:
        super().__init__(f"Không giải mã được trường '{field}' trong tệp {path}")
        self.field = field
        self.path = path


def _protector(purpose: str) -> DPAPIProtector:
    protector = DPAPIProtector()
    # Entropy là phần "muối" phân tách mục đích sử dụng, không phải khóa bí mật
    protector.ENTROPY = f"Quan.{purpose}.v1".encode("utf-8")
    return protector


def is_protected(value) -> bool:
    """Giá trị đã ở dạng mã hóa DPAPI hay chưa."""
    return isinstance(value, str) and value.startswith(PROTECTED_PREFIX)


def protect_text(value: str, purpose: str) -> str:
    """
    Mã hóa một chuỗi. Không mã hóa được (không phải Windows, lỗi hệ thống) thì trả lại chuỗi gốc
    để không làm mất cấu hình của người dùng, đồng thời ghi cảnh báo vào log.
    """
    if not isinstance(value, str) or not value or is_protected(value):
        return value
    try:
        blob = _protector(purpose).protect(value.encode("utf-8"))
        return PROTECTED_PREFIX + base64.b64encode(blob).decode("ascii")
    except (StoreError, OSError, ValueError) as exc:
        logger.warning("Không mã hóa được dữ liệu bí mật, lưu dạng thường: %s", exc)
        return value


def unprotect_text(value: str, purpose: str) -> str:
    """
    Giải mã chuỗi đã mã hóa bằng protect_text(). Chuỗi chưa mã hóa được trả lại nguyên vẹn.
    Không giải mã được (đổi máy / đổi tài khoản Windows) thì trả chuỗi rỗng và ghi cảnh báo.
    """
    if not is_protected(value):
        return value
    try:
        blob = base64.b64decode(value[len(PROTECTED_PREFIX):].encode("ascii"), validate=True)
        return _protector(purpose).unprotect(blob).decode("utf-8")
    except (StoreError, OSError, ValueError) as exc:
        logger.warning("Không giải mã được dữ liệu bí mật; cần nhập lại: %s", exc)
        return ""


# ---------------------------------------------------------------------------
# Tệp cấu hình JSON có trường bí mật
# ---------------------------------------------------------------------------

def load_protected_json(path: Path, secret_fields: Iterable[str], purpose: str, *,
                        encrypt_in_place: bool = True) -> Dict[str, Any]:
    """
    Đọc tệp cấu hình JSON (một object) và trả về dict với các trường bí mật Ở DẠNG THƯỜNG.

    - Tệp không tồn tại -> {}.
    - Tệp hỏng / không phải object -> ValueError (OSError nếu không mở được tệp).
    - Trường bí mật dạng "dpapi:..." không giải mã được -> SecretUnavailableError.
    - Trường bí mật viết dạng thường: giữ nguyên giá trị trả về và (encrypt_in_place=True) ghi lại
      tệp với giá trị đã mã hóa, để mật khẩu không nằm dạng thường trên đĩa sau lần chạy đầu tiên.
    """
    path = Path(path)
    try:
        with open(path, "r", encoding="utf-8-sig") as stream:
            raw = json.load(stream)
    except FileNotFoundError:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(f"Tệp {path} phải chứa một JSON object")

    values = dict(raw)
    needs_rewrite = False
    for field in secret_fields:
        value = values.get(field)
        if not isinstance(value, str) or not value:
            continue
        if is_protected(value):
            plain = unprotect_text(value, purpose)
            if not plain:
                raise SecretUnavailableError(field, path)
            values[field] = plain
        else:
            needs_rewrite = True

    if needs_rewrite and encrypt_in_place:
        try:
            save_protected_json(path, values, secret_fields, purpose)
            logger.info("Đã mã hóa thông tin bí mật trong tệp %s", path)
        except OSError as exc:
            logger.warning("Không ghi lại được tệp %s để mã hóa thông tin bí mật: %s", path, exc)
    return values


def save_protected_json(path: Path, data: Dict[str, Any], secret_fields: Iterable[str],
                        purpose: str) -> None:
    """Ghi dict ra tệp JSON, các trường bí mật được mã hóa bằng DPAPI. Ghi kiểu nguyên tử."""
    payload = dict(data)
    for field in secret_fields:
        value = payload.get(field)
        if isinstance(value, str) and value:
            payload[field] = protect_text(value, purpose)
    atomic_write(Path(path), json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"))


def _main() -> int:
    """Hỏi một chuỗi bí mật (không hiện khi gõ) rồi in ra dạng mã hóa để dán vào tệp .env."""
    import getpass  # pylint: disable=import-outside-toplevel

    print("Mã hóa một giá trị bí mật để đặt vào tệp .env (ví dụ DB_PASSWORD, PASSWORD_EMAIL_SENDER).")
    print("Chuỗi kết quả chỉ dùng được với tài khoản Windows hiện tại trên máy này.")
    secret = getpass.getpass("Nhập giá trị cần mã hóa (không hiện khi gõ): ")
    if not secret:
        print("Không có giá trị nào được nhập.")
        return 1
    protected = protect_text(secret, ENV_SECRET_PURPOSE)
    if not is_protected(protected):
        print("Không mã hóa được trên máy này (cần Windows).")
        return 1
    print("\nDán nguyên dòng sau vào sau dấu '=' của biến trong tệp .env:\n")
    print(protected)
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
