"""
Chữ ký số Ed25519 cho bản kê khai phát hành (latest.json).

- Khóa BÍ MẬT chỉ nằm ở máy phát hành (tools/keygen.py tạo, KHÔNG đưa lên git).
- Khóa CÔNG KHAI nằm trong cấu hình của phần mềm (`public_key`).
- Bản kê khai chứa SHA-256 của gói zip, nên ký bản kê khai = bảo vệ cả gói. Kẻ giả mạo máy chủ
  hoặc thư mục chia sẻ không thể khiến máy người dùng cài mã lạ.
"""
from __future__ import annotations

import base64
import binascii

from Crypto.PublicKey import ECC
from Crypto.Signature import eddsa

from updater.errors import VerificationError


def public_key_from_text(text: str) -> ECC.EccKey:
    """Khóa công khai dạng base64 (32 byte thô) hoặc PEM."""
    text = text.strip()
    try:
        if text.startswith("-----BEGIN"):
            return ECC.import_key(text)
        raw = base64.b64decode(text, validate=True)
        return eddsa.import_public_key(raw)
    except (ValueError, binascii.Error) as exc:
        raise VerificationError(f"Khóa công khai không hợp lệ: {exc}") from exc


def verify(data: bytes, signature_text: bytes | str, public_key: str) -> None:
    """Ném VerificationError nếu chữ ký (base64) không khớp với `data`."""
    if isinstance(signature_text, bytes):
        signature_text = signature_text.decode("ascii", errors="replace")
    try:
        signature = base64.b64decode(signature_text.strip(), validate=True)
    except (ValueError, binascii.Error) as exc:
        raise VerificationError("Chữ ký không đúng định dạng base64") from exc
    verifier = eddsa.new(public_key_from_text(public_key), "rfc8032")
    try:
        verifier.verify(data, signature)
    except ValueError as exc:
        raise VerificationError("Chữ ký bản kê khai KHÔNG hợp lệ") from exc


# ---- Phía phát hành (tools/) -------------------------------------------------------------------

def _passphrase_bytes(passphrase: str | None) -> bytes | None:
    """Mật khẩu khóa dạng byte. Thư viện chỉ nhận latin-1, nên mật khẩu có dấu tiếng Việt được mã hóa UTF-8."""
    if passphrase is None:
        return None
    try:
        return passphrase.encode("latin-1")
    except UnicodeEncodeError:
        return passphrase.encode("utf-8")


def generate_keypair(passphrase: str | None = None) -> tuple[str, str]:
    """Trả (khóa bí mật PEM, khóa công khai base64)."""
    key = ECC.generate(curve="ed25519")
    if passphrase:
        private_pem = key.export_key(format="PEM", passphrase=_passphrase_bytes(passphrase),
                                     protection="PBKDF2WithHMAC-SHA512AndAES256-CBC",
                                     prot_params={"iteration_count": 200_000})
    else:
        private_pem = key.export_key(format="PEM")
    public_raw = key.public_key().export_key(format="raw")
    return private_pem, base64.b64encode(public_raw).decode("ascii")


def sign(data: bytes, private_pem: str, passphrase: str | None = None) -> str:
    """Ký `data`, trả chữ ký base64."""
    key = ECC.import_key(private_pem, passphrase=_passphrase_bytes(passphrase))
    return base64.b64encode(eddsa.new(key, "rfc8032").sign(data)).decode("ascii")


def public_key_of(private_pem: str, passphrase: str | None = None) -> str:
    """Khóa công khai (base64) tương ứng với khóa bí mật PEM - publish.py ghi nó vào gói."""
    key = ECC.import_key(private_pem, passphrase=_passphrase_bytes(passphrase))
    return base64.b64encode(key.public_key().export_key(format="raw")).decode("ascii")
