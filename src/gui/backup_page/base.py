"""
Lớp cơ sở cho các khung con của trang "Cơ sở dữ liệu".

Mọi khung con:
- nhận (parent, owner_page) như trước; `self.owner` là DatabasePage chứa state dùng chung;
- truy cập SQL Server qua `self.sql` (services.sql_server_session.SqlServerSession):
  mỗi thao tác mở một connection ngắn hạn trong LUỒNG NỀN rồi tự đóng;
- thừa hưởng từ BasePage: run_async(), ui(), show_loading(), later(), debounce(), cleanup().
"""
from gui.base_page import BasePage
from services.sql_server_session import SqlServerSession

NOT_CONNECTED_MESSAGE = "Chưa kết nối SQL Server. Hãy kết nối ở mục \"Kết nối\" trước."


class BackupFrame(BasePage):
    """Khung con của trang Cơ sở dữ liệu."""

    def __init__(self, parent, owner_page, **frame_kwargs):
        super().__init__(parent, getattr(owner_page, "db", None),
                         app_context=getattr(owner_page, "context", None), **frame_kwargs)
        self.owner = owner_page   # DatabasePage: cấu hình, danh sách DB đã chọn, phiên kết nối

    @property
    def sql(self) -> SqlServerSession:
        """Phiên kết nối SQL Server dùng chung của trang Cơ sở dữ liệu."""
        return self.owner.sql

    def loading_anchor(self):
        """Màn hình chờ nằm giữa vùng nội dung (không che thanh điều hướng)."""
        return self.parent

    def require_connection(self, notify: bool = True) -> bool:
        """True nếu đã kết nối SQL Server; chưa thì (tùy chọn) nhắc người dùng."""
        if self.sql.is_configured:
            return True
        if notify:
            self.show_warning("Chưa kết nối", NOT_CONNECTED_MESSAGE)
        return False

    def on_connection_changed(self) -> None:
        """Được gọi khi người dùng kết nối (lại) tới SQL Server. Lớp con ghi đè nếu cần nạp lại dữ liệu."""

    def on_databases_changed(self) -> None:
        """Được gọi khi danh sách CSDL được chọn để backup thay đổi. Lớp con ghi đè nếu cần."""
