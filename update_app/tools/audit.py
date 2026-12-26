"""
Kiểm tra bản build TRƯỚC khi phát hành: không để tệp chứa mật khẩu/khóa lọt vào gói.

Gói cập nhật được phát tán tới mọi máy (và công khai nếu dùng web tĩnh như GitHub Pages), nên mọi
thứ nằm trong gói coi như ai cũng đọc được. Hàm này soi:
- các tệp thường trong thư mục build (bản PyInstaller nhiều tệp / thư mục _internal);
- các tệp NHÚNG BÊN TRONG mỗi .exe đóng gói bằng PyInstaller (bản một tệp).

Chạy riêng:  python tools/audit.py <thư mục build>
"""
from __future__ import annotations

import fnmatch
import json
import re
import sys
from pathlib import Path, PurePosixPath
from typing import Iterator, List, Tuple

# Tên tệp không bao giờ được nằm trong gói (so khớp không phân biệt hoa thường)
FORBIDDEN_NAMES = (
    "db_provision*.json",       # nguồn cấu hình CSDL của quản trị viên (có mật khẩu)
    "database.json",            # cấu hình CSDL theo máy
    "email.json",               # cấu hình gửi mail theo máy
    "scheduler.json",           # cấu hình backup (tài khoản Windows + mật khẩu)
    "scheduled_tasks.json",
    "app_config.json",
    "login_information.json",
    "secrets.json",             # kho khóa bí mật theo người dùng / theo máy (src/services/secret_store.py)
    "*client_secret*.json", "*app_secret*.json",
    ".env", ".env.*",
    "*.pem", "*.key", "*.pfx", "*.p12",
)
ALLOWED_NAMES = (".env.example",)
# Nhãn của từng khối trong tệp PEM: "CERTIFICATE", "PRIVATE KEY", "ENCRYPTED PRIVATE KEY"...
PEM_LABEL = re.compile(rb"-----BEGIN ([^\r\n]+?)-----")
# Khóa JSON mà có giá trị khác rỗng thì coi là bí mật
SECRET_KEYS = {"password", "pass", "passwd", "pwd", "sql_pass", "secret", "client_secret",
               "app_secret", "private_key", "api_key", "token"}
# Module Python nhúng giá trị bí mật vào exe (thiết kế có chủ đích): tên module -> thứ được nhúng.
# Xem src/services/db_embedded_config.py (cấu hình CSDL) và src/services/secret_store.py (khóa bí mật khác).
EMBEDDED_DB_MODULE = "core._embedded_db"
EMBEDDED_SECRETS_MODULE = "core._embedded_secrets"
EMBEDDED_MODULES = {
    EMBEDDED_DB_MODULE: "cấu hình CSDL (mật khẩu SQL)",
    EMBEDDED_SECRETS_MODULE: "khóa bí mật của ứng dụng (mật khẩu email, tài khoản dịch vụ...)",
}


def _only_public_certificates(data: bytes | None) -> bool:
    """
    Tệp PEM chỉ gồm chứng chỉ CÔNG KHAI, ví dụ certifi/cacert.pem mà thư viện requests luôn kéo theo.
    Không đọc được, không có chứng chỉ nào, hoặc lẫn bất kỳ khối nào khác -> False (coi là nhạy cảm).
    """
    return data is not None and set(PEM_LABEL.findall(data)) == {b"CERTIFICATE"} and b"PRIVATE KEY" not in data


def _is_forbidden(name: str, data: bytes | None = None) -> bool:
    """Tệp có thuộc danh sách cấm đưa vào gói không. Tệp .pem được xét thêm theo nội dung `data`."""
    base = PurePosixPath(name.replace("\\", "/")).name.lower()
    if base in ALLOWED_NAMES:
        return False
    return any(fnmatch.fnmatch(base, pattern) for pattern in FORBIDDEN_NAMES
               if not (pattern == "*.pem" and _only_public_certificates(data)))


def _json_secrets(data: bytes) -> List[str]:
    """Đường dẫn các khóa bí mật có giá trị trong một tệp JSON (bỏ qua nếu không phải JSON)."""
    try:
        value = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        return []
    found: List[str] = []

    def walk(node, path: str) -> None:
        """Duyệt đệ quy JSON, ghi lại đường dẫn các khóa bí mật có giá trị."""
        if isinstance(node, dict):
            for key, child in node.items():
                child_path = f"{path}.{key}" if path else str(key)
                if str(key).lower() in SECRET_KEYS and child not in (None, "", [], {}):
                    found.append(child_path)
                walk(child, child_path)
        elif isinstance(node, list):
            for index, child in enumerate(node):
                walk(child, f"{path}[{index}]")

    walk(value, "")
    return found


def _exe_entries(exe: Path) -> Iterator[Tuple[str, bytes | None, str]]:
    """(tên, nội dung nếu là tệp dữ liệu, mã loại) của các mục nhúng trong exe PyInstaller."""
    # Thiếu PyInstaller thì phải dừng, không được âm thầm bỏ qua việc soi exe
    from PyInstaller.archive.readers import CArchiveReader  # pylint: disable=import-outside-toplevel
    try:
        reader = CArchiveReader(str(exe))
    except Exception:  # pylint: disable=broad-except
        return      # Không phải exe PyInstaller
    for name, entry in reader.toc.items():
        typecode = entry[-1]
        data = None
        if typecode in ("x", "b") and name.lower().endswith((".json", ".pem")):
            try:
                data = reader.extract(name)
            except Exception:  # pylint: disable=broad-except
                data = None
        yield name, data, typecode
        if typecode == "z":     # Kho module Python (PYZ)
            try:
                for module in reader.open_embedded_archive(name).toc:
                    yield module, None, "module"
            except Exception:  # pylint: disable=broad-except
                pass


def audit_build(build_dir: Path) -> Tuple[List[str], List[str]]:
    """Trả (lỗi - phải sửa trước khi phát hành, cảnh báo - nên biết)."""
    errors: List[str] = []
    warnings: List[str] = []
    for path in sorted(p for p in build_dir.rglob("*") if p.is_file()):
        rel = path.relative_to(build_dir).as_posix()
        if _is_forbidden(rel, path.read_bytes() if path.suffix.lower() == ".pem" else None):
            errors.append(f"{rel}: tệp nhạy cảm nằm trong thư mục build")
        elif path.suffix.lower() == ".json":
            for key in _json_secrets(path.read_bytes()):
                errors.append(f"{rel}: có giá trị bí mật ở '{key}'")
        if path.suffix.lower() != ".exe":
            continue
        for name, data, typecode in _exe_entries(path):
            where = f"{rel} -> {name}"
            if typecode == "module":
                if name in EMBEDDED_MODULES:
                    warnings.append(
                        f"{rel} nhúng {EMBEDDED_MODULES[name]} ({name}): giá trị chỉ được LÀM RỐI, người "
                        "dịch ngược exe vẫn lấy được. Tài khoản tương ứng phải có quyền tối thiểu.")
                continue
            if _is_forbidden(name, data):
                errors.append(f"{where}: tệp nhạy cảm bị nhúng trong exe")
            elif data is not None:
                for key in _json_secrets(data):
                    errors.append(f"{where}: có giá trị bí mật ở '{key}'")
    return errors, warnings


def main() -> int:
    """Dòng lệnh: in lỗi/cảnh báo, mã thoát 1 nếu có lỗi."""
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    build_dir = Path(sys.argv[1])
    if not build_dir.is_dir():
        # Thư mục sai/không tồn tại thì không có tệp nào để soi: phải báo lỗi, không được báo "sạch"
        print(f"LỖI: không thấy thư mục build {build_dir}.")
        return 2
    errors, warnings = audit_build(build_dir)
    for item in warnings:
        print("CẢNH BÁO:", item)
    for item in errors:
        print("LỖI:", item)
    print("Không phát hiện tệp nhạy cảm." if not errors else f"{len(errors)} lỗi.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
