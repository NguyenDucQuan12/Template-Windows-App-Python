# -*- coding: utf-8 -*-
"""
DatabasePage (lazy-load)
- Trang tổng: sidebar bên trái + vùng nội dung bên phải.
- Khởi tạo trang con theo nhu cầu (lazy-load) => khởi động nhanh, tiết kiệm tài nguyên.
- Giữ state chia sẻ: phiên kết nối SQL Server, danh sách DB được chọn, cấu hình JSON.
- Tích hợp lưu/đọc cấu hình qua utils.app_config (data/backup/scheduler.json).

Cấu trúc kết nối:
- `self.sql` (SqlServerSession) là NƠI DUY NHẤT giữ thông số kết nối tới máy chủ SQL mà người dùng
  nhập ở mục "Kết nối". Các trang con gọi `self.sql.query(...)` / `self.sql.execute(...)` /
  `with self.sql.connect() as conn:` trong luồng nền; mỗi thao tác dùng một connection ngắn hạn.
"""

import logging
from typing import Optional, Dict, Any, Set
from datetime import datetime
import customtkinter as ctk

# Mở comment 3 dòng bên dưới mỗi khi test (Chạy trực tiếp hàm if __main__)
import os,sys
PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(PROJECT_DIR)

from core.paths import data_path
from gui.base_page import BasePage
from gui.dpi import flush_pending_scaling
# Các frame con
from gui.backup_page import (
    DashboardFrame,
    ConnectionFrame,
    DatabasesFrame,
    ScheduleFrame,
    RestoreFrame,
    LogsFrame,
    MonitorFrame,
)
from services.database_service import MyDatabase
from services.sql_server_session import SqlServerSession
from utils.app_config import load_config, save_config
from utils.constants import FILE_PATH
from utils.utils import get_odbc_drivers_for_sql_server

logger = logging.getLogger(__name__)

# Tệp cấu hình của trang (tính từ thư mục data); giữ tên CONFIG_PATH để tương thích
CONFIG_PATH = "data/" + FILE_PATH["BACKUP_CONFIG"]

# Lớp frame tương ứng với từng mục của sidebar (tạo khi người dùng mở lần đầu)
_PAGE_CLASSES = {
    "Connection": ConnectionFrame,
    "Dashboard": DashboardFrame,
    "Monitor": MonitorFrame,
    "Databases": DatabasesFrame,
    "Schedule": ScheduleFrame,
    "Restore": RestoreFrame,
    "Logs": LogsFrame,
}


class DatabasePage(BasePage):
    """
    Trang tổng điều khiển MSSQL Backup:
      - Sidebar các mục: Kết nối / Dashboard / Giám sát / Database / Lịch Backup / Restore / Logs
      - Content hiển thị page tương ứng (tạo/lưu page theo lazy-load)
      - State dùng chung giữa các page thông qua self: phiên kết nối, cấu hình, danh sách DB...
    """
    ACTIVE_COLOR = ("gray75", "gray25")

    def __init__(self, parent, database_service: MyDatabase = None, app_context=None):
        super().__init__(parent, database_service, app_context=app_context)

        # Danh sách driver ODBC khả dụng (đọc một lần)
        self.odbc_drivers = get_odbc_drivers_for_sql_server()

        # Phiên kết nối tới máy chủ SQL do người dùng nhập ở mục "Kết nối"
        self.sql = SqlServerSession()

        # Đọc cấu hình JSON: bản người dùng đã lưu, nếu chưa có thì bản mặc định đi kèm chương trình
        self.settings: Dict[str, Any] = load_config(str(data_path(FILE_PATH["BACKUP_CONFIG"])))

        # Tập hợp DB đã chọn để backup (đồng bộ từ cấu hình)
        self.selected_databases: Set[str] = {
            name for name in self.settings.get("databases", []) if isinstance(name, str)}

        # ------------------------- BỐ CỤC 1x2 -------------------------
        # Cột 0: sidebar, cột 1: content
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        self._build_sidebar()
        self._build_content()

        # Mặc định mở trang Kết nối khi vào màn hình chính
        self.show_page("Connection")

    # ======================================================================
    # Kết nối
    # ======================================================================
    @property
    def connection_string(self) -> Optional[str]:
        """Chuỗi kết nối hiện tại (None nếu chưa kết nối). Giữ lại để tương thích mã cũ."""
        info = self.sql.info
        return info.connection_string() if info is not None else None

    def notify_connection_changed(self):
        """Báo cho các trang con đã tạo biết kết nối vừa thay đổi (để nạp lại dữ liệu)."""
        for page in self.pages.values():
            self._call(page, "on_connection_changed")

    def notify_databases_changed(self):
        """Báo cho các trang con đã tạo biết danh sách CSDL được chọn vừa thay đổi."""
        for page in self.pages.values():
            self._call(page, "on_databases_changed")

    @staticmethod
    def _call(page, hook_name: str):
        hook = getattr(page, hook_name, None)
        if callable(hook):
            try:
                hook()
            except Exception:  # pylint: disable=broad-except
                logger.exception("Lỗi %s của trang %s", hook_name, type(page).__name__)

    # ======================================================================
    # Sidebar (bên trái)
    # ======================================================================
    def _build_sidebar(self):
        """Tạo sidebar với danh sách nút điều hướng."""
        self.sidebar = ctk.CTkFrame(self)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_columnconfigure(0, weight=1)

        # Tiêu đề khu vực
        ctk.CTkLabel(
            self.sidebar,
            text="MSSQL Backup",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).grid(row=0, column=0, padx=20, pady=(20, 10))

        # Danh sách các page: (text hiển thị, key nội bộ)
        self._nav_defs = [
            ("Kết nối", "Connection"),
            ("Dashboard", "Dashboard"),
            ("Giám sát", "Monitor"),
            ("Database", "Databases"),
            ("Lịch Backup", "Schedule"),
            ("Restore", "Restore"),
            ("Logs", "Logs"),
        ]

        # Tạo các nút điều hướng theo danh sách trên
        self.nav_buttons: Dict[str, ctk.CTkButton] = {}
        for idx, (text, key) in enumerate(self._nav_defs, start=1):
            btn = ctk.CTkButton(self.sidebar, text=text, fg_color="transparent",
                                command=lambda k=key: self.show_page(k))
            btn.grid(row=idx, column=0, padx=20, pady=6, sticky="ew")
            self.nav_buttons[key] = btn

        # Khoảng trống giãn ở cuối
        self.sidebar.grid_rowconfigure(len(self._nav_defs) + 1, weight=1)

    # ======================================================================
    # Content (vùng chính, lazy-load)
    # ======================================================================
    def _build_content(self):
        """Khởi tạo vùng nội dung và kho chứa trang con (lazy)."""
        self.content = ctk.CTkFrame(self)
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)

        # Lưu các frame đã tạo để tái sử dụng (key -> frame)
        self.pages: Dict[str, ctk.CTkFrame] = {}
        self.active_key: Optional[str] = None  # page hiện đang hiển thị

    def _get_page(self, key: str) -> Optional[ctk.CTkFrame]:
        """
        Lấy (hoặc tạo) frame theo key. Chỉ tạo khi lần đầu gọi -> lazy-load.
        """
        if key in self.pages:
            return self.pages[key]

        page_class = _PAGE_CLASSES.get(key)
        if page_class is None:
            # Không có key hợp lệ -> trả None
            logger.warning("Yêu cầu trang không hợp lệ: %s", key)
            return None

        # Ghi vào kho để tái sử dụng; trang chỉ được đưa lên lưới trong show_page()
        page = page_class(self.content, self)
        self.pages[key] = page
        return page

    def show_page(self, key: str):
        """
        Hiển thị trang theo key:
          - Lấy/tạo trang yêu cầu
          - Ẩn trang hiện tại
          - Hiện trang mới và cập nhật màu nút điều hướng
        """
        if key == self.active_key and key in self.pages:
            return
        try:
            page = self._get_page(key)
        except Exception:  # pylint: disable=broad-except
            logger.exception("Không tạo được trang %s", key)
            self.show_error("Lỗi", f"Không mở được mục \"{key}\".\nXem tệp log để biết chi tiết.")
            return
        if not page:
            return

        # Ẩn trang cũ (nếu có). Dùng grid_forget thay cho grid_remove: CustomTkinter tự hiện lại
        # widget ẩn bằng grid_remove khi cửa sổ sang màn hình có DPI khác (xem gui/dpi.py).
        previous = self.pages.get(self.active_key) if self.active_key else None
        if previous is not None:
            previous.grid_forget()
            self._call(previous, "on_hide")
            if self.active_key in self.nav_buttons:
                # Màu nút cũ về trong suốt
                self.nav_buttons[self.active_key].configure(fg_color="transparent")

        # Hiện trang mới (hoàn tất việc co giãn theo DPI còn chờ ở nền trước khi trang lộ ra)
        flush_pending_scaling(self)
        page.grid(row=0, column=0, sticky="nsew")
        self.active_key = key
        if key in self.nav_buttons:
            # Đánh dấu nút đang chọn
            self.nav_buttons[key].configure(fg_color=self.ACTIVE_COLOR)
        self._call(page, "on_show")

        logger.info("Đã chuyển sang trang: %s", key)

    def on_show(self):
        """Trang Cơ sở dữ liệu được mở lại từ thanh điều hướng chính: báo cho trang con đang hiện."""
        page = self.pages.get(self.active_key) if self.active_key else None
        if page is not None:
            self._call(page, "on_show")

    def on_hide(self):
        """Người dùng chuyển sang mục khác của ứng dụng: báo cho trang con đang hiện."""
        page = self.pages.get(self.active_key) if self.active_key else None
        if page is not None:
            self._call(page, "on_hide")

    # ======================================================================
    # Tiện ích chia sẻ cho các frame con
    # ======================================================================
    def add_database_for_backup(self, name: str) -> bool:
        """
        Thêm DB vào danh sách backup (set) và trả True nếu là phần tử mới
        (False nếu đã tồn tại).
        """
        if name in self.selected_databases:
            return False
        self.selected_databases.add(name)
        return True

    def timestamp_str(self) -> str:
        """Chuỗi timestamp ngắn để đóng dấu tên file backup (YYYYMMDD_HHMMSS)."""
        return datetime.now().strftime("%Y%m%d_%H%M%S")

    def save_config(self, silent: bool = False) -> bool:
        """
        Ghi state hiện tại vào file JSON cấu hình:
          - connection (được cập nhật từ ConnectionFrame, không gồm mật khẩu kết nối)
          - databases (từ self.selected_databases)
          - per_db (thư mục, lịch, Task Scheduler - mật khẩu được mã hóa bằng DPAPI khi ghi)
        Trả True nếu ghi thành công.
        """
        # Đồng bộ danh sách DB được chọn về mảng có thứ tự
        self.settings["databases"] = sorted(self.selected_databases)

        target = data_path(FILE_PATH["BACKUP_CONFIG"], for_write=True)
        try:
            save_config(str(target), self.settings)
        except OSError as error:
            logger.error("Không lưu được cấu hình %s: %s", target, error)
            self.show_error("Cấu hình", f"Không lưu được cấu hình vào:\n{target}\n\n{error}")
            return False

        if not silent:
            # Thông báo nhẹ cho người dùng
            self.show_info("Cấu hình", f"Đã lưu cấu hình vào {target}")
        return True


if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    root = ctk.CTk()
    root.geometry("1200x720")
    root.title("DatabasePage — Demo")
    demo_page = DatabasePage(root, database_service=None)
    demo_page.pack(fill="both", expand=True)
    root.mainloop()
