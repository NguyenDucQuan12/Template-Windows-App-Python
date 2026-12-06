# -*- coding: utf-8 -*-
"""
DatabasesFrame
--------------
Mục "Database" của trang Cơ sở dữ liệu. Toàn bộ chức năng quản trị (Recovery Model, kiểm tra thư mục,
dọn tệp backup cũ, orphan users, DBCC CHECKDB) nằm trong DatabaseAdminFrame; khung này chỉ là vỏ bọc
để giữ nguyên cấu trúc điều hướng của trang.
"""
from gui.backup_page.base import BackupFrame
from gui.backup_page.database_admin_frame import DatabaseAdminFrame


class DatabasesFrame(BackupFrame):
    """Khung quản lý database: chứa DatabaseAdminFrame."""

    def __init__(self, parent, owner_page):
        """
        Args:
            parent: widget cha (CTkFrame/CTk)
            owner_page: DatabasePage (có `sql` là phiên kết nối SQL Server dùng chung)
        """
        super().__init__(parent, owner_page)

        self.admin_frame = DatabaseAdminFrame(self, owner_page)
        self.admin_frame.pack(fill="both", expand=True)

    def on_show(self):
        """Mục Database được mở: để khung quản trị nạp dữ liệu nếu cần."""
        self.admin_frame.on_show()

    def on_connection_changed(self):
        """Kết nối SQL Server vừa thay đổi: báo cho khung quản trị."""
        self.admin_frame.on_connection_changed()
