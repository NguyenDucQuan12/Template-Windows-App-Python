"""Các lỗi và mã thoát của trình cập nhật (phần mềm chính đọc mã thoát của lệnh `stage`)."""


class UpdateError(Exception):
    """Lỗi chung khi cập nhật."""


class ConfigError(UpdateError):
    """Tệp cấu hình cập nhật thiếu/sai."""


class VerificationError(UpdateError):
    """Bản kê khai hoặc gói cập nhật không qua được kiểm tra chữ ký/mã băm."""


class BusyError(UpdateError):
    """Một trình cập nhật khác đang chạy, hoặc phần mềm chưa thoát kịp."""


# Mã thoát
EXIT_OK = 0              # Thành công / không có gì mới
EXIT_UPDATE = 10         # stage: đã có gói chờ cài; apply/update: đã cài bản mới
EXIT_CONFIG = 2          # Cấu hình lỗi
EXIT_BUSY = 3            # Đang có trình cập nhật khác chạy, hoặc hết thời gian chờ phần mềm thoát
EXIT_FAILED = 4          # Lỗi (mạng, chữ ký, ghi tệp...) - phần mềm giữ nguyên phiên bản cũ
EXIT_ROLLED_BACK = 5     # Đã cài nhưng bản mới không khởi động được -> đã quay về bản cũ
