# Tác vụ dựng sẵn và đăng nhập Google/Facebook

Tài liệu này gồm hai nhóm tệp. Nhóm thứ nhất nằm trong `src/schedule_work/`: danh sách các tác vụ tự động dựng sẵn
(dọn phiên hết hạn, dọn log, kiểm tra cập nhật...) và lớp giữ lại cách gọi cũ `Schedule_Auto`; cả hai chạy trên bộ lập
lịch đã giải thích ở [`15a_lap_lich.md`](15a_lap_lich.md). Nhóm thứ hai nằm trong `src/auth/`: hai dịch vụ đăng nhập
qua Google và Facebook theo chuẩn OAuth. Điểm chung của cả bốn tệp là mã chạy ở luồng nền, không được chạm vào giao
diện, và trả kết quả về qua giá trị trả về hoặc hàm gọi lại.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/schedule_work/builtin_tasks.py`](../../src/schedule_work/builtin_tasks.py) | 252 | Năm tác vụ tự động dựng sẵn và hàm đăng ký chúng |
| [`src/schedule_work/schedule_work.py`](../../src/schedule_work/schedule_work.py) | 245 | Lớp tương thích `Schedule_Auto` và bộ lập lịch dùng chung của tiến trình |
| [`src/auth/google_auth.py`](../../src/auth/google_auth.py) | 170 | Đăng nhập Google (OAuth cho ứng dụng desktop) trong luồng nền |
| [`src/auth/facebook_auth.py`](../../src/auth/facebook_auth.py) | 184 | Đăng nhập Facebook (OAuth) trong luồng nền, tự dựng máy chủ nhận phản hồi |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

---

## `src/schedule_work/builtin_tasks.py`

**Vai trò.** Tệp khai báo năm tác vụ tự động có sẵn của phần mềm: mỗi tác vụ gồm một hàm thực hiện (nhận `ctx`) và
một `TaskDefinition` mô tả tên, lịch mặc định, tham số. `App._register_scheduled_jobs()` trong `src/main.py` gọi
`register_builtin_tasks(self.task_manager)` một lần lúc khởi động; từ đó các tác vụ hiện ở trang "Lập lịch". Tệp dựa
vào các lớp của `src/schedule_work/tasks.py`, giờ mặc định trong `SCHEDULE` (`src/utils/constants.py`), các hàm của
`MyDatabase` (`src/services/database_service.py`), `delete_old_logs()` (`src/logger/logger.py`) và mô-đun gửi thư
`services.email_service`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, `_EMAIL_PATTERN` | 1–23 | Hướng dẫn thêm tác vụ; mẫu kiểm tra địa chỉ email |
| `_validate_email()` | 30–38 | Kiểm tra ô "Email người nhận" |
| `_validate_positive_days()` | 41–48 | Kiểm tra ô "Số ngày lưu log" |
| `_require_database()` | 51–55 | Lấy dịch vụ CSDL, thiếu thì báo lỗi rõ ràng |
| `cleanup_expired_sessions()` | 62–67 | Tác vụ dọn phiên đăng nhập hết hạn |
| `cleanup_old_logs()` | 70–77 | Tác vụ dọn thư mục log cũ |
| `check_for_update()` | 80–90 | Tác vụ kiểm tra cập nhật phần mềm |
| `check_database_health()` | 93–97 | Tác vụ kiểm tra kết nối CSDL |
| `_account_report_html()` | 100–142 | Dựng nội dung HTML của email thống kê |
| `send_account_report()` | 145–170 | Tác vụ gửi email thống kê tài khoản |
| `builtin_task_definitions()` | 177–243 | Danh sách năm `TaskDefinition` |
| `register_builtin_tasks()` | 246–252 | Đăng ký cả danh sách với `ScheduledTaskManager` |

**Năm tác vụ dựng sẵn**

| `key` | Lịch mặc định | Bật sẵn | Đặc điểm |
|---|---|---|---|
| `auth.session_cleanup` | hằng ngày 02:00 | Không | thử lại 1 lần sau 10 phút; lệch ngẫu nhiên tới 5 phút |
| `system.log_cleanup` | hằng ngày 00:30 | Có | tham số `days` (mặc định 15) |
| `system.update_check` | hằng ngày 08:00 | Không | chạy trên luồng giao diện; không chạy bù |
| `report.account_summary_email` | hằng ngày 07:30 | Không | tham số `to_email`; thử lại 2 lần, mỗi lần cách 10 phút |
| `system.database_health` | mỗi 30 phút | Không | không chạy bù |

### Dòng 1–23 — Docstring, import và mẫu kiểm tra email

```python
# ◄ Docstring của mô-đun: nhắc hai quy ước của hàm tác vụ (chạy ở luồng nền; ném ngoại lệ = thất bại).
"""
Các tác vụ tự động có sẵn của ứng dụng. Mỗi tác vụ xuất hiện ở trang "Lập lịch" để Admin
bật/tắt, đổi giờ chạy, nhập tham số và chạy thử.

THÊM TÁC VỤ MỚI: viết một hàm nhận `ctx` (TaskRunContext) rồi thêm một TaskDefinition vào danh sách
trong hàm builtin_task_definitions() bên dưới - hoặc gọi `app_context.task_manager.register(...)`
ở nơi khác (ví dụ trong một trang giao diện). Xem hướng dẫn ở đầu tệp schedule_work/tasks.py.

Lưu ý: hàm tác vụ chạy trong LUỒNG NỀN (trừ khi run_on_ui=True) -> không chạm vào widget.
Muốn báo thất bại thì ném ngoại lệ; chuỗi trả về là dòng kết quả hiển thị trên giao diện.
"""
import html                                     # ◄ `html.escape()`: vô hiệu hóa ký tự đặc biệt trước khi chèn vào email HTML
import logging
import re                                       # ◄ biểu thức chính quy, dùng để kiểm tra dạng địa chỉ email
from datetime import datetime
from typing import List, Optional

from schedule_work.tasks import ScheduleSpec, TaskDefinition, TaskParameter, TaskRunContext
from utils.constants import APP_NAME_SYSTEM, SCHEDULE   # ◄ tên phần mềm và bảng giờ mặc định của các tác vụ

logger = logging.getLogger(__name__)

# ◄ Dạng tối thiểu của một địa chỉ email: "một-đoạn @ một-đoạn . một-đoạn", mỗi đoạn không chứa khoảng trắng hay ký tự @.
_EMAIL_PATTERN = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
```

`re.compile()` biên dịch mẫu một lần lúc nạp mô-đun để các lần kiểm tra sau chạy nhanh. Mẫu này chỉ kiểm tra hình
dạng, không bảo đảm hộp thư có thật; mục đích là bắt lỗi gõ nhầm ngay ở trang "Lập lịch".

### Dòng 26–55 — Hàm kiểm tra tham số và `_require_database()`

```python
# ---------------------------------------------------------------------------
# Hàm kiểm tra tham số
# ---------------------------------------------------------------------------

# ◄ Quy ước của hàm kiểm tra (trường `validator` của TaskParameter): trả về câu báo lỗi, hoặc None nếu hợp lệ.
def _validate_email(value: str) -> Optional[str]:
    """Một hoặc nhiều địa chỉ email, ngăn cách bằng dấu ; hoặc dấu ,"""
    # ◄ Tách chuỗi theo dấu ; hoặc , rồi bỏ khoảng trắng và bỏ các phần rỗng: "a@x.vn; b@y.vn" → ["a@x.vn", "b@y.vn"].
    addresses = [item.strip() for item in re.split(r"[;,]", value) if item.strip()]
    if not addresses:
        return "chưa nhập địa chỉ email"
    for address in addresses:
        # ◄ `fullmatch`: CẢ chuỗi phải khớp mẫu. 254 ký tự là độ dài tối đa của một địa chỉ email theo chuẩn.
        if len(address) > 254 or not _EMAIL_PATTERN.fullmatch(address):
            return f"địa chỉ email không hợp lệ: {address}"
    return None


def _validate_positive_days(value: str) -> Optional[str]:
    try:
        days = int(value)
    except ValueError:
        return "phải là số nguyên"
    if not 1 <= days <= 3650:                   # ◄ từ 1 ngày tới khoảng 10 năm
        return "phải từ 1 đến 3650 ngày"
    return None


def _require_database(ctx: TaskRunContext):
    database = ctx.database                     # ◄ dịch vụ CSDL dùng chung, lấy từ AppContext
    if database is None:
        # ◄ Máy chưa cấu hình kết nối CSDL (hoặc tác vụ đang chạy thử độc lập): báo lỗi dễ hiểu thay vì lỗi "NoneType".
        raise RuntimeError("Chưa có kết nối cơ sở dữ liệu của ứng dụng")
    return database
```

Hai hàm kiểm tra được gắn vào `TaskParameter(validator=...)` ở cuối tệp; `ScheduledTaskManager._validate_params()` gọi
chúng mỗi khi người dùng bấm "Lưu thiết lập". `_require_database()` được ba tác vụ có dùng CSDL gọi ở dòng đầu tiên.
Thông điệp của `RuntimeError` sẽ hiện ở cột "Kết quả" dưới dạng `✗ Lỗi: Chưa có kết nối cơ sở dữ liệu của ứng dụng`.

### Dòng 58–77 — Tác vụ dọn phiên đăng nhập và dọn log

```python
# ---------------------------------------------------------------------------
# Các hàm thực hiện tác vụ
# ---------------------------------------------------------------------------

def cleanup_expired_sessions(ctx: TaskRunContext) -> str:
    """Xóa các phiên đăng nhập đã hết hạn/thu hồi quá lâu trong bảng AuthSessions."""
    result = _require_database(ctx).cleanup_expired_sessions()   # ◄ gọi hàm cùng tên của MyDatabase (một lệnh DELETE)
    if not result.get("success"):
        # ◄ Hàm CSDL không ném lỗi mà trả về dict có "success": False; đổi thành ngoại lệ để tác vụ được ghi là thất bại.
        raise RuntimeError(result.get("message") or "Không dọn được phiên đăng nhập hết hạn")
    return f"Đã xóa {len(result.get('data') or [])} phiên đăng nhập hết hạn"   # ◄ mỗi dòng của "data" là một phiên đã xóa


def cleanup_old_logs(ctx: TaskRunContext) -> str:
    """Xóa các thư mục log cũ hơn số ngày chỉ định."""
    # Nạp trễ để mô-đun này dùng được cả khi chưa cấu hình logger của ứng dụng (kiểm thử)
    from logger.logger import delete_old_logs  # pylint: disable=import-outside-toplevel

    days = int(ctx.param("days", "15") or "15") # ◄ tham số người dùng nhập luôn là chuỗi; để trống thì dùng 15
    removed = delete_old_logs(days)             # ◄ trả về danh sách thư mục đã xóa
    return f"Đã xóa {len(removed)} thư mục log cũ hơn {days} ngày"
```

`MyDatabase.cleanup_expired_sessions()` (`src/services/database_service.py`) chạy một lệnh `DELETE TOP (1000) ... OUTPUT
deleted.SessionId` trên bảng `dbo.AuthSessions`, xóa các phiên đã hết hạn hoặc bị thu hồi quá 30 ngày. Mỗi lượt chạy
xóa nhiều nhất 1.000 dòng; còn tồn thì lượt hôm sau xóa tiếp. Tài khoản SQL của phần mềm cần quyền `DELETE` trên bảng
này, đó là lý do tác vụ mặc định tắt (xem chú thích trong `SCHEDULE`).

`delete_old_logs()` (`src/logger/logger.py`) xóa các thư mục có tên dạng ngày `DD-MM-YY` cũ hơn số ngày chỉ định trong
thư mục log của phần mềm ở `%APPDATA%`. Lệnh `import` đặt trong hàm ("nạp trễ") để việc nạp `builtin_tasks.py`, ví dụ
trong bộ kiểm thử, không kéo theo mô-đun log của phần mềm.

Cần biết thêm: chính hệ thống log cũng tự gọi `delete_old_logs()` với mức cố định `LOG_EXPIRATION_DAYS = 15` mỗi khi
phần mềm khởi động và mỗi khi sang ngày mới (`DailyFolderFileHandler._cleanup()` trong `src/logger/logger.py`). Vì vậy
tham số "Số ngày lưu log" chỉ có tác dụng khi nhỏ hơn 15; nhập 30 hay 90 thì log vẫn bị xóa sau 15 ngày.

### Dòng 80–97 — Tác vụ kiểm tra cập nhật và kiểm tra kết nối CSDL

```python
def check_for_update(ctx: TaskRunContext) -> str:
    """
    Yêu cầu tải ngầm phiên bản mới ngay (chạy trên luồng giao diện). Bình thường phần mềm đã tự
    kiểm tra định kỳ; tác vụ này dùng khi Admin muốn đặt lịch riêng.
    """
    app = ctx.app                                           # ◄ cửa sổ chính (`main.App`), hoặc None khi chạy thử độc lập
    update_service = getattr(app, "update_service", None)
    if app is None or update_service is None or not update_service.enabled:
        return "Chưa cấu hình cập nhật tự động (hoặc đang chạy mã nguồn) - bỏ qua"   # ◄ trả chuỗi = không coi là lỗi
    app.get_information_from_server()                       # ◄ hàm của `main.App`: giao việc tải bản mới cho một luồng nền
    return "Đã yêu cầu tải ngầm phiên bản mới (nếu có), bản mới được cài khi phần mềm thoát"


def check_database_health(ctx: TaskRunContext) -> str:
    """Kiểm tra ứng dụng còn kết nối được tới cơ sở dữ liệu hay không."""
    if not _require_database(ctx).check_connection():       # ◄ chạy thử `SELECT 1`; trả True/False, không ném lỗi
        raise ConnectionError("Không kết nối được tới cơ sở dữ liệu")
    return "Kết nối cơ sở dữ liệu hoạt động bình thường"
```

`check_for_update()` là tác vụ duy nhất khai báo `run_on_ui=True`: nó gọi thẳng một hàm của cửa sổ chính, mà hàm đó
đọc các thuộc tính của cửa sổ và dùng `self.ui.tasks`, nên phải chạy trên luồng giao diện. Hàm trở về gần như ngay vì
việc tải thật sự do `App.get_information_from_server()` giao cho luồng nền. Dòng kết quả "Đã yêu cầu..." chỉ nói rằng
yêu cầu đã được gửi; nếu lượt tải trước chưa xong thì `get_information_from_server()` lặng lẽ bỏ qua yêu cầu mới.

### Dòng 100–123 — `_account_report_html()` phần 1: tính số liệu và dựng bảng

```python
def _account_report_html(rows: List[tuple]) -> str:
    """Dựng nội dung email thống kê tài khoản từ dữ liệu get_information_all_user()."""
    # Cột: UserId, UserName, Email, IsActivate, ActivatedAt, Privilege, AuthVersion
    total = len(rows)
    pending = [row for row in rows if not row[3]]           # ◄ cột 3 là IsActivate: lọc các tài khoản CHƯA kích hoạt
    by_role = {}                                            # ◄ đếm số tài khoản theo quyền hạn (cột 5 là Privilege)
    for row in rows:
        by_role[row[5] or "(chưa có)"] = by_role.get(row[5] or "(chưa có)", 0) + 1

    # ◄ Mỗi quyền hạn thành một dòng <li>, xếp theo tên. `html.escape()` để dữ liệu từ CSDL không bị hiểu thành thẻ HTML.
    role_items = "".join(f"<li>{html.escape(str(role))}: <strong>{count}</strong></li>"
                         for role, count in sorted(by_role.items(), key=lambda item: str(item[0])))
    if pending:
        # ◄ Mỗi tài khoản chờ kích hoạt thành một dòng bảng gồm tên (cột 1) và email (cột 2); tối đa 200 dòng.
        pending_rows = "".join(
            f"<tr><td style='padding:4px 10px;border:1px solid #ccc'>{html.escape(str(row[1] or ''))}</td>"
            f"<td style='padding:4px 10px;border:1px solid #ccc'>{html.escape(str(row[2] or ''))}</td></tr>"
            for row in pending[:200])
        # ◄ Các chuỗi đặt cạnh nhau trong ngoặc được Python tự nối thành một chuỗi.
        pending_block = (
            "<p><strong>Tài khoản đang chờ kích hoạt:</strong></p>"
            "<table style='border-collapse:collapse'>"
            "<tr><th style='padding:4px 10px;border:1px solid #ccc'>Người dùng</th>"
            "<th style='padding:4px 10px;border:1px solid #ccc'>Email</th></tr>"
            f"{pending_rows}</table>")
    else:
        pending_block = "<p>Không có tài khoản nào đang chờ kích hoạt.</p>"
```

Tên người dùng và email là dữ liệu do người dùng tự nhập lúc đăng ký. Nếu chèn thẳng vào HTML, một cái tên chứa
`<script>` hay thẻ lạ sẽ làm hỏng (hoặc bị lợi dụng trong) email gửi cho quản trị viên; `html.escape()` đổi `<`, `>`,
`&` thành dạng vô hại. Kiểu dáng viết thẳng trong thuộc tính `style` vì nhiều trình đọc thư bỏ qua CSS khai báo riêng.
Giới hạn 200 dòng giữ cho email không quá dài; tổng số tài khoản chờ vẫn đúng vì được đếm từ toàn bộ danh sách.

### Dòng 125–142 — `_account_report_html()` phần 2: khung HTML của email

```python
    generated = datetime.now().strftime("%d/%m/%Y %H:%M")   # ◄ thời điểm lập báo cáo, ví dụ "25/12/2026 07:30"
    # ◄ f-string nhiều dòng: các phần trong {...} được thay bằng giá trị; phần còn lại giữ nguyên, gồm cả thẻ HTML.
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
```

### Dòng 145–170 — `send_account_report()`: tác vụ gửi email thống kê

```python
def send_account_report(ctx: TaskRunContext) -> str:
    """Gửi email thống kê tài khoản (tổng số, đã/chờ kích hoạt) cho người nhận chỉ định."""
    # Nạp trễ: chỉ cần tới mô-đun email khi tác vụ này thật sự chạy
    from services.email_service import InternalEmailSender  # pylint: disable=import-outside-toplevel

    recipient = ctx.param("to_email")                       # ◄ ô "Email người nhận" ở trang "Lập lịch"
    if not recipient:
        raise ValueError("Chưa nhập email người nhận")      # ◄ xảy ra khi bấm "Chạy ngay" lúc tác vụ tắt và ô còn trống

    # Chưa cấu hình gửi mail thì dừng trước khi truy vấn CSDL; lý do hiện ngay ở trang "Lập lịch"
    sender = InternalEmailSender()
    problem = sender.configuration_problem()                # ◄ câu mô tả điều còn thiếu trong cấu hình gửi thư, rỗng nếu đã đủ
    if problem:
        raise RuntimeError(problem)

    result = _require_database(ctx).get_information_all_user()   # ◄ lấy TOÀN BỘ tài khoản (hàm CSDL tự đọc từng trang 200 dòng)
    if not result.get("success"):
        raise RuntimeError(result.get("message") or "Không lấy được danh sách tài khoản")
    rows = result.get("data") or []                         # ◄ mỗi dòng là một bộ 7 cột, xem chú thích "Cột:" ở hàm trên

    # ◄ Tiêu đề thư có ngày lập, ví dụ "Thống kê tài khoản <tên phần mềm> ngày 25/12/2026".
    subject = f"Thống kê tài khoản {APP_NAME_SYSTEM} ngày {datetime.now().strftime('%d/%m/%Y')}"
    # deliver() chạy ngay trong luồng của tác vụ và trả về lý do cụ thể khi thất bại
    outcome = sender.deliver(recipient, subject, _account_report_html(rows), sender.signature_email)
    if not outcome:                                         # ◄ kết quả được coi là "sai" khi gửi không thành
        raise RuntimeError(f"Không gửi được email tới {recipient}: {outcome.error}")
    return f"Đã gửi thống kê {len(rows)} tài khoản tới {recipient}"
```

Thứ tự kiểm tra đi từ rẻ tới đắt: có người nhận chưa → cấu hình gửi thư đủ chưa → mới truy vấn CSDL → mới gửi. Mọi
thất bại đều thành ngoại lệ, nên `JobScheduler` ghi nhận lượt lỗi và tự thử lại (tác vụ này khai báo `max_retries=2`,
cách nhau 10 phút), còn thông điệp hiện ở cột "Kết quả".

Chuỗi `recipient` được chuyển nguyên cho `deliver()`, kể cả khi người dùng nhập nhiều địa chỉ cách nhau bằng dấu `;`;
việc tách từng địa chỉ thuộc về mô-đun gửi thư. Tác vụ chạy ở luồng nền nên việc gửi (có thể mất vài giây) không làm
đơ giao diện.

### Dòng 173–203 — `builtin_task_definitions()` phần 1: dọn phiên đăng nhập và dọn log

```python
# ---------------------------------------------------------------------------
# Danh sách tác vụ có sẵn
# ---------------------------------------------------------------------------

def builtin_task_definitions() -> List[TaskDefinition]:
    """Danh sách tác vụ tự động có sẵn (thứ tự ở đây là thứ tự hiển thị trên giao diện)."""
    return [
        TaskDefinition(
            key="auth.session_cleanup",                 # ◄ định danh CỐ ĐỊNH: là khóa lưu thiết lập và trạng thái, đừng đổi
            title="Dọn phiên đăng nhập hết hạn",        # ◄ tên hiện trong bảng của trang "Lập lịch"
            # ◄ Mô tả hiện ở khung chi tiết khi chọn tác vụ. Hai chuỗi đặt liền nhau trong ngoặc được nối làm một.
            description=("Xóa các phiên đăng nhập đã hết hạn hoặc bị thu hồi quá 30 ngày trong cơ sở "
                         "dữ liệu để bảng AuthSessions không phình to theo thời gian."),
            handler=cleanup_expired_sessions,           # ◄ hàm thực hiện: truyền TÊN hàm, chưa gọi
            # ◄ Lịch mặc định: hằng ngày lúc 02:00 (lấy từ `SCHEDULE`); mặc định tắt vì tác vụ xóa dữ liệu trên CSDL dùng chung.
            default_schedule=ScheduleSpec(kind="daily", time=SCHEDULE["SESSION_CLEANUP_TIME"]),
            default_enabled=bool(SCHEDULE["SESSION_CLEANUP_ENABLED"]),
            max_retries=1,                              # ◄ thất bại thì tự thử lại 1 lần...
            retry_delay_seconds=600,                    # ◄ ...sau 600 giây (10 phút)
            # ◄ Giờ chạy thật = giờ hẹn + một khoảng ngẫu nhiên từ 0 tới 300 giây.
            jitter_seconds=300,     # Nhiều máy không cùng chạy vào đúng một giây
        ),
        TaskDefinition(
            key="system.log_cleanup",
            title="Dọn nhật ký (log) cũ",
            description="Xóa các thư mục log của ứng dụng cũ hơn số ngày chỉ định để giải phóng ổ đĩa.",
            handler=cleanup_old_logs,
            # ◄ Hằng ngày lúc 00:30, mặc định BẬT: đây là tác vụ duy nhất tự chạy khi Admin chưa thiết lập gì.
            default_schedule=ScheduleSpec(kind="daily", time=SCHEDULE["LOG_CLEANUP_TIME"]),
            default_enabled=bool(SCHEDULE["LOG_CLEANUP_ENABLED"]),
            parameters=(                                # ◄ bộ (tuple) các ô nhập hiện ra khi chọn tác vụ này
                # ◄ Khóa "days", nhãn "Số ngày lưu log", mặc định "15", bắt buộc nhập, kiểm tra bằng `_validate_positive_days`.
                TaskParameter("days", "Số ngày lưu log", default="15", placeholder="Ví dụ: 15",
                              required=True, validator=_validate_positive_days),
            ),                                          # ◄ dấu phẩy sau phần tử duy nhất ở dòng trên là bắt buộc để tạo tuple
        ),
```

Hàm trả về một danh sách MỚI mỗi lần gọi; `TaskDefinition` là dataclass bất biến (`frozen=True`) nên các định nghĩa
không thể bị sửa sau khi tạo. Các trường không ghi ra dùng giá trị mặc định khai báo trong `src/schedule_work/tasks.py`:
`run_on_ui=False` (chạy ở luồng nền), `catch_up=True` (lỡ lịch thì chạy bù), `max_retries=0`.

Với `auth.session_cleanup`, độ lệch ngẫu nhiên có ý nghĩa khi hàng chục máy cùng cài phần mềm và cùng hẹn 02:00: không
có nó, tất cả sẽ gửi lệnh `DELETE` tới SQL Server trong cùng một giây. Cách cộng độ lệch nằm ở
`JobScheduler._with_jitter()` (xem `15a_lap_lich.md`).

### Dòng 204–230 — `builtin_task_definitions()` phần 2: kiểm tra cập nhật và email thống kê

```python
        TaskDefinition(
            key="system.update_check",
            title="Kiểm tra cập nhật phần mềm",
            description=("Hỏi máy chủ cập nhật xem đã có phiên bản mới chưa. Hữu ích khi ứng dụng "
                         "chạy nhiều ngày liền dưới khay hệ thống."),
            handler=check_for_update,
            # ◄ Hằng ngày lúc 08:00, mặc định tắt vì phần mềm vốn đã tự tải ngầm bản mới theo chu kỳ riêng.
            default_schedule=ScheduleSpec(kind="daily", time=SCHEDULE["UPDATE_CHECK_TIME"]),
            default_enabled=bool(SCHEDULE["UPDATE_CHECK_ENABLED"]),
            # ◄ Bộ lập lịch không tạo luồng riêng mà gửi hàm vào hàng đợi của luồng giao diện (qua `ui_post`).
            run_on_ui=True,         # Cần mở hộp thoại hỏi người dùng -> chạy trên luồng giao diện
            # ◄ Lỡ giờ (máy ngủ, phần mềm đóng) thì bỏ hẳn lượt đó, không chạy bù.
            catch_up=False,         # Lúc đăng nhập đã kiểm tra rồi, không cần chạy bù
        ),
        TaskDefinition(
            key="report.account_summary_email",
            title="Gửi email thống kê tài khoản",
            description=("Gửi cho quản trị viên email tổng hợp: tổng số tài khoản, số đã kích hoạt, "
                         "danh sách tài khoản đang chờ kích hoạt."),
            handler=send_account_report,
            # ◄ Hằng ngày lúc 07:30. Tác vụ này không đọc trạng thái bật/tắt từ `SCHEDULE` mà luôn mặc định tắt.
            default_schedule=ScheduleSpec(kind="daily", time=SCHEDULE["ACCOUNT_REPORT_TIME"]),
            default_enabled=False,  # Cần nhập người nhận trước khi bật
            parameters=(
                # ◄ Ô bắt buộc: khi BẬT tác vụ mà ô này trống, trình quản lý từ chối lưu và báo "Cần nhập ... trước khi bật tác vụ".
                TaskParameter("to_email", "Email người nhận (nhiều địa chỉ cách nhau bằng dấu ;)",
                              placeholder="admin@congty.com; it@congty.com",   # ◄ chữ mờ gợi ý trong ô nhập, không phải giá trị mặc định
                              required=True, validator=_validate_email),
            ),
            max_retries=2,                              # ◄ gửi thư hay lỗi tạm thời (mất mạng, máy chủ thư bận): thử lại tối đa 2 lần
            retry_delay_seconds=600,                    # ◄ mỗi lần cách nhau 10 phút
        ),
```

Hai chú thích gốc của `system.update_check` phản ánh thiết kế cũ. Hiện nay `check_for_update()` không tự mở hộp thoại
nào: nó gọi `App.get_information_from_server()`, hàm này giao việc tải cho luồng nền rồi trở về ngay. Tuy vậy
`run_on_ui=True` vẫn đúng, vì hàm đó đọc và ghi các thuộc tính của cửa sổ chính (`_closing`, `_update_task`...) vốn chỉ
được dùng trên luồng giao diện. Về `catch_up=False`: phần mềm tự kiểm tra bản mới ít lâu sau khi mở và lặp lại định kỳ
(`App._periodic_update_check()` trong `src/main.py`), nên chạy bù lượt đã lỡ là thừa.

Với tác vụ gửi email, `required=True` chỉ được kiểm tra khi người dùng lưu thiết lập ở trạng thái bật
(`ScheduledTaskManager._validate_params()`). Lúc đăng ký thì không kiểm tra, vì vậy tác vụ có tham số bắt buộc mà
không có giá trị mặc định phải để `default_enabled=False`.

### Dòng 231–243 — `builtin_task_definitions()` phần 3: kiểm tra kết nối CSDL

```python
        TaskDefinition(
            key="system.database_health",
            title="Kiểm tra kết nối cơ sở dữ liệu",
            description=("Định kỳ thử kết nối tới cơ sở dữ liệu của ứng dụng. Kết quả lỗi hiện ngay "
                         "trong bảng và được ghi vào tệp log."),
            handler=check_database_health,
            default_schedule=ScheduleSpec(              # ◄ kiểu "interval": lặp theo chu kỳ, không theo giờ trong ngày
                kind="interval",
                interval_minutes=int(SCHEDULE["DATABASE_HEALTH_INTERVAL_MINUTES"])),   # ◄ mặc định 30 phút
            default_enabled=False,
            catch_up=False,                             # ◄ lỡ một lượt kiểm tra thì bỏ; lượt kế tiếp sẽ kiểm tra lại
        ),
    ]
```

Khi tác vụ này bật và CSDL mất kết nối, mỗi lượt chạy ném `ConnectionError`. Bộ lập lịch ghi lỗi vào log, cột "Kết
quả" hiện `✗ Lỗi: Không kết nối được tới cơ sở dữ liệu`, và `App._on_scheduler_event()` trong `src/main.py` thêm một
thông báo mức lỗi vào chuông ở thanh trên cùng. Tác vụ không tự sửa kết nối; nó chỉ là "đèn báo".

### Dòng 246–252 — `register_builtin_tasks()`: đăng ký cả danh sách

```python
def register_builtin_tasks(manager) -> None:
    """Đăng ký toàn bộ tác vụ có sẵn với ScheduledTaskManager."""
    for definition in builtin_task_definitions():
        try:
            manager.register(definition)                # ◄ ghi nhận định nghĩa rồi đưa tác vụ vào bộ lập lịch theo thiết lập đã lưu
        except Exception:  # pylint: disable=broad-except
            # ◄ Một tác vụ khai báo sai (ví dụ giờ mặc định "25:00") chỉ bị bỏ qua kèm dòng log; các tác vụ khác vẫn được đăng ký.
            logger.exception("Không đăng ký được tác vụ tự động '%s'", definition.key)
```

`manager.register()` (`src/schedule_work/tasks.py`) kiểm tra `key` và `handler`, kiểm tra lịch mặc định, rồi gọi
`JobScheduler.add_job()` với mã công việc (`job_id`) là `task.<key>`. Tác vụ đang tắt vẫn được thêm vào bộ lập lịch
ở trạng thái `enabled=False`; nhờ vậy nút "Chạy ngay" dùng được cả với tác vụ chưa bật. `try/except` đặt TRONG vòng
lặp để lỗi của một tác vụ không làm mất các tác vụ đứng sau. Riêng lỗi phát sinh ngay lúc dựng danh sách (ví dụ
`int(...)` ở dòng 239 gặp giá trị không phải số) nằm ngoài `try`, sẽ lan lên `App.__init__()` và làm phần mềm không
khởi động được.

**Tóm tắt luồng chạy**

- Khởi động: `App.__init__()` trong `src/main.py` gọi `_register_scheduled_jobs()` → `register_builtin_tasks()` →
  `manager.register()` cho từng tác vụ trong năm tác vụ, sau đó mới gọi `self.scheduler.start()`.
- Tới giờ: luồng lập lịch tạo một luồng `job-task.<key>` (riêng `system.update_check` thì gửi về luồng giao diện).
  Hàm bọc trong `tasks.py` dựng `TaskRunContext` với tham số người dùng đã lưu rồi gọi hàm thực hiện ở tệp này.
- Hàm trả về chuỗi → cột "Kết quả" hiện `✓ <chuỗi>`. Hàm ném ngoại lệ → hiện `✗ Lỗi: <thông điệp>`, ghi log kèm
  dấu vết lỗi, chuông thông báo có thêm một dòng, và bộ lập lịch tự thử lại nếu tác vụ khai báo `max_retries`.
- Người dùng bấm "Lưu thiết lập": `ScheduledTaskManager.update()` gọi `_validate_email()` hoặc
  `_validate_positive_days()`; sai thì hiện câu báo lỗi của hàm kiểm tra và không lưu.
- Người dùng bấm "Chạy ngay": cùng hàm thực hiện đó được chạy ngay, kể cả khi tác vụ đang tắt.

**Lưu ý khi sửa tệp này**

- Không đổi `key` của tác vụ đã phát hành. `key` là khóa trong `scheduled_tasks.json` và `scheduler_state.json`; đổi
  `key` thì thiết lập của người dùng và mốc chạy bù của tác vụ đó coi như mất.
- Hàm thực hiện chạy ở luồng nền: không chạm vào widget. Cần thao tác giao diện thì đặt `run_on_ui=True` và giữ hàm
  thật ngắn, vì trong lúc nó chạy giao diện đứng yên.
- Một tác vụ có thể chạy nhiều hơn một lần cho cùng một lịch (chạy bù, thử lại sau lỗi, "Chạy ngay"). Hãy viết hàm sao
  cho chạy lặp không gây hại; với tác vụ gửi thư, cần chấp nhận khả năng người nhận có hai thư.
- Tác vụ có tham số bắt buộc phải để `default_enabled=False` và tự kiểm tra tham số ở đầu hàm, như
  `send_account_report()` đã làm.

---

## `src/schedule_work/schedule_work.py`

**Vai trò.** Tệp giữ lại lớp `Schedule_Auto` với đúng cách gọi của phiên bản cũ, nhưng bên trong chuyển mọi việc cho
`JobScheduler` (`src/schedule_work/scheduler.py`). Tệp còn giữ "bộ lập lịch dùng chung của tiến trình": `src/main.py`
gọi `set_default_scheduler(self.scheduler)` ngay sau khi tạo bộ lập lịch của phần mềm, để mã viết theo kiểu cũ cũng
dùng chung một luồng lập lịch. Hiện không tệp nào trong `src` dùng `Schedule_Auto`; lớp này chỉ còn được gọi trong
`tests/test_scheduler.py` và trong khối chạy thử ở cuối tệp.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–15 | Lý do tệp tồn tại, cách dùng nên theo cho mã mới |
| Import, xuất lại, `__all__` | 16–43 | Đưa các lớp của `scheduler.py` ra cho nơi khác import từ tệp này |
| `_default_lock`, `_default_scheduler` | 45–46 | Biến toàn cục giữ bộ lập lịch dùng chung và khóa bảo vệ nó |
| `get_default_scheduler()` | 49–58 | Lấy bộ lập lịch dùng chung, chưa có thì tạo |
| `set_default_scheduler()` | 61–65 | Chỉ định bộ lập lịch dùng chung |
| `ScheduledTask` | 68–121 | Một lịch kiểu cũ; đóng vai cả "lịch" lẫn "luồng" của cách gọi cũ |
| `Schedule_Auto` | 124–217 | Các hàm kiểu cũ: `schedule_daily`, `start_schedule`, `stop_schedule`, `restart_schedule`... |
| `ScheduleAuto` | 220–221 | Tên khác của cùng lớp, đặt theo chuẩn PEP 8 |
| Khối `__main__` | 224–245 | Ví dụ chạy thử |

### Dòng 1–15 — Docstring của mô-đun

```python
# ◄ Docstring: nêu lý do tệp còn tồn tại (giữ cách gọi cũ) và cách dùng nên theo cho mã mới.
"""
Lập lịch tự động thực hiện công việc theo thời gian cho trước.

Tệp này giữ lại lớp `Schedule_Auto` với đúng cách gọi cũ để mã đã viết không phải sửa,
nhưng bên trong đã chuyển sang bộ lập lịch mới `schedule_work.scheduler.JobScheduler`
(một luồng duy nhất, không chết luồng khi công việc lỗi, có chạy bù khi máy ngủ...).

Mã mới nên dùng trực tiếp JobScheduler:

    from schedule_work.schedule_work import get_default_scheduler

    scheduler = get_default_scheduler()          # Trong ứng dụng: app_context.scheduler
    scheduler.add_daily_job(send_mail, "07:30", job_id="mail.daily")
    scheduler.add_monthly_job(send_report, 31, 17, 0, job_id="report.monthly")
"""
```

Ví dụ trong docstring chỉ chạy đúng khi bộ lập lịch đã được khởi động. Trong phần mềm, `get_default_scheduler()` trả
về bộ lập lịch của ứng dụng (đã `start()`); ngoài phần mềm phải tự gọi `scheduler.start()` như khối chạy thử cuối tệp.

### Dòng 16–46 — Import, xuất lại và biến dùng chung

```python
import calendar                                 # ◄ `calendar.monthrange()`: cho biết một tháng có bao nhiêu ngày
import logging
import threading
import time
import uuid                                     # ◄ sinh chuỗi ngẫu nhiên, dùng làm mã công việc
from typing import Callable, Optional

# ◄ Nhập các lớp của bộ lập lịch mới. Phần lớn không dùng trong tệp này; chúng được "xuất lại" để nơi khác import từ đây.
# ◄ `# noqa: F401` bảo công cụ soát mã đừng cảnh báo "import mà không dùng".
from schedule_work.scheduler import (  # noqa: F401  (xuất lại để nơi khác import cho tiện)
    DailyTrigger,
    IntervalTrigger,
    Job,
    JobEvent,
    JobScheduler,
    MonthlyTrigger,
    Trigger,
    WeeklyTrigger,
    parse_clock,
)

logger = logging.getLogger(__name__)

# Các tên được xuất ra từ mô-đun này (gồm cả những lớp xuất lại từ scheduler.py cho tiện import)
__all__ = [                                     # ◄ danh sách tên được lấy khi viết `from schedule_work.schedule_work import *`
    "DailyTrigger", "IntervalTrigger", "Job", "JobEvent", "JobScheduler", "MonthlyTrigger",
    "Trigger", "WeeklyTrigger", "parse_clock",
    "get_default_scheduler", "set_default_scheduler",
    "ScheduledTask", "Schedule_Auto", "ScheduleAuto",
]

_default_lock = threading.Lock()                # ◄ khóa bảo vệ biến toàn cục ngay dưới
_default_scheduler: Optional[JobScheduler] = None   # ◄ bộ lập lịch dùng chung của cả tiến trình; None = chưa có
```

### Dòng 49–65 — `get_default_scheduler()` và `set_default_scheduler()`

```python
def get_default_scheduler() -> JobScheduler:
    """
    Bộ lập lịch dùng chung của tiến trình (tạo ở lần gọi đầu tiên).
    Ứng dụng chính gắn bộ lập lịch của mình vào đây bằng set_default_scheduler().
    """
    # ◄ `global`: cho phép hàm GÁN lại biến cấp mô-đun; thiếu nó, phép gán bên dưới chỉ tạo một biến cục bộ.
    global _default_scheduler  # pylint: disable=global-statement
    with _default_lock:                         # ◄ hai luồng cùng gọi lần đầu cũng chỉ tạo ra MỘT bộ lập lịch
        if _default_scheduler is None:
            # ◄ Bộ dự phòng: không có tệp trạng thái, không có `ui_post`, và CHƯA khởi động luồng.
            _default_scheduler = JobScheduler(name="DefaultScheduler")
        return _default_scheduler


def set_default_scheduler(scheduler: Optional[JobScheduler]) -> None:
    """Chỉ định bộ lập lịch dùng chung (để mọi nơi cùng dùng MỘT luồng lập lịch)."""
    global _default_scheduler  # pylint: disable=global-statement
    with _default_lock:
        _default_scheduler = scheduler          # ◄ truyền None để "quên" bộ hiện tại; lần gọi `get_...` sau sẽ tạo bộ mới
```

Đây là mẫu "đối tượng dùng chung tạo trễ" có khóa. Trong phần mềm thật, nhánh tạo mới ở dòng 57 không chạy: `App`
trong `src/main.py` đã gọi `set_default_scheduler(self.scheduler)` từ lúc khởi tạo, nên mọi nơi gọi
`get_default_scheduler()` đều nhận bộ lập lịch của ứng dụng, tức là cùng luồng, cùng tệp trạng thái, và cùng được dừng
trong `App.destroy()`. Bộ dự phòng "DefaultScheduler" chỉ xuất hiện khi dùng tệp này độc lập (chạy thử, kiểm thử);
không ai gọi `shutdown()` cho nó, nhưng luồng của nó là luồng daemon nên tự kết thúc cùng tiến trình.

### Dòng 68–93 — `ScheduledTask`: khởi tạo và `activate()`

```python
class ScheduledTask:
    """
    Một lịch đã khai báo bằng Schedule_Auto.schedule_daily().
    Đóng cả hai vai trò "schedule_job" và "luồng kiểm tra lịch" của cách gọi cũ
    (có is_alive() và join() như threading.Thread).
    """

    # ◄ Hàm khởi tạo chỉ ghi nhớ thông tin; chưa đăng ký gì với bộ lập lịch (việc đó do `activate()` làm).
    def __init__(self, scheduler: JobScheduler, task: Callable[[], None], trigger: Trigger) -> None:
        self.scheduler = scheduler
        self.task = task                                    # ◄ công việc của người dùng: một hàm không tham số
        self.trigger = trigger                              # ◄ quy tắc tính giờ chạy (`DailyTrigger` hoặc `MonthlyTrigger`)
        self.job_id = f"legacy-{uuid.uuid4().hex[:10]}"     # ◄ mã ngẫu nhiên dạng "legacy-3f9a1c0b7e"; mỗi lịch một mã riêng
        self.stop_event: Optional[threading.Event] = None   # ◄ sự kiện dừng của cách gọi cũ, gắn vào ở `activate()`
        self._active = False                                # ◄ True từ `activate()` cho tới `cancel()`

    def activate(self, stop_event: Optional[threading.Event] = None) -> None:
        """Đưa lịch vào hoạt động."""
        self.stop_event = stop_event
        self.scheduler.add_job(
            # ◄ Đăng ký `self._run` chứ không phải `task`, để có chỗ kiểm tra `stop_event` trước mỗi lượt chạy.
            self._run, self.trigger, job_id=self.job_id,
            # ◄ Tên ghi trong log: tên hàm; đối tượng gọi được mà không có `__name__` (ví dụ `functools.partial`) thì ghi "task".
            name=getattr(self.task, "__name__", "task"),
            persist=False,      # Giống bản cũ: không ghi nhớ giữa các lần mở ứng dụng
            catch_up=True,      # Giống bản cũ: máy ngủ qua giờ hẹn thì chạy ngay khi thức dậy
        )
        self.scheduler.start()                              # ◄ bảo đảm luồng lập lịch đang chạy; đã chạy rồi thì không làm gì
        self._active = True
```

`persist=False` nghĩa là bộ lập lịch không ghi lần chạy của lịch này xuống `scheduler_state.json`. Hệ quả: lịch kiểu cũ
KHÔNG chạy bù cho khoảng thời gian phần mềm đóng; nó chỉ chạy bù khi phần mềm đang mở mà máy ngủ qua giờ hẹn (luồng
lập lịch thức dậy, thấy lượt đã trễ, và vì `catch_up=True` nên vẫn chạy). Mã công việc ngẫu nhiên cũng khiến việc ghi
nhớ vô nghĩa, vì lần mở phần mềm sau mã đã khác.

Gọi `activate()` lần thứ hai không tạo ra hai lịch: `add_job()` mặc định `replace_existing=True` nên công việc cùng mã
bị thay thế.

### Dòng 95–121 — `ScheduledTask`: chạy, gỡ, và hai hàm giả lập `Thread`

```python
    def _run(self) -> None:                                 # ◄ hàm bộ lập lịch gọi khi tới giờ, trong luồng `job-legacy-...`
        # Cách gọi cũ cho phép dừng bằng stop_event.set() mà không gọi stop_schedule()
        if self.stop_event is not None and self.stop_event.is_set():
            self.cancel()                                   # ◄ sự kiện dừng đã bật: lịch tự gỡ mình...
            return                                          # ◄ ...và bỏ lượt này
        self.task()                                         # ◄ ngoại lệ (nếu có) lan ra để bộ lập lịch ghi log và đánh dấu lỗi

    def cancel(self) -> None:
        """Gỡ lịch. Lượt đang chạy (nếu có) vẫn chạy nốt."""
        self._active = False
        self.scheduler.remove_job(self.job_id)              # ◄ gỡ khỏi bộ lập lịch; gọi lần hai chỉ trả False, không lỗi

    def is_alive(self) -> bool:
        """Lịch còn hoạt động hay không (tương thích threading.Thread.is_alive)."""
        if self.stop_event is not None and self.stop_event.is_set():
            return False                                    # ◄ đã bật sự kiện dừng thì coi như hết hoạt động, dù chưa kịp gỡ
        return self._active

    def join(self, timeout: Optional[float] = None) -> None:
        """Chờ lượt đang chạy (nếu có) kết thúc; không bao giờ treo vô hạn như bản cũ."""
        # ◄ `time.monotonic()`: đồng hồ chỉ tăng, không đổi khi chỉnh giờ máy. Không truyền `timeout` thì chờ tối đa 5 giây.
        deadline = time.monotonic() + (5.0 if timeout is None else max(0.0, timeout))
        job = self.scheduler.get_job(self.job_id)           # ◄ None nếu lịch đã bị gỡ khỏi bộ lập lịch
        while job is not None and job.is_running and time.monotonic() < deadline:
            time.sleep(0.05)                                # ◄ hỏi lại mỗi 50 mili giây

    def __repr__(self) -> str:                              # ◄ chuỗi hiện ra khi in đối tượng hoặc đưa vào log
        return f"<ScheduledTask {self.job_id}: {self.trigger.describe()}>"
```

Bản cũ dùng một luồng riêng cho mỗi lịch, nên mã gọi quen cầm một `threading.Thread` để hỏi `is_alive()` và `join()`.
`ScheduledTask` giả lập hai hàm ấy để mã cũ chạy được mà không phải sửa.

Có hai cách dừng. Gọi `stop_schedule()` (hay `cancel()`) thì lịch bị gỡ ngay. Chỉ gọi `stop_event.set()` thì lịch còn
nằm trong bộ lập lịch cho tới giờ hẹn kế tiếp; lúc đó `_run()` thấy sự kiện đã bật và tự gỡ, công việc không chạy.

Điểm cần biết về `join()`: sau khi lịch bị gỡ, `get_job()` trả `None` nên `join()` trở về NGAY, kể cả khi một lượt
chạy còn dang dở. Trình tự quen thuộc của mã cũ là "`stop_schedule()` rồi `join()`", và với trình tự đó `join()` không
còn chờ gì. Đừng dựa vào nó để kết luận công việc đã xong.

### Dòng 124–156 — `Schedule_Auto`: khởi tạo và `schedule_daily()`

```python
# ◄ Tên lớp giữ kiểu cũ (có gạch dưới) để mã đã viết không phải sửa; chú thích pylint tắt cảnh báo về cách đặt tên.
class Schedule_Auto:  # pylint: disable=invalid-name
    """
    Tự động thực hiện một công việc được lập lịch theo thời gian cho trước
    """

    def __init__(self, scheduler: Optional[JobScheduler] = None):
        self._scheduler = scheduler                         # ◄ None = dùng bộ lập lịch chung, tra lại mỗi lần cần

    @property                                               # ◄ biến hàm thành thuộc tính chỉ đọc: viết `self.scheduler`, không cần ngoặc
    def scheduler(self) -> JobScheduler:
        """Bộ lập lịch đang dùng (mặc định là bộ dùng chung của ứng dụng)."""
        return self._scheduler or get_default_scheduler()

    def schedule_daily(self, task, day=None, hour=None, minute=None):
        """
        Lên lịch làm 1 nhiệm vụ vào 1 thời điểm trong ngày, hoặc 1 thời điểm trong tháng.
        - Không truyền `day`: chạy hằng ngày lúc hour:minute.
        - Có `day`: chạy vào ngày đó hằng tháng (tháng thiếu ngày -> ngày cuối tháng).
        Trả về (schedule_job, stop_event) như bản cũ; lịch chỉ hoạt động sau start_schedule().
        """
        if day is not None:                                 # ◄ có `day` → lịch hằng tháng
            # ◄ Giờ, phút bỏ trống được coi là 0. Giá trị sai (giờ 25, ngày 32, chữ không phải số) làm hàm ném `ValueError`.
            trigger = MonthlyTrigger(day, 0 if hour is None else hour, 0 if minute is None else minute)
            logger.info("Đã lên lịch 1 nhiệm vụ hằng tháng vào %s ngày %s mỗi tháng",
                        trigger.at.strftime("%H:%M"), day)  # ◄ `trigger.at` là giờ chạy đã chuẩn hóa (kiểu `datetime.time`)
        else:                                               # ◄ không có `day` → lịch hằng ngày
            trigger = DailyTrigger(0 if hour is None else hour, 0 if minute is None else minute)
            logger.info("Đã lên lịch 1 nhiệm vụ hằng ngày vào thời gian: %s",
                        trigger.at.strftime("%H:%M"))

        schedule_job = ScheduledTask(self.scheduler, task, trigger)   # ◄ gói thành một lịch CHƯA hoạt động
        # Tạo biến để lưu giá trị dừng lịch trình
        stop_event = threading.Event()                      # ◄ `Event`: cờ an toàn giữa các luồng, có `set()`, `clear()`, `is_set()`, `wait()`
        return schedule_job, stop_event                     # ◄ trả một cặp như bản cũ
```

Dù tên là `schedule_daily`, hàm lập được cả lịch hằng tháng. Giờ và phút nhận cả số lẫn chuỗi (`hour="11"`,
`minute="00"`) vì `parse_clock()` trong `scheduler.py` tự đổi sang số. Dòng log "Đã lên lịch..." xuất hiện ngay tại
đây, nhưng lúc này lịch mới chỉ được mô tả; phải gọi `start_schedule()` thì bộ lập lịch mới biết tới nó.

### Dòng 158–186 — `check_monthly_task()`, `check_schedule()`, `start_schedule()`

```python
    def check_monthly_task(self, day, task):
        """
        Kiểm tra xem hôm nay có phải là ngày đã lên lịch không, nếu có thì thực thi tác vụ
        """
        today = time.localtime()                            # ◄ ngày giờ hiện tại của máy, có các trường `tm_year`, `tm_mon`, `tm_mday`
        # ◄ `monthrange()` trả về (thứ của ngày đầu tháng, số ngày trong tháng); lấy phần tử thứ hai.
        last_day = calendar.monthrange(today.tm_year, today.tm_mon)[1]
        if today.tm_mday == min(int(day), last_day):        # ◄ hẹn ngày 31 mà tháng chỉ có 30 ngày thì tính là ngày 30
            logger.info("Đã đến thời gian được lập lịch ngày %s hàng tháng.", day)
            task()  # Thực thi tác vụ

    def check_schedule(self, stop_event: threading.Event, schedule_job: ScheduledTask):
        """
        Giữ cho lịch hoạt động cho tới khi stop_event được set (hàm CHẶN luồng gọi, như bản cũ).
        """
        if not schedule_job.is_alive():                     # ◄ lịch chưa hoạt động thì kích hoạt
            schedule_job.activate(stop_event)
        while not stop_event.wait(1.0):                     # ◄ `wait(1.0)` ngủ tối đa 1 giây và trả True ngay khi sự kiện được bật
            pass
        schedule_job.cancel()                               # ◄ được báo dừng: gỡ lịch rồi mới trả quyền cho luồng gọi

    def start_schedule(self, stop_event: threading.Event, schedule_job: ScheduledTask):
        """
        Đưa lịch vào hoạt động. Không tạo thêm luồng: mọi lịch dùng chung một luồng lập lịch.
        Trả về đối tượng có is_alive()/join() để tương thích với mã cũ.
        """
        stop_event.clear()  # Đảm bảo sự kiện dừng không được set
        schedule_job.activate(stop_event)                   # ◄ đăng ký với bộ lập lịch rồi trở về ngay, không chặn
        logger.debug("Lịch trình đã được khởi động: %s", schedule_job)
        return schedule_job                                 # ◄ bản cũ trả một `threading.Thread`; nay trả chính `ScheduledTask`
```

`check_monthly_task()` là phần sót lại của thiết kế cũ, khi lịch hằng tháng thực chất là một lịch hằng ngày tự kiểm
tra "hôm nay có đúng ngày không". Nay `MonthlyTrigger` đảm nhận việc đó và không nơi nào trong dự án gọi hàm này.

`check_schedule()` CHẶN luồng gọi cho tới khi có lệnh dừng, đúng như bản cũ (ngày trước nó là thân của luồng kiểm tra
lịch). Tuyệt đối không gọi nó từ luồng giao diện. Mã mới chỉ cần `start_schedule()`.

### Dòng 188–221 — `stop_schedule()`, `restart_schedule()` và tên `ScheduleAuto`

```python
    # ◄ Tham số `start_schedule_in_thread` không còn được dùng; giữ lại để lời gọi kiểu cũ (truyền cả "luồng") không lỗi.
    def stop_schedule(self, stop_event: threading.Event, schedule_job: ScheduledTask,
                      start_schedule_in_thread=None):
        """
        Dừng lịch trình một cách an toàn (không còn chặn vô hạn luồng gọi)
        """
        if stop_event is not None:
            stop_event.set()  # Gửi tín hiệu dừng
        if schedule_job is not None:
            schedule_job.cancel()                           # ◄ gỡ ngay khỏi bộ lập lịch; lượt đang chạy dở (nếu có) vẫn chạy nốt
        logger.info("Đã kết thúc lịch trình: %s", schedule_job)

    def restart_schedule(self, task, day=None, hour=None, minute=None, stop_event=None,
                         schedule_job=None, start_schedule_in_thread=None):
        """
        Khởi động lại một quá trình lập lịch với thời gian mới.
        """
        # Dừng lịch hiện tại (nếu có)
        if schedule_job:
            self.stop_schedule(stop_event, schedule_job, start_schedule_in_thread)

        # Lên lịch lại tác vụ với thời gian mới
        new_schedule_job, new_stop_event = self.schedule_daily(task, day, hour, minute)   # ◄ lịch MỚI: mã mới, sự kiện dừng mới

        # Khởi động lại lịch trình với thời gian mới
        new_thread = self.start_schedule(new_stop_event, new_schedule_job)   # ◄ `new_thread` chính là `new_schedule_job`

        logger.info("Quá trình lập lịch đã được khởi động lại với thời gian mới: %s:%s, %s",
                    hour, minute, f"ngày {day} mỗi tháng" if day else "hằng ngày")

        return new_schedule_job, new_stop_event, new_thread   # ◄ bộ ba như bản cũ: (lịch, sự kiện dừng, "luồng")


# Tên theo chuẩn PEP 8 cho mã mới
ScheduleAuto = Schedule_Auto                    # ◄ hai tên cùng trỏ tới MỘT lớp
```

Bản cũ của `stop_schedule()` phải `join()` luồng kiểm tra lịch nên có thể treo; bản này chỉ bật cờ và gỡ công việc,
hai thao tác đều trở về ngay.

Thứ tự trong `restart_schedule()` đáng lưu ý: lịch cũ bị dừng TRƯỚC khi lịch mới được dựng. Nếu giờ mới không hợp lệ,
`schedule_daily()` ném `ValueError` ở dòng 209 khi lịch cũ đã bị gỡ ở dòng 206, và kết quả là không còn lịch nào.

### Dòng 224–245 — Khối chạy thử

```python
if __name__ == "__main__":                      # ◄ chỉ đúng khi tệp được chạy trực tiếp; khi được import thì cả khối bị bỏ qua
    # Chạy thử: python src/schedule_work/schedule_work.py
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")   # ◄ in log ra màn hình từ mức INFO

    def send_daily_emails():
        """Ví dụ một công việc."""
        logger.info("Gửi email (ví dụ) - số luồng đang chạy: %s", threading.active_count())

    demo = get_default_scheduler()              # ◄ chưa ai gọi `set_default_scheduler()` nên đây là bộ "DefaultScheduler" mới tạo
    demo.start()
    # Lịch mẫu chạy mỗi 3 giây để thấy kết quả ngay
    demo.add_interval_job(send_daily_emails, seconds=3, job_id="demo.interval")
    # Lịch hằng ngày theo cách gọi cũ
    legacy = Schedule_Auto()                    # ◄ không truyền bộ lập lịch → dùng chung `demo`
    daily_job, daily_stop = legacy.schedule_daily(send_daily_emails, hour="11", minute="00")
    legacy.start_schedule(stop_event=daily_stop, schedule_job=daily_job)

    time.sleep(10)                              # ◄ luồng chính ngủ 10 giây; trong lúc đó luồng lập lịch chạy lịch 3 giây vài lượt
    for info in demo.describe_jobs():           # ◄ mỗi `info` là một dict: mã, tên, lịch, lần chạy kế tiếp, số lần đã chạy...
        logger.info("%s", info)
    legacy.stop_schedule(daily_stop, daily_job)
    demo.shutdown(wait=True)                    # ◄ dừng luồng lập lịch, chờ lượt đang chạy dở (mặc định tối đa 5 giây)
```

Khối này cho thấy hai kiểu lịch cùng chạy trên một luồng lập lịch: dòng log in `threading.active_count()` để thấy số
luồng không tăng theo số lịch.

Theo quy tắc import của Python, lệnh ghi ở dòng 225 không chạy được như viết. Khi chạy một tệp trực tiếp, thư mục chứa
tệp (`src/schedule_work`) được đặt lên đầu `sys.path`; lúc đó tên `schedule_work` ở dòng 23 trỏ vào chính tệp
`schedule_work.py` chứ không phải gói `schedule_work`, và Python báo `ModuleNotFoundError: ... 'schedule_work' is not a
package`. Cách chạy đúng là đứng trong thư mục `src` rồi gọi `python -m schedule_work.schedule_work`.

**Tóm tắt luồng chạy**

- Lúc phần mềm khởi động, `src/main.py` gọi `set_default_scheduler(self.scheduler)`; từ đó `get_default_scheduler()`
  và `Schedule_Auto()` (không tham số) đều dùng bộ lập lịch của ứng dụng.
- `schedule_daily(task, hour=..., minute=...)` dựng `DailyTrigger` (hoặc `MonthlyTrigger` nếu có `day`) rồi trả về cặp
  `(ScheduledTask, Event)`; lịch chưa hoạt động.
- `start_schedule(event, job)` xóa cờ dừng, gọi `job.activate()` → `JobScheduler.add_job(job._run, ...)` và `start()`.
- Tới giờ, luồng lập lịch tạo luồng `job-legacy-...` chạy `ScheduledTask._run()`: cờ dừng đã bật thì tự gỡ, chưa bật
  thì gọi `task()`.
- `stop_schedule(event, job)` bật cờ và gỡ công việc ngay; `restart_schedule()` là dừng lịch cũ, dựng lịch mới, rồi
  khởi động lịch mới.

**Lưu ý khi sửa tệp này**

- Mã mới không nên dùng `Schedule_Auto`. Hãy gọi thẳng `app_context.scheduler.add_daily_job(...)`, hoặc khai báo một
  `TaskDefinition` nếu muốn tác vụ hiện ở trang "Lập lịch". Lịch kiểu cũ không được ghi nhớ nên không chạy bù sau khi
  phần mềm đóng.
- Đừng xóa `set_default_scheduler()` hay phần xuất lại ở dòng 23–33: `src/main.py` và `tests/test_scheduler.py` đang
  import từ tệp này.
- `join()` gọi sau `stop_schedule()` trở về ngay vì công việc đã bị gỡ. Nếu cần chờ thật, phải giữ tham chiếu tới `Job`
  trước khi gỡ.
- Trong `restart_schedule()`, muốn an toàn thì dựng lịch mới trước (để bắt `ValueError`) rồi mới dừng lịch cũ.

---

## `src/auth/google_auth.py`

**Vai trò.** Tệp chạy trọn một lần đăng nhập Google cho ứng dụng desktop và trả về thông tin tài khoản (`sub`, `email`,
`name`...). Nơi gọi: `LoginWindow._start_oauth()` trong `src/gui/login_gui.py` (đăng nhập bằng Google, chờ 30 giây) và
`start_link_account()` trong `src/gui/home_window.py` (liên kết tài khoản nội bộ với Google, chờ 120 giây). Tệp dựa vào
thư viện `google-auth-oauthlib` và `requests`; tệp cấu hình và phạm vi quyền (`GOOGLE_CLIENT_SECRET_FILE`,
`GOOGLE_OAUTH_SCOPES` trong `src/utils/constants.py`) do nơi gọi truyền vào.

**OAuth trong tệp này đi qua 5 bước**

1. Mở một máy chủ web tạm trên máy người dùng (địa chỉ *loopback* `127.0.0.1`, chỉ máy này truy cập được).
2. Mở trình duyệt tới trang đăng nhập Google.
3. Người dùng đồng ý; Google chuyển trình duyệt về máy chủ tạm, kèm một *authorization code* (mã dùng một lần).
4. Phần mềm đổi mã đó lấy *access token* (thẻ truy cập ngắn hạn).
5. Dùng token hỏi Google "đây là ai", rồi gọi `on_success` hoặc `on_error`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, `GoogleAuthError` | 1–11 | Loại lỗi có thông báo an toàn để hiện lên giao diện |
| `_desktop_flow_class()` | 14–36 | Nạp trễ thư viện Google, thêm giới hạn thời gian khi đổi mã lấy token |
| `GoogleAuthService.__init__()` | 39–53 | Lưu cấu hình, tạo khóa chống chạy trùng |
| `start_login()` | 55–88 | Kiểm tra tham số, khởi động luồng nền |
| `_oauth_worker()` | 90–170 | Chạy OAuth, lấy danh tính, gọi hàm trả kết quả |

### Dòng 1–11 — Docstring, import và loại lỗi riêng

```python
# ◄ Docstring của mô-đun: điểm quan trọng là mọi thứ chạy trong luồng riêng.
"""
Dịch vụ OAuth Google trong một worker thread.
"""
import logging                                  # ◄ ghi nhật ký
import threading                                # ◄ tạo luồng nền và khóa
from functools import lru_cache                 # ◄ decorator ghi nhớ kết quả hàm, lần gọi sau trả lại ngay
from pathlib import Path                        # ◄ kiểu đường dẫn, có sẵn `.is_file()`

logger = logging.getLogger(__name__)            # ◄ logger mang tên mô-đun `auth.google_auth`
class GoogleAuthError(RuntimeError):            # ◄ lỗi mà nội dung đã được làm sạch
    """Thông báo đã làm sạch, có thể hiển thị trên giao diện."""
```

### Dòng 14–36 — `_desktop_flow_class()`: nạp trễ thư viện và đặt giới hạn thời gian

```python
@lru_cache(maxsize=1)                           # ◄ chỉ tạo lớp một lần cho cả tiến trình
def _desktop_flow_class():
    # ◄ Docstring giải thích lý do nạp trễ: thư viện import chậm, nhiều người không dùng tới.
    """
    Nạp thư viện OAuth của Google khi thực sự cần đăng nhập.
    Thư viện này mất khoảng nửa giây để import; nạp trễ giúp ứng dụng khởi động nhanh hơn
    và không tốn bộ nhớ khi người dùng không dùng đăng nhập Google.
    """
    from google_auth_oauthlib.flow import InstalledAppFlow  # pylint: disable=import-outside-toplevel

    # ◄ Lớp con khai báo ngay trong hàm vì lớp cha chỉ có sau dòng import ở trên.
    class _DesktopGoogleFlow(InstalledAppFlow):
        """
        Giới hạn thời gian gọi endpoint đổi authorization code lấy token.

        timeout_seconds của run_local_server chỉ giới hạn thời gian chờ
        trình duyệt trả kết quả, không phải toàn bộ quá trình OAuth.
        """

        def fetch_token(self, **kwargs):        # ◄ ghi đè hàm mà thư viện tự gọi ở bước đổi mã lấy token
            # timeout = (thời gian kết nối, thời gian chờ đọc dữ liệu).
            kwargs.setdefault("timeout", (5, 15))   # ◄ chỉ thêm khi nơi gọi chưa đặt: 5 giây kết nối, 15 giây chờ đọc
            return super().fetch_token(**kwargs)    # ◄ phần việc thật vẫn do thư viện làm

    return _DesktopGoogleFlow                   # ◄ trả về LỚP, chưa phải đối tượng
```

**Vì sao viết như vậy.** Nếu mạng treo ở bước đổi token mà không có `timeout`, luồng nền có thể chờ rất lâu và khóa
đăng nhập không được nhả.

### Dòng 39–53 — `GoogleAuthService.__init__()`: lưu cấu hình

```python
class GoogleAuthService:
    """
    Thực hiện OAuth Google trong một worker thread.
    """

    def __init__(self, client_secret_file: str, scopes: list[str]):
        # ◄ `client_secret_file`: tệp JSON tải từ Google Cloud; `scopes`: các quyền xin người dùng.
        """
        Thực hiện kết nối tới dịch vụ google
        """
        # client_secret_file có thể là None khi không tìm thấy tệp cấu hình (resource_path trả None)
        self.client_secret_file = Path(client_secret_file) if client_secret_file else None
        self.scopes = list(scopes)              # ◄ sao chép để không dùng chung danh sách hằng số

        # Một instance service chỉ thực hiện một lần OAuth tại một thời điểm.
        self._login_lock = threading.Lock()     # ◄ `Lock`: ổ khóa mà mỗi lúc chỉ một bên giữ được
```

Thiếu tệp cấu hình chưa gây lỗi ở đây; lỗi được báo trong luồng nền (dòng 99–100). `GOOGLE_OAUTH_SCOPES` chỉ xin
`openid`, email và hồ sơ cơ bản. Lưu ý docstring dòng 47 nói "kết nối", nhưng hàm tạo không gọi mạng.

### Dòng 55–72 — `start_login()`: kiểm tra tham số và giữ khóa

```python
    # ◄ `port=0` nghĩa là để Windows tự chọn một cổng đang rảnh.
    def start_login(self, on_success, on_error, timeout_seconds: int = 120, host: str = "127.0.0.1", port: int = 0) -> bool:
        """
        Tiến hành đăng nhập bằng dịch vụ google  
        Trả True: đã bắt đầu.  
        Trả False: service đang có một lần OAuth khác.
        """
        if host not in {"127.0.0.1", "localhost"}:  # ◄ chặn việc mở máy chủ cho các máy khác trong mạng nhìn thấy
            raise ValueError("OAuth desktop chỉ được lắng nghe trên loopback.")

        if timeout_seconds <= 0:                # ◄ thời gian chờ phải là số dương
            raise ValueError("timeout_seconds phải lớn hơn 0.")

        # Kiểm tra lock trước khi tạo thread để tránh tạo nhiều thread cùng lúc.
        try:
            if not self._login_lock.acquire(blocking=False):  # ◄ thử lấy khóa, không đứng chờ
                return False                    # ◄ đang có lần đăng nhập khác
        except Exception: # pylint: disable=broad-except
            return False                        # ◄ phòng xa; `acquire` thực tế gần như không ném lỗi
```

`blocking=False` quan trọng vì `start_login()` được gọi từ luồng giao diện: chờ khóa ở đây sẽ làm cửa sổ đứng hình.

### Dòng 74–88 — `start_login()`: khởi động luồng nền

```python
        # Tạo thread để thực hiện OAuth Google trên trinh duyệt. Nếu thread ném exception, lock sẽ được giải phóng trong finally của _oauth_worker.
        # Thời gian cho việc người dùng xác thực là 120s
        worker = threading.Thread(
            target=self._oauth_worker,          # ◄ hàm chạy trong luồng mới
            args=(on_success, on_error, timeout_seconds, host, port),
            daemon=True)                        # ◄ luồng `daemon` không giữ chương trình lại khi người dùng thoát

        try:
            worker.start()
        except Exception as e: # pylint: disable=broad-except
            logger.exception("Không thể bắt đầu thread OAuth Google: %s", str(e))
            self._login_lock.release()          # ◄ luồng không chạy thì không ai nhả khóa, phải nhả tại đây
            raise                               # ◄ đẩy lỗi về nơi gọi

        return True                             # ◄ "đã bắt đầu", CHƯA phải "đã đăng nhập xong"
```

Con số 120 giây trong chú thích gốc chỉ là giá trị mặc định; `login_gui.py` truyền 30.

### Dòng 90–110 — `_oauth_worker()`: chuẩn bị luồng OAuth

```python
    def _oauth_worker(self, on_success, on_error, timeout_seconds, host, port):
        """
        Chạy trong một thread riêng để thực hiện OAuth Google.
        """
        flow = None                             # ◄ khai báo trước để khối `finally` luôn đọc được
        user_info = None                        # ◄ kết quả khi thành công
        error = None                            # ◄ lỗi khi thất bại

        try:
            if self.client_secret_file is None or not self.client_secret_file.is_file():
                raise GoogleAuthError("Không tìm thấy cấu hình đăng nhập Google.")

            import requests  # pylint: disable=import-outside-toplevel

            # OAuth Google chỉ được thực hiện trong một thread tại một thời điểm.
            # from_client_secrets_file() sẽ đọc file JSON và tạo một session HTTP để gọi endpoint Google. Nếu nhiều thread cùng gọi, session sẽ bị xung đột.
            flow = _desktop_flow_class().from_client_secrets_file(
                str(self.client_secret_file),
                scopes=self.scopes,
                autogenerate_code_verifier=True,    # ◄ bật PKCE
            )
```

**PKCE** là gì: phần mềm tự sinh một chuỗi bí mật cho riêng lần đăng nhập này, gửi bản băm của nó lúc mở trình duyệt,
rồi gửi chuỗi gốc lúc đổi mã. Kẻ chỉ chộp được mã mà không có chuỗi gốc thì không đổi được token.

### Dòng 112–129 — Mở máy chủ tạm, mở trình duyệt, nhận mã, đổi token

```python
            # File cấu hình phải được tạo cho ứng dụng Desktop.
            if flow.client_type != "installed":     # ◄ loại "web" có cách cấu hình địa chỉ quay về khác hẳn
                raise GoogleAuthError("Cấu hình Google phải thuộc loại Desktop app.")

            # Tạo một server HTTP tạm thời để nhận callback từ Google.
            # ◄ Một lệnh này làm trọn các bước 1–4 và chỉ trở về khi đã có token hoặc có lỗi.
            credentials = flow.run_local_server(
                host=host,
                port=port,
                open_browser=True,                  # ◄ tự mở trình duyệt mặc định
                timeout_seconds=timeout_seconds,    # ◄ thời gian chờ trình duyệt quay về
                prompt="select_account",            # ◄ luôn hỏi chọn tài khoản, không tự dùng tài khoản đang đăng nhập
                access_type="online",               # ◄ không xin refresh token vì chỉ cần biết danh tính một lần
                authorization_prompt_message=None,  # ◄ không in đường dẫn ra console
                success_message=(                   # ◄ chữ hiện trên tab trình duyệt, viết không dấu
                    "Da nhan phan hoi Google. "
                    "Hay quay lai ung dung de hoan tat."
                ),
            )
```

Máy chủ tạm của thư viện chỉ xử lý **một** yêu cầu rồi đóng. Thư viện cũng tự sinh và đối chiếu tham số `state`
(chống giả mạo phản hồi). Trang `success_message` hiện ra cả khi người dùng bấm từ chối, nên câu chữ chỉ nói
"đã nhận phản hồi". Hết giờ mà không có yêu cầu nào, thư viện ném lỗi và rơi vào khối `except` ở dòng 147.

### Dòng 131–142 — Lấy thông tin người dùng và kiểm tra

```python
            # Access token chỉ sử dụng trong bộ nhớ để lấy danh tính Google.
            # ◄ Gửi token trong header `Authorization`; `with` đóng phản hồi HTTP khi xong.
            with requests.get("https://openidconnect.googleapis.com/v1/userinfo", headers={"Authorization": f"Bearer {credentials.token}"}, timeout=(5, 15)) as response:
                response.raise_for_status()             # ◄ mã HTTP 4xx/5xx biến thành ngoại lệ
                user_info = response.json()             # ◄ chuyển JSON thành từ điển Python

            if not isinstance(user_info, dict):         # ◄ phòng phản hồi không đúng dạng
                raise GoogleAuthError("Google trả thông tin tài khoản không hợp lệ.")

            google_sub = user_info.get("sub")           # ◄ `sub`: mã định danh cố định của tài khoản Google

            if not isinstance(google_sub, str) or not google_sub.strip():
                raise GoogleAuthError("Không nhận được định danh tài khoản Google.")
```

Phần mềm nhận diện người dùng bằng `sub` chứ không bằng email, vì email có thể đổi. Từ điển `user_info` đi tiếp tới
`oauth_login()` trong `src/services/auth_adapter.py` (đăng nhập) hoặc `_on_google_identity()` trong
`src/gui/home_window.py` (liên kết).

### Dòng 144–160 — Xử lý lỗi và dọn dẹp

```python
        except GoogleAuthError as exc:
            error = exc                         # ◄ lỗi do chính tệp này ném: thông báo đã an toàn, giữ nguyên

        except Exception as exc: # pylint: disable=broad-except
            # Không đưa nguyên exception OAuth/HTTP lên UI:
            # có thể chứa URL callback hoặc thông tin nhạy cảm.
            # Log chỉ ghi TÊN LOẠI LỖI: đủ để phân biệt mất mạng / hết giờ / cấu hình sai, không lộ nội dung.
            logger.warning("Xác thực Google không hoàn tất (%s)", type(exc).__name__)    # ◄ ví dụ `ConnectionError`, `AccessDeniedError`
            error = GoogleAuthError("Không hoàn tất xác thực Google.Bạn có thể đã hủy, quá thời gian chờ hoặc kết nối mạng gặp lỗi. Vui lòng thử lại.")

        finally:                                # ◄ chạy trong mọi trường hợp
            # Tiến hành giải phóng lock trong finally để tránh deadlock nếu on_success/on_error ném exception.
            try:
                if flow is not None:
                    flow.oauth2session.close()  # ◄ đóng phiên HTTP, trả lại kết nối mạng
            finally:
                self._login_lock.release()      # ◄ nhả khóa dù việc đóng phiên có lỗi
```

Khối `except` thứ hai chỉ ghi **tên loại lỗi** vào nhật ký. Khi người dùng báo "không đăng nhập Google được", dòng
`Xác thực Google không hoàn tất (...)` trong tệp log cho biết hướng tìm nguyên nhân (mạng, cấu hình sai, hết giờ...), còn
nội dung của lỗi (có thể chứa URL callback) không bao giờ được ghi lại.

### Dòng 162–170 — Trả kết quả qua hàm gọi lại

```python
        # Đặt callback ngoài try của OAuth: lỗi trong callback không bị hiểu nhầm là lỗi xác thực.
        # LƯU Ý: callback chạy trong luồng OAuth -> nơi nhận phải tự chuyển về luồng giao diện.
        try:
            if error is not None:
                on_error(error)                 # ◄ nhận một `GoogleAuthError`
            else:
                on_success(user_info)           # ◄ nhận từ điển thông tin tài khoản
        except Exception:  # pylint: disable=broad-except
            logger.exception("Lỗi trong callback sau khi xác thực Google")
```

Hai nơi gọi chuyển về luồng giao diện theo hai cách: `login_gui.py` bỏ kết quả vào hàng đợi `self._events` để `_poll()`
đọc; `home_window.py` dùng `self.ui(...)`.

**Tóm tắt luồng chạy**

- Người dùng bấm nút Google → nơi gọi tạo (hoặc dùng lại) `GoogleAuthService` → `start_login()`.
- `start_login()` giữ khóa, mở luồng nền rồi trả về ngay.
- Luồng nền đọc tệp cấu hình → `run_local_server()` mở trình duyệt, chờ mã, đổi token.
- Gọi endpoint `userinfo`, kiểm tra `sub`.
- Đóng phiên, nhả khóa, gọi `on_success` hoặc `on_error`.

**Lưu ý khi sửa tệp này**

- Không chạm widget trong `_oauth_worker()` và trong hai hàm gọi lại.
- Máy chủ tạm không đặt giới hạn đọc cho kết nối đã nhận. Một kết nối mở sẵn mà không gửi gì (một số trình duyệt có làm
  vậy) có thể giữ luồng lâu hơn `timeout_seconds`, và khóa chưa được nhả trong thời gian đó.
- Đóng cửa sổ đăng nhập không dừng được luồng này: `destroy()` tìm hàm `cancel` của dịch vụ, nhưng lớp này không có.

---

## `src/auth/facebook_auth.py`

**Vai trò.** Tệp đăng nhập Facebook theo OAuth và trả về `id`, `name`, `email`. Khác với bản Google, tệp tự viết máy chủ
nhận phản hồi bằng thư viện chuẩn, tự sinh `state`, tự đổi mã lấy token bằng `requests`. Hiện **không nơi nào trong
`src/` tạo `FacebookAuthService`**: `_start_oauth()` của `src/gui/login_gui.py` báo "chưa thể cấu hình" khi chọn
Facebook, trừ khi có hàm tạo dịch vụ được truyền qua `oauth_factories` (`src/main.py` không truyền). Lý do ghi trong mã:
không nhúng `app_secret` thật vào tệp exe.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import | 1–17 | Cảnh báo về luồng |
| `FacebookAuthError`, `_CallbackServer` | 20–26 | Loại lỗi an toàn; máy chủ TCP cục bộ |
| `FacebookAuthService.__init__()` | 29–43 | Lưu thông tin ứng dụng Facebook, tạo khóa |
| `start_login()` | 45–63 | Khởi động luồng nền |
| `_oauth_worker()` | 65–88 | Bao lỗi, nhả khóa, gọi lại |
| `_authenticate()` | 90–184 | Toàn bộ các bước OAuth |

### Dòng 1–17 — Docstring và import

```python
# ◄ Docstring của mô-đun: nhắc rằng hàm gọi lại chạy ở luồng nền.
"""
Dịch vụ OAuth Facebook cho ứng dụng desktop, chạy trong một worker thread.

LƯU Ý: on_success/on_error được gọi từ luồng OAuth -> nơi nhận phải tự chuyển về luồng giao diện.
"""
import hmac                                     # ◄ so sánh chuỗi bí mật với thời gian không đổi
import http.server                              # ◄ lớp xử lý yêu cầu HTTP có sẵn
import logging
import secrets                                  # ◄ số ngẫu nhiên an toàn cho mục đích bảo mật
import socketserver                             # ◄ máy chủ TCP có sẵn
import string                                   # ◄ bảng chữ cái và chữ số
import threading
import time                                     # ◄ `monotonic()`: đồng hồ không bị ảnh hưởng khi đổi giờ máy
import urllib.parse                             # ◄ tách và ghép địa chỉ URL
import webbrowser                               # ◄ mở trình duyệt mặc định

logger = logging.getLogger(__name__)
```

### Dòng 20–26 — Loại lỗi riêng và máy chủ cục bộ

```python
class FacebookAuthError(RuntimeError):
    """Thông báo đã làm sạch, có thể hiển thị trên giao diện."""


class _CallbackServer(socketserver.TCPServer):
    """Server cục bộ nhận callback OAuth. allow_reuse_address phải đặt TRƯỚC khi bind."""
    allow_reuse_address = True                  # ◄ cho phép dùng lại cổng ngay sau lần đăng nhập trước
```

**Đặc thù Windows.** `allow_reuse_address = True` bật tùy chọn `SO_REUSEADDR`. Trên Windows, tùy chọn này còn cho phép
một tiến trình khác bind cùng cổng đang được dùng. Thư viện Google ở trên làm ngược lại (đặt `False`) để báo lỗi ngay.

### Dòng 29–43 — `__init__()`: lưu cấu hình ứng dụng Facebook

```python
class FacebookAuthService:
    """
    Dịch vụ login Facebook cho desktop app.
    """

    # ◄ Các giá trị này lấy từ trang quản trị ứng dụng của Facebook; nơi tạo đối tượng phải truyền vào.
    def __init__(self, app_id: str, app_secret: str, redirect_uri: str, scopes: list[str],
                 redirect_port: int, redirect_path: str):
        self.app_id = app_id                    # ◄ mã công khai của ứng dụng
        self.app_secret = app_secret            # ◄ khóa bí mật của ứng dụng, không được lộ
        self.redirect_uri = redirect_uri        # ◄ địa chỉ Facebook chuyển trình duyệt về
        self.scopes = list(scopes)              # ◄ quyền xin người dùng, ví dụ email
        self.redirect_port = redirect_port      # ◄ cổng máy chủ cục bộ sẽ nghe
        self.redirect_path = redirect_path      # ◄ đường dẫn được coi là callback
        # Một instance chỉ thực hiện một lần OAuth tại một thời điểm (cổng callback là cố định).
        self._login_lock = threading.Lock()
```

Ba giá trị `redirect_uri`, `redirect_port`, `redirect_path` phải khớp nhau, ví dụ `http://localhost:<cổng><đường dẫn>`.
Mã không tự kiểm tra; lệch nhau thì kết quả chỉ là hết giờ.

### Dòng 45–63 — `start_login()`: khởi động luồng nền

```python
    def start_login(self, on_success, on_error, timeout_seconds: int = 30) -> bool:
        """
        Bắt đầu login Facebook ở background thread.
        Trả True nếu đã bắt đầu; False nếu đang có một lần đăng nhập khác chưa kết thúc.
        """
        if not self._login_lock.acquire(blocking=False):  # ◄ lấy khóa không chờ
            return False
        worker = threading.Thread(
            target=self._oauth_worker,
            args=(on_success, on_error, timeout_seconds),
            name="FacebookOAuth",               # ◄ tên luồng, dễ nhận ra khi gỡ lỗi
            daemon=True,                        # ◄ không cản việc thoát chương trình
        )
        try:
            worker.start()
        except Exception:
            self._login_lock.release()          # ◄ không khởi động được thì trả khóa
            raise
        return True
```

### Dòng 65–88 — `_oauth_worker()`: bao lỗi và trả kết quả

```python
    def _oauth_worker(self, on_success, on_error, timeout_seconds):
        """
        Worker chạy OAuth Facebook.
        """
        user_info = None
        error = None
        try:
            user_info = self._authenticate(timeout_seconds)     # ◄ toàn bộ công việc thật nằm ở đây
        except FacebookAuthError as exc:
            error = exc                         # ◄ thông báo đã an toàn
        except Exception:  # pylint: disable=broad-except
            # Không đưa nguyên exception HTTP lên UI: có thể chứa access token/URL callback.
            logger.error("Đăng nhập Facebook thất bại do lỗi kết nối hoặc phản hồi không hợp lệ")
            error = FacebookAuthError("Không hoàn tất xác thực Facebook. Vui lòng thử lại.")
        finally:
            self._login_lock.release()          # ◄ nhả khóa trước khi gọi lại, để nơi nhận có thể thử lại ngay

        try:
            if error is not None:
                on_error(error)
            else:
                on_success(user_info)
        except Exception:  # pylint: disable=broad-except
            logger.exception("Lỗi trong callback sau khi xác thực Facebook")    # ◄ lỗi của giao diện, ghi kèm vết
```

Nhật ký cố ý không ghi nội dung ngoại lệ để tránh lộ khóa. Đổi lại, lỗi "cổng đang bị chiếm" và "mất mạng" trông giống
hệt nhau trong log.

### Dòng 90–97 — `_authenticate()`: chuẩn bị `state`

```python
    def _authenticate(self, timeout_seconds):
        """Mở trình duyệt, chờ callback, đổi code lấy access token rồi lấy thông tin người dùng."""
        import requests  # pylint: disable=import-outside-toplevel

        auth_result = {"code": None, "error": None}     # ◄ "hộp thư" để handler bên dưới ghi kết quả vào
        # Sinh state chống CSRF
        state = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(32))
        redirect_path = self.redirect_path      # ◄ biến cục bộ để lớp lồng bên dưới dùng được (trong lớp đó `self` là handler)
```

**CSRF và `state`.** `state` là chuỗi ngẫu nhiên 32 ký tự gửi kèm khi mở Facebook; Facebook gửi trả nguyên vẹn. Phản
hồi nào không mang đúng chuỗi này bị coi là giả.

### Dòng 99–120 — Handler nhận callback: đọc và kiểm tra tham số

```python
        class FacebookOAuthHandler(http.server.BaseHTTPRequestHandler):
            """Handler nhận callback từ Facebook."""

            def do_GET(self):  # pylint: disable=invalid-name
                """Đọc code/state từ URL callback."""
                parsed = urllib.parse.urlparse(self.path)   # ◄ tách phần đường dẫn và phần tham số
                if parsed.path != redirect_path:    # ◄ yêu cầu khác (ví dụ `/favicon.ico`)
                    self.send_response(404)         # ◄ trả "không tìm thấy" và tiếp tục chờ
                    self.end_headers()
                    return

                query = urllib.parse.parse_qs(parsed.query)     # ◄ từ điển: tên tham số -> danh sách giá trị
                code = (query.get("code") or [None])[0]         # ◄ lấy giá trị đầu, thiếu thì `None`
                returned_state = (query.get("state") or [None])[0]
                if query.get("error"):              # ◄ người dùng bấm hủy hoặc Facebook từ chối
                    auth_result["error"] = "Bạn đã hủy hoặc Facebook từ chối đăng nhập."
                elif not code or not returned_state:
                    auth_result["error"] = "Facebook trả thiếu thông tin xác thực."
                elif not hmac.compare_digest(returned_state, state):    # ◄ `state` không khớp
                    auth_result["error"] = "Phản hồi xác thực không hợp lệ."
                else:
                    auth_result["code"] = code      # ◄ hợp lệ: giữ mã để đổi token
```

`auth_result` dùng được trong lớp lồng nhờ *closure*: hàm bên trong nhìn thấy biến của hàm bao ngoài. Handler sửa nội
dung từ điển chứ không gán lại tên biến, nên không cần `nonlocal`. Nhánh `error` được xét trước cả `state`.

### Dòng 122–132 — Handler: trả trang kết quả cho trình duyệt

```python
                ok = auth_result["code"] is not None
                self.send_response(200 if ok else 400)      # ◄ mã HTTP thành công hoặc lỗi
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                message = ("Dang nhap Facebook thanh cong. Ban co the dong tab nay."
                           if ok else "Dang nhap Facebook that bai. Hay quay lai ung dung.")
                self.wfile.write(f"<html><body><h3>{message}</h3></body></html>".encode("ascii"))

            def log_message(self, format, *args):  # pylint: disable=redefined-builtin
                """Tắt log console."""
                return                          # ◄ mặc định sẽ in cả URL chứa `code` ra stderr
```

`encode("ascii")` chạy được vì hai câu thông báo viết không dấu. Thêm dấu tiếng Việt ở đây sẽ gây
`UnicodeEncodeError`; muốn có dấu thì đổi sang `"utf-8"`.

### Dòng 134–145 — Mở máy chủ cục bộ và trình duyệt

```python
        # Chỉ lắng nghe trên loopback
        # ◄ `with` bảo đảm cổng được đóng khi ra khỏi khối, kể cả khi có lỗi.
        with _CallbackServer(("127.0.0.1", self.redirect_port), FacebookOAuthHandler) as httpd:
            httpd.timeout = 1.0                 # ◄ mỗi lần `handle_request()` chờ kết nối tối đa 1 giây
            params = {                          # ◄ tham số của trang đăng nhập Facebook
                "client_id": self.app_id,
                "redirect_uri": self.redirect_uri,
                "state": state,
                "scope": ",".join(self.scopes), # ◄ Facebook ngăn cách các quyền bằng dấu phẩy
                "response_type": "code",        # ◄ xin mã, chưa xin thẳng token
            }
            webbrowser.open("https://www.facebook.com/v20.0/dialog/oauth?"
                            + urllib.parse.urlencode(params))
```

Máy chủ được mở **trước** trình duyệt, nên callback không thể tới khi cổng chưa sẵn sàng. `v20.0` là phiên bản Graph
API ghi cứng; Facebook ngừng phiên bản cũ theo lịch, nên cần nâng khi tới hạn. Giá trị trả về của `webbrowser.open()`
không được kiểm tra: không mở được trình duyệt thì chỉ thấy báo hết giờ.

### Dòng 147–156 — Vòng chờ callback

```python
            # Chờ callback theo đồng hồ thật (handle_request trả về ngay khi có request bất kỳ)
            deadline = time.monotonic() + timeout_seconds       # ◄ mốc bỏ cuộc
            while (time.monotonic() < deadline and auth_result["code"] is None
                   and auth_result["error"] is None):
                httpd.handle_request()          # ◄ xử lý tối đa một yêu cầu, hoặc trở về sau 1 giây

        if auth_result["error"]:
            raise FacebookAuthError(auth_result["error"])
        if auth_result["code"] is None:         # ◄ hết giờ mà không có phản hồi
            raise FacebookAuthError("Đăng nhập Facebook đã bị hủy hoặc quá thời gian.")
```

`httpd.timeout` chỉ giới hạn việc **chờ kết nối đến**. Khi đã nhận kết nối, việc đọc dữ liệu không có giới hạn. Một
kết nối im lặng làm `handle_request()` đứng mãi, vòng lặp không xét được `deadline`.

### Dòng 158–172 — Đổi mã lấy access token

```python
        # Đổi code -> access_token
        token_response = requests.get(
            "https://graph.facebook.com/v20.0/oauth/access_token",
            params={
                "client_id": self.app_id,
                "redirect_uri": self.redirect_uri,      # ◄ phải giống hệt giá trị đã gửi lúc mở trình duyệt
                "client_secret": self.app_secret,       # ◄ chứng minh ứng dụng là chủ nhân
                "code": auth_result["code"],
            },
            timeout=(5, 15),                    # ◄ 5 giây kết nối, 15 giây chờ đọc
        )
        token_response.raise_for_status()
        access_token = token_response.json().get("access_token")
        if not access_token:
            raise FacebookAuthError("Không nhận được access_token từ Facebook.")
```

Vì bước này cần `app_secret`, phần mềm phát cho người dùng cuối phải giữ khóa đó ở máy chủ riêng; nhúng vào exe thì ai
cũng trích ra được.

### Dòng 174–184 — Lấy thông tin người dùng

```python
        # Lấy user info (access token chỉ dùng trong bộ nhớ)
        user_response = requests.get(
            "https://graph.facebook.com/me",    # ◄ "tôi" là chủ của token
            params={"fields": "id,name,email", "access_token": access_token},   # ◄ chỉ xin ba trường cần dùng
            timeout=(5, 15),
        )
        user_response.raise_for_status()
        user_info = user_response.json()
        if not isinstance(user_info, dict) or not user_info.get("id"):  # ◄ `id` là bắt buộc để nhận diện
            raise FacebookAuthError("Facebook trả thông tin tài khoản không hợp lệ.")
        return user_info
```

`email` có thể vắng mặt (tài khoản đăng ký bằng số điện thoại hoặc người dùng không cấp quyền). Nơi nhận là
`oauth_login()` trong `src/services/auth_adapter.py`, dùng `id` làm định danh cho Facebook.

**Tóm tắt luồng chạy**

- Nơi gọi (hiện chưa có trong `src/`) tạo `FacebookAuthService` → `start_login()`.
- Luồng `FacebookOAuth` vào `_authenticate()`: sinh `state`, mở cổng cục bộ, mở trình duyệt.
- Chờ callback có `code` và `state` đúng.
- Đổi `code` lấy token, gọi `/me`.
- Nhả khóa, gọi `on_success` hoặc `on_error`.

**Lưu ý khi sửa tệp này**

- Muốn bật Facebook thật: chuyển bước đổi token sang máy chủ, không đưa `app_secret` vào exe.
- Nên đặt `timeout` cho `FacebookOAuthHandler` (thuộc tính lớp) để kết nối im lặng không treo luồng.
- Không in `self.path`, token hay ngoại lệ của `requests` vào log: chúng chứa mã và khóa.
