"""
Mô tả máy đang chạy phần mềm, để ghi vào cột DeviceInfo của phiên đăng nhập (bảng dbo.AuthSessions).

Quản trị viên đọc cột này ở bảng "Phiên đăng nhập" của trang chủ để biết một tài khoản đang đăng nhập ở
máy nào. Chuỗi gồm các phần cách nhau bằng " | ", theo đúng thứ tự:

    <tên máy> | <người dùng Windows> | <hệ điều hành> | <ứng dụng (cách đăng nhập, kiểu phiên)> | <địa chỉ IP>

Bốn phần đầu do describe_device() tạo trên máy người dùng. Phần địa chỉ IP do máy chủ CSDL nối thêm lúc lưu
phiên (create_session_by_email trong services/database_service.py), vì máy chủ thấy địa chỉ thật của kết nối.

Phiên do bản phần mềm cũ tạo chỉ có một phần ("Quan Desktop (local, Remember)"): parse_device_info() trả
phần đó ở trường `app`, các trường còn lại rỗng.
"""
from __future__ import annotations

import getpass
import os
import platform
import socket
from dataclasses import dataclass

from utils.constants import APP_NAME_SYSTEM

SEPARATOR = " | "
# Giá trị SQL Server trả về khi phần mềm chạy ngay trên máy chủ CSDL (kết nối không qua mạng)
LOCAL_MACHINE_ADDRESS = "<local machine>"
# Độ dài tối đa của từng phần. Tổng bốn phần + dấu cách phải chừa chỗ cho địa chỉ IP (tối đa 48 ký tự)
# trong cột DeviceInfo NVARCHAR(256).
_MAX_MACHINE = 48
_MAX_USER = 64
_MAX_SYSTEM = 32
_MAX_APP = 48


@dataclass(frozen=True)
class DeviceInfo:
    """Các phần của một chuỗi DeviceInfo đã tách ra; phần không có là chuỗi rỗng."""

    machine: str = ""           # Tên máy tính
    windows_user: str = ""      # Người dùng Windows đang mở phần mềm
    system: str = ""            # Hệ điều hành
    app: str = ""               # Ứng dụng, cách đăng nhập, kiểu phiên
    address: str = ""           # Địa chỉ IP mà máy chủ CSDL nhìn thấy

    @property
    def address_text(self) -> str:
        """Địa chỉ IP để hiển thị cho người dùng (phần mềm chạy ngay trên máy chủ CSDL thì không có IP)."""
        return "Máy chủ CSDL" if self.address == LOCAL_MACHINE_ADDRESS else self.address


def _clean(value, maximum: int) -> str:
    """Bỏ ký tự điều khiển và dấu "|" (dấu phân cách), gộp khoảng trắng, cắt bớt cho vừa `maximum` ký tự."""
    text = "".join(" " if (character == "|" or not character.isprintable()) else character
                   for character in str(value or ""))
    return " ".join(text.split())[:maximum].rstrip()


def _machine_name() -> str:
    return os.environ.get("COMPUTERNAME") or socket.gethostname()


def _windows_user() -> str:
    try:
        user = getpass.getuser()
    except (KeyError, OSError, ImportError):
        return ""
    domain = os.environ.get("USERDOMAIN", "")
    # Máy trong miền: thêm tên miền để phân biệt hai người trùng tên ở hai miền
    if domain and domain.casefold() != _machine_name().casefold():
        return f"{domain}\\{user}"
    return user


def machine_name() -> str:
    """Tên máy này, viết đúng như trong chuỗi DeviceInfo (để so với lịch sử đăng nhập, ghi vào thông báo)."""
    return _clean(_machine_name(), _MAX_MACHINE)


def describe_device(provider: str, kind: str) -> str:
    """
    Chuỗi mô tả máy này, chưa có địa chỉ IP.
    - provider: cách đăng nhập ("local", "google"...).
    - kind    : kiểu phiên ("Remember" = có ghi nhớ đăng nhập, "Session" = chỉ trong lần mở này).
    """
    parts = (
        machine_name(),
        _clean(_windows_user(), _MAX_USER),
        _clean(f"{platform.system()} {platform.release()}", _MAX_SYSTEM),
        _clean(f"{APP_NAME_SYSTEM} ({provider}, {kind})", _MAX_APP),
    )
    return SEPARATOR.join(parts)


def parse_device_info(text) -> DeviceInfo:
    """Tách chuỗi DeviceInfo đọc từ CSDL. Chuỗi kiểu cũ (không đủ bốn phần) nằm trọn trong trường `app`."""
    raw = str(text or "").strip()
    parts = [part.strip() for part in raw.split(SEPARATOR.strip())]
    if len(parts) < 4:
        return DeviceInfo(app=raw)
    return DeviceInfo(machine=parts[0], windows_user=parts[1], system=parts[2], app=parts[3],
                      address=parts[4] if len(parts) > 4 else "")
