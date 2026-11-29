"""
Cấu hình logger cho ứng dụng:
- Ghi log vào  %APPDATA%/<APP_FOLDER_LOG>/log/<DD-MM-YY>/log.log
- Ghi print/lỗi chưa bắt (stdout/stderr) vào  .../<DD-MM-YY>/system_out.log
  (khi đóng gói không có terminal nên cần lưu ra tệp)
- Tự chuyển sang thư mục của ngày mới ngay ở lần ghi đầu tiên sau 0h (không cần thread nền)
- Tự xóa thư mục log cũ quá LOG_EXPIRATION_DAYS ngày

Cách dùng (chỉ gọi 1 lần trong main.py):
    from logger.logger import setup_logging
    setup_logging(logging.INFO)

Các tệp khác chỉ cần:  logger = logging.getLogger(__name__)
"""
import datetime
import io
import logging
import os
import shutil
import sys
import threading

from utils.constants import APP_FOLDER_LOG

# Định dạng tên thư mục theo ngày, vd: 03-03-25
DAY_FORMAT = "%d-%m-%y"
# Số ngày lưu trữ log, quá thời gian này thì tự động xóa thư mục
LOG_EXPIRATION_DAYS = 15

# Các tệp log trong thư mục ngày, vd: 03-03-25/log.log
LOG_FILE_NAME = "log.log"
PRINT_FILE_NAME = "system_out.log"
LOG_FORMAT = "%(asctime)s %(levelname)s:\t %(filename)s - Line: %(lineno)d message: %(message)s"
LOG_DATE_FORMAT = "%d/%m/%Y %I:%M:%S %p"

# Thư mục gốc chứa log: C:\Users\<user>\AppData\Roaming\<APP_FOLDER_LOG>\log
_appdata_dir = os.getenv("APPDATA") or os.path.expanduser("~")
log_root_dir = os.path.join(_appdata_dir, APP_FOLDER_LOG, "log")


def _today() -> str:
    """
    Trả về ngày hôm nay theo định dạng DAY_FORMAT, vd: 03-03-25
    """
    return datetime.datetime.now().strftime(DAY_FORMAT)

def _day_file(day: str, file_name: str) -> str:
    """
    Trả về đường dẫn tệp trong thư mục của ngày `day`, tạo thư mục nếu chưa có.
    """
    day_dir = os.path.join(log_root_dir, day)
    os.makedirs(day_dir, exist_ok=True)
    return os.path.join(day_dir, file_name)

def delete_old_logs(max_days: int = LOG_EXPIRATION_DAYS) -> list[str]:
    """
    Xóa các thư mục log (tên dạng DD-MM-YY) cũ hơn `max_days` ngày.
    Tuổi được tính theo TÊN thư mục, không theo thời gian sửa đổi (mtime) — mtime của
    thư mục trên Windows có thể thay đổi bất ngờ (antivirus, indexer, xóa/tạo tệp bên trong).

    Trả về danh sách thư mục đã xóa. Hàm KHÔNG tự ghi log vì nó được gọi từ bên trong
    handler (ghi log lúc đó sẽ gọi ngược lại chính handler).
    """
    removed: list[str] = []
    if not os.path.isdir(log_root_dir):
        return removed

    today = datetime.datetime.now()
    for folder in os.listdir(log_root_dir):
        folder_path = os.path.join(log_root_dir, folder)
        if not os.path.isdir(folder_path):
            continue
        try:
            folder_date = datetime.datetime.strptime(folder, DAY_FORMAT)
        except ValueError:
            continue  # Không phải thư mục ngày -> bỏ qua
        if (today - folder_date).days > max_days:
            # ignore_errors=True: tệp đang bị mở (vd app khác) thì bỏ qua, không crash
            shutil.rmtree(folder_path, ignore_errors=True)
            removed.append(folder_path)
    return removed


class DailyFolderFileHandler(logging.FileHandler):
    """
    FileHandler tự chuyển sang  <log_root_dir>/<DD-MM-YY>/log.log  khi sang ngày mới.

    Ngày được kiểm tra ngay trước mỗi lần ghi, nên bản ghi đầu tiên sau 0h luôn vào đúng
    thư mục mới. logging gọi emit() trong khi đã giữ self.lock, nên việc đổi tệp an toàn
    khi nhiều thread cùng ghi log.
    """

    def __init__(self, formatter: logging.Formatter | None = None) -> None:
        self.current_day = _today()
        super().__init__(_day_file(self.current_day, LOG_FILE_NAME), mode="a", encoding="utf-8")
        if formatter is not None:
            self.setFormatter(formatter)  # Gắn trước _cleanup để dòng log xóa thư mục cũng có định dạng
        self._cleanup()

    def _write_internal(self, level: int, msg: str) -> None:
        """Ghi một dòng thẳng vào tệp hiện tại, không đi qua logger (tránh đệ quy)."""
        record = logging.LogRecord("logger", level, __file__, 0, msg, None, None)
        logging.FileHandler.emit(self, record)

    def _cleanup(self) -> None:
        try:
            removed = delete_old_logs()
        except Exception as e:  # pylint: disable=broad-except
            self._write_internal(logging.ERROR, f"Không thể xóa thư mục log cũ: {e}")
            return
        for path in removed:
            self._write_internal(logging.INFO, f"Xóa thư mục log cũ: {path}")

    def _rollover_if_new_day(self) -> None:
        day_now = _today()
        if day_now == self.current_day:
            return
        old_path = self.baseFilename
        self.current_day = day_now
        if self.stream:
            self.stream.close()
            self.stream = None  # FileHandler.emit() sẽ tự mở lại theo baseFilename mới
        self.baseFilename = _day_file(day_now, LOG_FILE_NAME)
        self._write_internal(logging.INFO, f"Sang ngày mới, tiếp tục log từ tệp: {old_path}")
        self._cleanup()

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._rollover_if_new_day()
        except Exception:  # pylint: disable=broad-except
            self.handleError(record)
        super().emit(record)


class DailyFolderStream(io.TextIOBase):
    """
    Thay thế sys.stdout / sys.stderr: ghi vào  <log_root_dir>/<DD-MM-YY>/system_out.log
    và tự chuyển tệp khi sang ngày mới.

    - Dùng CHUNG 1 tệp cho stdout và stderr (1 handle duy nhất) -> không bị chồng chéo nội dung.
    - Mọi thao tác nằm trong lock, và tệp mới được mở TRƯỚC khi đóng tệp cũ, nên thread khác
      đang print() không bao giờ gặp lỗi "I/O operation on closed file".
    """

    def __init__(self) -> None:
        super().__init__()
        self._lock = threading.Lock()
        self._day = _today()
        self._file = self._open(self._day)

    @staticmethod
    def _open(day: str):
        # buffering=1: ghi theo từng dòng -> app crash vẫn không mất các dòng print cuối
        return open(_day_file(day, PRINT_FILE_NAME), mode="a", encoding="utf-8", buffering=1)  # pylint: disable=consider-using-with

    def _rollover_if_new_day(self) -> None:
        day_now = _today()
        if day_now == self._day:
            return
        new_file = self._open(day_now)
        old_file, self._file, self._day = self._file, new_file, day_now
        try:
            old_file.close()
        except OSError:
            pass

    @property
    def encoding(self) -> str:  # type: ignore[override]
        return "utf-8"

    def writable(self) -> bool:
        return True

    def isatty(self) -> bool:
        return False

    def write(self, s: str) -> int:
        with self._lock:
            try:
                self._rollover_if_new_day()
            except OSError:
                pass  # Không mở được tệp mới -> tiếp tục ghi vào tệp cũ
            return self._file.write(s)

    def flush(self) -> None:
        with self._lock:
            self._file.flush()

    def fileno(self) -> int:
        with self._lock:
            return self._file.fileno()

    def close(self) -> None:
        with self._lock:
            self._file.close()
        super().close()


_configured = False


def setup_logging(level: int = logging.INFO, redirect_std: bool = True) -> None:
    """
    Cấu hình root logger (thay cho logging.basicConfig). Gọi 1 lần khi khởi động app;
    gọi lại lần nữa sẽ không làm gì.

    - level: mức log của root logger (logging.DEBUG / INFO / ...).
    - redirect_std: chuyển print()/traceback sang system_out.log. Khi debug trong IDE
      có thể đặt False để vẫn thấy print trên terminal.
    """
    global _configured  # pylint: disable=global-statement  # chỉ là cờ "đã cấu hình", không đổi sau đó
    if _configured:
        return
    _configured = True

    if redirect_std:
        stream = DailyFolderStream()
        sys.stdout = stream
        sys.stderr = stream

    root = logging.getLogger()
    # Tương đương force=True của basicConfig: gỡ handler có sẵn do thư viện khác gắn vào
    for handler in root.handlers[:]:
        root.removeHandler(handler)
        handler.close()
    root.addHandler(DailyFolderFileHandler(logging.Formatter(LOG_FORMAT, datefmt=LOG_DATE_FORMAT)))
    root.setLevel(level)
