r"""
Lệnh quản trị KHO KHÓA BÍ MẬT CỦA MÁY (nguồn 3 của services/secret_store.py), chạy bằng chính tệp exe:

    DucQuan.exe --provision-secrets D:\secrets_provision.json --delete-source     (cần Run as administrator)
    DucQuan.exe --show-machine-secrets                                            (ai cũng chạy được)
    DucQuan.exe --remove-machine-secrets                                          (cần Run as administrator)
    (chạy mã nguồn:  python src\main.py --provision-secrets D:\secrets_provision.json)

Vì sao ở đây vẫn dùng tham số dòng lệnh: lệnh này chạy trên MÁY NGƯỜI DÙNG, nơi chỉ có tệp exe, không có mã
nguồn để sửa thông số. Các công cụ chạy trên máy lập trình (thư mục tools/) thì sửa thông số ngay trong tệp.

Tệp nguồn (chỉ quản trị viên giữ) là một JSON object "tên khóa" -> "giá trị", ví dụ:

    { "PASSWORD_EMAIL_SENDER": "abcd efgh ijkl mnop", "NOTIFICATION_PASSWORD": "..." }

Lệnh --provision-secrets đọc tệp đó rồi ghi %PROGRAMDATA%\<APP_FOLDER_DATA>\secrets.json, trong đó mỗi giá trị
được mã hóa bằng Windows DPAPI phạm vi MÁY: mọi tài khoản Windows trên máy này dùng được, chép tệp sang máy
khác thì không giải mã được; thư mục chỉ cho Administrators/SYSTEM ghi, người dùng thường chỉ đọc.
Mặc định lệnh GIỮ các khóa đang có và chỉ thêm/ghi đè các khóa trong tệp nguồn; thêm --replace để thay toàn bộ.

Phần mềm chỉ dùng kho của máy khi tệp và thư mục chứa nó do quản trị viên tạo ra (chủ sở hữu là nhóm
Administrators hoặc SYSTEM). Kho do một người dùng thường tự đặt sẵn trong C:\ProgramData bị bỏ qua, và
--show-machine-secrets in cảnh báo khi gặp kho như vậy.

Giới hạn giống mọi cách "giấu trên máy người dùng": chương trình khác chạy trên chính máy đó vẫn giải mã
được (DPAPI phạm vi máy). Chỉ cấp những khóa có quyền tối thiểu. Xem docs/HUONG_DAN_KHOA_BI_MAT.md.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Dict, Sequence

from services.db_machine_config import _attach_console, _is_admin, _print, is_trusted_file
from services.secret_store import (
    SecretStoreError,
    check_name,
    machine_store_path,
    remove_machine_secrets,
    write_machine_secrets,
)
from utils.constants import APP_NAME_SYSTEM

CLI_FLAGS = ("--provision-secrets", "--show-machine-secrets", "--remove-machine-secrets")
# Mã thoát khi thiếu quyền Administrator (trùng mã ERROR_ACCESS_DENIED của Windows, giống --provision-db)
EXIT_NEEDS_ADMIN = 5


def wants_cli(argv: Sequence[str]) -> bool:
    """main.py gọi hàm này để biết có phải đang chạy lệnh quản trị kho khóa (không mở giao diện)."""
    return any(argument.split("=", 1)[0] in CLI_FLAGS for argument in argv)


def read_source_file(source: Path) -> Dict[str, str]:
    """Đọc + kiểm tra tệp nguồn: JSON object tên khóa -> giá trị (chuỗi khác rỗng). Sai -> SecretStoreError."""
    try:
        with open(source, "r", encoding="utf-8-sig") as stream:
            raw = json.load(stream)
    except (OSError, ValueError) as exc:
        raise SecretStoreError(f"Không đọc được tệp nguồn {source}: {exc}") from exc
    if not isinstance(raw, dict) or not raw:
        raise SecretStoreError(f"Tệp nguồn {source} phải chứa một JSON object \"TÊN_KHÓA\": \"giá trị\".")
    values: Dict[str, str] = {}
    for name, value in raw.items():
        check_name(name)
        if not isinstance(value, str) or not value:
            raise SecretStoreError(f"Giá trị của khóa {name} trong tệp nguồn phải là chuỗi khác rỗng.")
        values[name] = value
    return values


def stored_names(path: Path) -> list:
    """Tên các khóa đang có trong kho của máy (không giải mã, không lộ giá trị)."""
    try:
        with open(path, "r", encoding="utf-8-sig") as stream:
            raw = json.load(stream)
    except (OSError, ValueError):
        return []
    return sorted(str(name) for name in raw) if isinstance(raw, dict) else []


def run_cli(argv: Sequence[str]) -> int:
    """Xử lý --provision-secrets / --show-machine-secrets / --remove-machine-secrets. Trả về mã thoát."""
    _attach_console()
    parser = argparse.ArgumentParser(
        prog=APP_NAME_SYSTEM, description="Kho khóa bí mật dùng chung cho mọi người dùng trên máy")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--provision-secrets", metavar="TEP_NGUON",
                       help="tệp JSON \"TÊN_KHÓA\": \"giá trị\" cần cấp cho máy này")
    group.add_argument("--show-machine-secrets", action="store_true",
                       help="xem TÊN các khóa đang có trong kho của máy (không hiện giá trị)")
    group.add_argument("--remove-machine-secrets", nargs="*", metavar="TEN_KHOA",
                       help="xóa các khóa nêu tên; không nêu tên nào thì xóa cả kho của máy")
    parser.add_argument("--replace", action="store_true",
                        help="thay toàn bộ kho bằng tệp nguồn (mặc định: giữ khóa cũ, chỉ thêm/ghi đè)")
    parser.add_argument("--delete-source", action="store_true",
                        help="xóa tệp nguồn sau khi cấp thành công")
    try:
        args = parser.parse_args(list(argv))
    except SystemExit as exc:
        return int(exc.code or 0)

    target = machine_store_path()
    if args.show_machine_secrets:
        names = stored_names(target)
        if os.path.lexists(target) and not is_trusted_file(target):
            _print(f"CẢNH BÁO: {target} không do quản trị viên tạo ra (chủ sở hữu của tệp hoặc của thư mục "
                   "chứa nó không phải Administrators/SYSTEM). Phần mềm BỎ QUA kho này. "
                   "Hãy chạy lại --provision-secrets bằng quyền Administrator.")
        if not names:
            _print(f"Máy này chưa có kho khóa bí mật ({target}).")
            return 0
        _print(f"Kho khóa bí mật của máy: {target}")
        for name in names:
            _print(f"  {name} = ********")
        return 0

    if not _is_admin():
        _print("LỖI: lệnh này cần quyền Administrator. Hãy mở cmd/PowerShell bằng 'Run as administrator'.")
        return EXIT_NEEDS_ADMIN

    try:
        if args.remove_machine_secrets is not None:
            names = args.remove_machine_secrets or None
            existed = target.exists()
            removed = remove_machine_secrets(names, path=target)
            if names is None and existed:
                # Xóa cả tệp: báo đúng việc đã làm, kể cả khi tệp hỏng nên không đếm được khóa bên trong
                _print(f"Đã xóa cả kho khóa của máy {target} ({removed} khóa).")
            elif removed:
                _print(f"Đã xóa {removed} khóa ({', '.join(names)}) khỏi {target}.")
            else:
                _print(f"Không có khóa nào để xóa trong {target}.")
            return 0

        values = read_source_file(Path(args.provision_secrets))
        path = write_machine_secrets(values, replace=args.replace, path=target)
    except SecretStoreError as exc:
        _print(f"LỖI: {exc}")
        return 1

    _print(f"Đã ghi {len(values)} khóa vào kho của máy: {path}")
    _print("  " + ", ".join(sorted(values)))
    _print("Giá trị đã được mã hóa (DPAPI phạm vi máy); người dùng thường chỉ có quyền đọc tệp.")
    if args.delete_source:
        try:
            Path(args.provision_secrets).unlink()
            _print(f"Đã xóa tệp nguồn {args.provision_secrets}.")
        except OSError as exc:
            _print(f"CẢNH BÁO: không xóa được tệp nguồn ({exc}). Hãy tự xóa vì nó chứa khóa dạng thường.")
    else:
        _print("Nhớ xóa hoặc cất kỹ tệp nguồn: nó chứa khóa dạng thường.")
    return 0
