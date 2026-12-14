"""
Các tác vụ tự động có sẵn của ứng dụng. Mỗi tác vụ xuất hiện ở trang "Lập lịch" để Admin
bật/tắt, đổi giờ chạy, nhập tham số và chạy thử.

THÊM TÁC VỤ MỚI: viết một hàm nhận `ctx` (TaskRunContext) rồi thêm một TaskDefinition vào danh sách
trong hàm builtin_task_definitions() bên dưới - hoặc gọi `app_context.task_manager.register(...)`
ở nơi khác (ví dụ trong một trang giao diện). Xem hướng dẫn ở đầu tệp schedule_work/tasks.py.

Lưu ý: hàm tác vụ chạy trong LUỒNG NỀN (trừ khi run_on_ui=True) -> không chạm vào widget.
Muốn báo thất bại thì ném ngoại lệ; chuỗi trả về là dòng kết quả hiển thị trên giao diện.
"""
import html
import logging
import re
from datetime import datetime
from typing import List, Optional

from schedule_work.tasks import ScheduleSpec, TaskDefinition, TaskParameter, TaskRunContext
from utils.constants import APP_NAME_SYSTEM, SCHEDULE

logger = logging.getLogger(__name__)

_EMAIL_PATTERN = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


# ---------------------------------------------------------------------------
# Hàm kiểm tra tham số
# ---------------------------------------------------------------------------

def _validate_email(value: str) -> Optional[str]:
    """Một hoặc nhiều địa chỉ email, ngăn cách bằng dấu ; hoặc dấu ,"""
    addresses = [item.strip() for item in re.split(r"[;,]", value) if item.strip()]
    if not addresses:
        return "chưa nhập địa chỉ email"
    for address in addresses:
        if len(address) > 254 or not _EMAIL_PATTERN.fullmatch(address):
            return f"địa chỉ email không hợp lệ: {address}"
    return None


def _validate_positive_days(value: str) -> Optional[str]:
    try:
        days = int(value)
    except ValueError:
        return "phải là số nguyên"
    if not 1 <= days <= 3650:
        return "phải từ 1 đến 3650 ngày"
    return None


def _require_database(ctx: TaskRunContext):
    database = ctx.database
    if database is None:
        raise RuntimeError("Chưa có kết nối cơ sở dữ liệu của ứng dụng")
    return database


# ---------------------------------------------------------------------------
# Các hàm thực hiện tác vụ
# ---------------------------------------------------------------------------

def cleanup_expired_sessions(ctx: TaskRunContext) -> str:
    """Xóa các phiên đăng nhập đã hết hạn/thu hồi quá lâu trong bảng AuthSessions."""
    result = _require_database(ctx).cleanup_expired_sessions()
    if not result.get("success"):
        raise RuntimeError(result.get("message") or "Không dọn được phiên đăng nhập hết hạn")
    return f"Đã xóa {len(result.get('data') or [])} phiên đăng nhập hết hạn"


def cleanup_old_logs(ctx: TaskRunContext) -> str:
    """Xóa các thư mục log cũ hơn số ngày chỉ định."""
    # Nạp trễ để mô-đun này dùng được cả khi chưa cấu hình logger của ứng dụng (kiểm thử)
    from logger.logger import delete_old_logs  # pylint: disable=import-outside-toplevel

    days = int(ctx.param("days", "15") or "15")
    removed = delete_old_logs(days)
    return f"Đã xóa {len(removed)} thư mục log cũ hơn {days} ngày"


def check_for_update(ctx: TaskRunContext) -> str:
    """
    Yêu cầu tải ngầm phiên bản mới ngay (chạy trên luồng giao diện). Bình thường phần mềm đã tự
    kiểm tra định kỳ; tác vụ này dùng khi Admin muốn đặt lịch riêng.
    """
    app = ctx.app
    update_service = getattr(app, "update_service", None)
    if app is None or update_service is None or not update_service.enabled:
        return "Chưa cấu hình cập nhật tự động (hoặc đang chạy mã nguồn) - bỏ qua"
    app.get_information_from_server()
    return "Đã yêu cầu tải ngầm phiên bản mới (nếu có), bản mới được cài khi phần mềm thoát"


def check_database_health(ctx: TaskRunContext) -> str:
    """Kiểm tra ứng dụng còn kết nối được tới cơ sở dữ liệu hay không."""
    if not _require_database(ctx).check_connection():
        raise ConnectionError("Không kết nối được tới cơ sở dữ liệu")
    return "Kết nối cơ sở dữ liệu hoạt động bình thường"


def _account_report_html(rows: List[tuple]) -> str:
    """Dựng nội dung email thống kê tài khoản từ dữ liệu get_information_all_user()."""
    # Cột: UserId, UserName, Email, IsActivate, ActivatedAt, Privilege, AuthVersion
    total = len(rows)
    pending = [row for row in rows if not row[3]]
    by_role = {}
    for row in rows:
        by_role[row[5] or "(chưa có)"] = by_role.get(row[5] or "(chưa có)", 0) + 1

    role_items = "".join(f"<li>{html.escape(str(role))}: <strong>{count}</strong></li>"
                         for role, count in sorted(by_role.items(), key=lambda item: str(item[0])))
    if pending:
        pending_rows = "".join(
            f"<tr><td style='padding:4px 10px;border:1px solid #ccc'>{html.escape(str(row[1] or ''))}</td>"
            f"<td style='padding:4px 10px;border:1px solid #ccc'>{html.escape(str(row[2] or ''))}</td></tr>"
            for row in pending[:200])
        pending_block = (
            "<p><strong>Tài khoản đang chờ kích hoạt:</strong></p>"
            "<table style='border-collapse:collapse'>"
            "<tr><th style='padding:4px 10px;border:1px solid #ccc'>Người dùng</th>"
            "<th style='padding:4px 10px;border:1px solid #ccc'>Email</th></tr>"
            f"{pending_rows}</table>")
    else:
        pending_block = "<p>Không có tài khoản nào đang chờ kích hoạt.</p>"

    generated = datetime.now().strftime("%d/%m/%Y %H:%M")
    return f"""
    <html>
        <body style="font-family: Arial, sans-serif; color: #333;">
            <h2 style="color: #007BFF;">Thống kê tài khoản - {html.escape(APP_NAME_SYSTEM)}</h2>
            <p>Thời điểm lập: <strong>{generated}</strong></p>
            <ul>
                <li>Tổng số tài khoản: <strong>{total}</strong></li>
                <li>Đã kích hoạt: <strong>{total - len(pending)}</strong></li>
                <li>Chờ kích hoạt: <strong>{len(pending)}</strong></li>
            </ul>
            <p><strong>Theo quyền hạn:</strong></p>
            <ul>{role_items}</ul>
            {pending_block}
            <p>Đây là mail tự động, vui lòng không phản hồi mail này!</p>
        </body>
    </html>
    """


def send_account_report(ctx: TaskRunContext) -> str:
    """Gửi email thống kê tài khoản (tổng số, đã/chờ kích hoạt) cho người nhận chỉ định."""
    # Nạp trễ: chỉ cần tới mô-đun email khi tác vụ này thật sự chạy
    from services.email_service import InternalEmailSender  # pylint: disable=import-outside-toplevel

    recipient = ctx.param("to_email")
    if not recipient:
        raise ValueError("Chưa nhập email người nhận")

    # Chưa cấu hình gửi mail thì dừng trước khi truy vấn CSDL; lý do hiện ngay ở trang "Lập lịch"
    sender = InternalEmailSender()
    problem = sender.configuration_problem()
    if problem:
        raise RuntimeError(problem)

    result = _require_database(ctx).get_information_all_user()
    if not result.get("success"):
        raise RuntimeError(result.get("message") or "Không lấy được danh sách tài khoản")
    rows = result.get("data") or []

    subject = f"Thống kê tài khoản {APP_NAME_SYSTEM} ngày {datetime.now().strftime('%d/%m/%Y')}"
    # deliver() chạy ngay trong luồng của tác vụ và trả về lý do cụ thể khi thất bại
    outcome = sender.deliver(recipient, subject, _account_report_html(rows), sender.signature_email)
    if not outcome:
        raise RuntimeError(f"Không gửi được email tới {recipient}: {outcome.error}")
    return f"Đã gửi thống kê {len(rows)} tài khoản tới {recipient}"


# ---------------------------------------------------------------------------
# Danh sách tác vụ có sẵn
# ---------------------------------------------------------------------------

def builtin_task_definitions() -> List[TaskDefinition]:
    """Danh sách tác vụ tự động có sẵn (thứ tự ở đây là thứ tự hiển thị trên giao diện)."""
    return [
        TaskDefinition(
            key="auth.session_cleanup",
            title="Dọn phiên đăng nhập hết hạn",
            description=("Xóa các phiên đăng nhập đã hết hạn hoặc bị thu hồi quá 30 ngày trong cơ sở "
                         "dữ liệu để bảng AuthSessions không phình to theo thời gian."),
            handler=cleanup_expired_sessions,
            default_schedule=ScheduleSpec(kind="daily", time=SCHEDULE["SESSION_CLEANUP_TIME"]),
            default_enabled=bool(SCHEDULE["SESSION_CLEANUP_ENABLED"]),
            max_retries=1,
            retry_delay_seconds=600,
            jitter_seconds=300,     # Nhiều máy không cùng chạy vào đúng một giây
        ),
        TaskDefinition(
            key="system.log_cleanup",
            title="Dọn nhật ký (log) cũ",
            description="Xóa các thư mục log của ứng dụng cũ hơn số ngày chỉ định để giải phóng ổ đĩa.",
            handler=cleanup_old_logs,
            default_schedule=ScheduleSpec(kind="daily", time=SCHEDULE["LOG_CLEANUP_TIME"]),
            default_enabled=bool(SCHEDULE["LOG_CLEANUP_ENABLED"]),
            parameters=(
                TaskParameter("days", "Số ngày lưu log", default="15", placeholder="Ví dụ: 15",
                              required=True, validator=_validate_positive_days),
            ),
        ),
        TaskDefinition(
            key="system.update_check",
            title="Kiểm tra cập nhật phần mềm",
            description=("Hỏi máy chủ cập nhật xem đã có phiên bản mới chưa. Hữu ích khi ứng dụng "
                         "chạy nhiều ngày liền dưới khay hệ thống."),
            handler=check_for_update,
            default_schedule=ScheduleSpec(kind="daily", time=SCHEDULE["UPDATE_CHECK_TIME"]),
            default_enabled=bool(SCHEDULE["UPDATE_CHECK_ENABLED"]),
            run_on_ui=True,         # Cần mở hộp thoại hỏi người dùng -> chạy trên luồng giao diện
            catch_up=False,         # Lúc đăng nhập đã kiểm tra rồi, không cần chạy bù
        ),
        TaskDefinition(
            key="report.account_summary_email",
            title="Gửi email thống kê tài khoản",
            description=("Gửi cho quản trị viên email tổng hợp: tổng số tài khoản, số đã kích hoạt, "
                         "danh sách tài khoản đang chờ kích hoạt."),
            handler=send_account_report,
            default_schedule=ScheduleSpec(kind="daily", time=SCHEDULE["ACCOUNT_REPORT_TIME"]),
            default_enabled=False,  # Cần nhập người nhận trước khi bật
            parameters=(
                TaskParameter("to_email", "Email người nhận (nhiều địa chỉ cách nhau bằng dấu ;)",
                              placeholder="admin@congty.com; it@congty.com",
                              required=True, validator=_validate_email),
            ),
            max_retries=2,
            retry_delay_seconds=600,
        ),
        TaskDefinition(
            key="system.database_health",
            title="Kiểm tra kết nối cơ sở dữ liệu",
            description=("Định kỳ thử kết nối tới cơ sở dữ liệu của ứng dụng. Kết quả lỗi hiện ngay "
                         "trong bảng và được ghi vào tệp log."),
            handler=check_database_health,
            default_schedule=ScheduleSpec(
                kind="interval",
                interval_minutes=int(SCHEDULE["DATABASE_HEALTH_INTERVAL_MINUTES"])),
            default_enabled=False,
            catch_up=False,
        ),
    ]


def register_builtin_tasks(manager) -> None:
    """Đăng ký toàn bộ tác vụ có sẵn với ScheduledTaskManager."""
    for definition in builtin_task_definitions():
        try:
            manager.register(definition)
        except Exception:  # pylint: disable=broad-except
            logger.exception("Không đăng ký được tác vụ tự động '%s'", definition.key)
