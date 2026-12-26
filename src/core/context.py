"""
AppContext: gói các dịch vụ dùng chung để truyền cho các trang giao diện.

Trang nào cần thì khai báo thêm tham số `app_context` trong `__init__`:

    class ReportPage(BasePage):
        def __init__(self, parent, database_service, app_context=None):
            super().__init__(parent, database_service, app_context=app_context)
            # Cách 1 - công việc cố định trong mã nguồn: hằng ngày lúc 07:30
            self.context.scheduler.add_daily_job(self.export_report, hour=7, minute=30,
                                                 job_id="report.daily_export")
            # Cách 2 - tác vụ để Admin tự bật/tắt và đổi giờ ở trang "Lập lịch":
            #   self.context.task_manager.register(TaskDefinition(...))
            #   (xem schedule_work/tasks.py)

Trang không khai báo `app_context` vẫn hoạt động bình thường với cấu trúc cũ
`__init__(self, parent, database_service)`.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional


@dataclass
class AppContext:
    """Các dịch vụ dùng chung của ứng dụng."""

    app: Any                                  # Cửa sổ chính (main.App)
    database: Any                             # services.database_service.MyDatabase (một instance duy nhất)
    scheduler: Any                            # schedule_work.scheduler.JobScheduler
    ui: Any                                   # core.ui_dispatcher.UiDispatcher
    get_session: Callable[[], Optional[Any]]  # Trả về AuthSession hiện tại hoặc None
    # schedule_work.tasks.ScheduledTaskManager: đăng ký tác vụ để Admin lập lịch ở trang "Lập lịch"
    task_manager: Any = None
    # services.notification_service.NotificationCenter: kho thông báo dùng chung (chuông ở thanh trên cùng).
    # Trang nào cũng báo được cho người dùng: self.context.notifications.add("Tiêu đề", "Nội dung")
    notifications: Any = None

    @property
    def session(self) -> Optional[Any]:
        """Phiên đăng nhập hiện tại (services.auth_adapter.AuthSession) hoặc None."""
        return self.get_session()

    @property
    def permission(self) -> Optional[str]:
        """Quyền của người dùng hiện tại (Admin / User / Guest) hoặc None nếu chưa đăng nhập."""
        session = self.get_session()
        return getattr(session, "permission", None)

    @property
    def user_email(self) -> Optional[str]:
        """Email của người dùng hiện tại hoặc None nếu chưa đăng nhập."""
        session = self.get_session()
        return getattr(session, "email", None)
