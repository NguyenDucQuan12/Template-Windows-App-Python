"""
Các khung con của trang "Cơ sở dữ liệu" (xem gui/database_window.py).
Mỗi khung kế thừa gui.backup_page.base.BackupFrame và nhận (parent, owner_page).
"""
from .dashboard_frame import DashboardFrame
from .connection_frame import ConnectionFrame
from .databases_frame import DatabasesFrame
from .schedule_frame import ScheduleFrame
from .restore_frame import RestoreFrame
from .logs_frame import LogsFrame
from .monitor_frame import MonitorFrame

__all__ = [
    "DashboardFrame",
    "ConnectionFrame",
    "DatabasesFrame",
    "ScheduleFrame",
    "RestoreFrame",
    "LogsFrame",
    "MonitorFrame",
]
