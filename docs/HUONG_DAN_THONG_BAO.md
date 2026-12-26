# Hướng dẫn chuông thông báo và kết nối Notification Server

Tài liệu dành cho lập trình viên dùng dự án mẫu này. Đọc xong bạn làm được ba việc:

1. Báo cho người dùng một việc vừa xảy ra trong phần mềm bằng **một dòng lệnh**, từ bất kỳ trang hay luồng nền nào,
   và gửi thông báo cho tài khoản khác.
2. Biết thông báo được **lưu** ở đâu, trong bao lâu, và phần mềm **tự báo** những việc gì.
3. Nối chuông với dự án **Notification Server** để nhận thông báo từ máy chủ, người dùng cuối không phải nhập gì.
4. Viết một **nguồn thông báo riêng** (bảng trong CSDL, hàng đợi, máy chủ khác) mà không sửa giao diện.

## Mục lục

1. [Chuông thông báo trông thế nào](#1-chuông-thông-báo-trông-thế-nào)
2. [Kiến trúc: một kho, nhiều nguồn](#2-kiến-trúc-một-kho-nhiều-nguồn)
3. [Báo cho người dùng từ mã của bạn](#3-báo-cho-người-dùng-từ-mã-của-bạn)
4. [Thông báo được lưu ở đâu và trong bao lâu](#4-thông-báo-được-lưu-ở-đâu-và-trong-bao-lâu)
5. [Thông báo phần mềm tự tạo](#5-thông-báo-phần-mềm-tự-tạo)
6. [Kết nối Notification Server](#6-kết-nối-notification-server)
7. [Bên trong: nguồn máy chủ chạy thế nào](#7-bên-trong-nguồn-máy-chủ-chạy-thế-nào)
8. [Tùy chỉnh](#8-tùy-chỉnh)
9. [Viết một nguồn thông báo riêng](#9-viết-một-nguồn-thông-báo-riêng)
10. [Kiểm thử](#10-kiểm-thử)
11. [Xử lý sự cố](#11-xử-lý-sự-cố)
12. [Bảo mật](#12-bảo-mật)
13. [Tra nhanh](#13-tra-nhanh)

---

## 1. Chuông thông báo trông thế nào

Chuông nằm ở góc phải **thanh trên cùng** của cửa sổ chính, cạnh thẻ tài khoản đang đăng nhập. Thanh này thuộc về
cửa sổ chính chứ không thuộc trang nào, nên người dùng quyền gì, đang ở trang nào cũng thấy chuông. Trang bạn viết
thêm **không phải làm gì** để có chuông.

![Chuông với huy hiệu số thông báo chưa đọc (giao diện sáng)](images/thong_bao/thong_bao_chuong_light.png)

*Hình 1. Huy hiệu đỏ trên chuông là số thông báo chưa đọc; quá 99 thì ghi "99+".*

Bấm chuông để mở bảng thông báo:

![Bảng thông báo đang mở (giao diện tối)](images/thong_bao/thong_bao_bang_dark.png)

*Hình 2. Bảng thông báo. Dòng nhỏ dưới tiêu đề cho biết chuông đang lấy thông báo từ đâu.*

| Thành phần | Hành vi |
|---|---|
| Danh sách | Mới nhất ở trên. Thông báo chưa đọc in đậm, chấm tròn đặc tô màu theo mức độ; đã đọc thì chữ nhạt, chấm rỗng |
| Bấm vào một thông báo | Đánh dấu thông báo đó đã đọc |
| Nút "Đánh dấu đã đọc tất cả" | Đọc hết; nút mờ đi khi không còn gì chưa đọc |
| Dòng "Hiện thêm N thông báo cũ hơn…" | Bảng vẽ 50 thông báo mỗi lượt; bấm để xem tiếp, vị trí đang xem được giữ nguyên |
| Đóng bảng | Bấm ✕, bấm ra ngoài bảng, nhấn `Esc`, hoặc đổi trang |
| Cửa sổ đang ẩn dưới khay hệ thống / thu nhỏ | Có thông báo mới thì hiện bong bóng cạnh biểu tượng khay |
| Đăng xuất | Chuông trống: người đăng nhập sau không thấy thông báo của người trước |
| Đăng nhập lại | Thông báo của tài khoản trong 30 ngày gần đây hiện lại, giữ nguyên trạng thái đã đọc |

Hai điều cần biết trước khi dùng:

- **Thông báo được lưu theo tài khoản, tối đa 30 ngày.** Thoát phần mềm, đổi máy, thông báo vẫn còn; quá 30 ngày thì
  tự xóa. Chuông hiện tối đa 200 thông báo mới nhất. Việc lưu cần bảng `dbo.UserNotifications` trong CSDL; chưa có
  bảng thì thông báo chỉ nằm trong bộ nhớ và mất khi thoát (mục 4). Việc nào cần lưu vết lâu hơn 30 ngày, hãy ghi
  thêm vào log hoặc bảng nghiệp vụ của bạn.
- **Chuông không thay cho hộp thoại lỗi.** Việc người dùng đang chờ ngay trước mắt (bấm "Lưu" mà lỗi) vẫn báo bằng
  `self.show_error(...)`. Chuông dành cho việc chạy nền, xong lúc nào không biết trước: xuất báo cáo, đồng bộ, tác vụ
  hẹn giờ, tin từ máy chủ.

---

## 2. Kiến trúc: một kho, nhiều nguồn

Thiết kế tách hai phần không biết gì về nhau:

- **Kho** (`NotificationCenter`): danh sách thông báo dùng chung, an toàn với nhiều luồng. Ai cũng ghi vào được.
- **Chuông** (`NotificationBell`): chỉ **đọc** kho và vẽ. Thông báo đến từ đâu, chuông không cần biết.

```mermaid
flowchart LR
    subgraph APP["Phần mềm (một tiến trình)"]
        direction LR
        PAGE["Trang bất kỳ<br/>context.notifications.add()"]
        SCHED["Bộ lập lịch<br/>tác vụ lỗi hoặc lỡ giờ"]
        SRC["NotificationServerSource<br/>luồng nền"]
        NOTICES["app_notices<br/>thông báo phần mềm tự tạo"]
        CENTER[("NotificationCenter<br/>kho trong bộ nhớ")]
        STORE["NotificationStore<br/>luồng nền"]
        BELL["NotificationBell<br/>chuông và bảng"]
        TRAY["Khay hệ thống<br/>bong bóng"]
    end
    API["API Server<br/>cổng 8000"]
    WS["Notification Server<br/>cổng 1234, đường dẫn /noti"]
    DB[("SQL Server<br/>dbo.UserNotifications")]

    PAGE -->|add| CENTER
    SCHED --> NOTICES
    NOTICES -->|add| CENTER
    CENTER <-->|"nạp lại, ghi thay đổi"| STORE
    STORE <-->|"đọc, ghi, xóa dòng quá 30 ngày"| DB
    PAGE -->|"db.send_notification: gửi cho tài khoản khác"| DB
    SRC -->|"replace_source, add"| CENTER
    CENTER -->|subscribe| BELL
    BELL -->|"thông báo mới, cửa sổ đang ẩn"| TRAY
    SRC <-->|"HTTP: đăng nhập, lịch sử, đã đọc, xin vé"| API
    SRC <-->|"WebSocket: sự kiện mới"| WS
```

| Thành phần | Tệp | Vai trò |
|---|---|---|
| `Notification` | [`src/services/notification_service.py`](../src/services/notification_service.py) | Một thông báo (bất biến) |
| `NotificationCenter` | cùng tệp | Kho dùng chung; phát sự kiện cho nơi đã `subscribe()` |
| `NotificationServerSettings` / `Client` / `Source` | cùng tệp | Cấu hình, lời gọi API, luồng nền lấy thông báo từ Notification Server |
| `NotificationStore` | [`src/services/notification_store.py`](../src/services/notification_store.py) | Luồng nền nối kho với bảng `dbo.UserNotifications`: nạp lại, ghi thay đổi, nhận thông báo máy khác ghi, xóa dòng quá hạn |
| `Notice`, `UpdateJournal`, các hàm `*_notice()` | [`src/services/app_notices.py`](../src/services/app_notices.py) | Nội dung các thông báo phần mềm tự tạo (mục 5) |
| `save_notification`, `send_notification`... | [`src/services/database_service.py`](../src/services/database_service.py) | Các câu lệnh đọc, ghi bảng `dbo.UserNotifications` |
| `NotificationBell`, `NotificationPanel` | [`src/gui/notification_bell.py`](../src/gui/notification_bell.py) | Nút chuông, huy hiệu, bảng danh sách |
| `TopBar` | [`src/gui/top_bar.py`](../src/gui/top_bar.py) | Thanh trên cùng: tên trang, tài khoản, chuông |
| Ghép nối | [`src/main.py`](../src/main.py) | Tạo kho, đưa vào `AppContext`; sau đăng nhập bật việc lưu và nguồn máy chủ, tắt khi đăng xuất |

Chưa cấu hình Notification Server thì bỏ hai ô bên phải: chuông vẫn chạy với thông báo do phần mềm tự tạo. CSDL chưa
có bảng `dbo.UserNotifications` thì bỏ ô SQL Server: thông báo chỉ nằm trong bộ nhớ.

---

## 3. Báo cho người dùng từ mã của bạn

### 3.1. Một dòng là đủ

Trong một trang (lớp kế thừa `BasePage`, có khai báo tham số `app_context`):

```python
self.context.notifications.add("Xuất báo cáo xong", "Tệp nằm ở D:\\BaoCao\\thang_12.xlsx", severity="success")
```

- **Gọi được từ mọi luồng.** Đang ở trong hàm chạy nền của `run_async(...)` cũng gọi thẳng, không cần `self.ui(...)`.
  Kho tự khóa dữ liệu; chuông tự chuyển việc vẽ về luồng giao diện.
- Huy hiệu tăng ngay. Nếu cửa sổ đang ẩn dưới khay, người dùng thấy thêm bong bóng.

Ví dụ đầy đủ, báo cả khi thành công lẫn thất bại của một việc chạy nền:

```python
def export_report(self):
    self.run_async(self._write_report_file,            # chạy ở luồng nền
                   on_success=self._on_exported, on_error=self._on_export_failed)

def _on_exported(self, path):
    self.context.notifications.add("Xuất báo cáo xong", f"Tệp nằm ở {path}", severity="success", kind="report")

def _on_export_failed(self, error):
    self.context.notifications.add("Xuất báo cáo thất bại", str(error), severity="error", kind="report")
```

### 3.2. Các tham số của `add()`

```python
add(title, body="", *, severity="info", kind="", notification_id=None, created_at=None, read=False, source="local",
    persist=True)
```

| Tham số | Ý nghĩa |
|---|---|
| `title` | Dòng tiêu đề (in đậm khi chưa đọc). Nên ngắn, nói ngay việc gì |
| `body` | Nội dung chi tiết, có thể nhiều dòng |
| `severity` | Màu của chấm tròn, xem bảng dưới. Giá trị lạ được coi là `info` |
| `kind` | Nhãn tự đặt để phân loại (`"report"`, `"scheduler"`...). Chuông không dùng; dành cho mã của bạn lọc |
| `notification_id` | Mã riêng, tối đa 128 ký tự. Bỏ trống thì kho tự sinh một mã ngẫu nhiên. **Truyền lại cùng một mã để cập nhật thông báo cũ** thay vì thêm dòng mới |
| `created_at` | Thời điểm (giờ của máy). Bỏ trống = bây giờ |
| `read` | `True` nếu muốn thêm vào ở trạng thái đã đọc (không tăng huy hiệu) |
| `source` | Nguồn của thông báo. Giữ mặc định `"local"` trừ khi bạn viết nguồn riêng (mục 9) |
| `persist` | `False` = chỉ nằm trong bộ nhớ, không ghi vào CSDL. Dùng cho tin chỉ có nghĩa trong lần chạy này (tiến độ một việc đang chạy, lời nhắc gắn với máy này) |

Hàm trả về đối tượng `Notification` vừa lưu.

| `severity` | Màu chấm | Dùng khi |
|---|---|---|
| `info` | Xanh dương | Tin thường: có bản ghi mới, có người vừa gửi yêu cầu |
| `success` | Xanh lá | Một việc chạy nền đã xong tốt |
| `warning` | Cam | Cần để ý nhưng chưa hỏng: ổ đĩa sắp đầy, tác vụ bị lỡ giờ |
| `error` | Đỏ | Một việc thất bại |
| `critical` | Đỏ đậm | Sự cố cần xử lý ngay |

**Cập nhật thay vì thêm mới.** Một việc báo nhiều lần (tiến độ, trạng thái của cùng một đơn hàng) nên dùng mã cố định:

```python
center = self.context.notifications
center.add("Đang đồng bộ kho", "Đã xong 3/10 chi nhánh", notification_id="sync.inventory")
# ... lát sau: cùng mã -> thay nội dung của chính dòng đó, không sinh dòng thứ hai
center.add("Đồng bộ kho xong", "10/10 chi nhánh", severity="success", notification_id="sync.inventory")
```

Thông báo người dùng đã đọc mà được cập nhật thì vẫn ở trạng thái đã đọc.

**Sự việc có thể lặp lại thì phải có mã cố định.** Một cảnh báo được kiểm tra mỗi giờ mà không truyền
`notification_id` sẽ sinh 24 dòng mỗi ngày, và cả 24 dòng được lưu 30 ngày. Ghép mã từ tên việc, đối tượng và ngày,
ví dụ `f"inventory.low.{date.today():%Y%m%d}.{item_code}"`: cả ngày chỉ có một dòng cho mỗi mặt hàng.

### 3.3. Từ một tác vụ tự động

Hàm của tác vụ (khai báo trong `schedule_work/builtin_tasks.py`) nhận `ctx`; kho thông báo nằm ở `ctx.app_context`:

```python
def sync_inventory(ctx):
    count = do_sync(ctx.database)
    center = getattr(ctx.app_context, "notifications", None)   # None khi chạy thử tác vụ ngoài phần mềm
    if center is not None:
        center.add("Đồng bộ kho xong", f"{count} mặt hàng", severity="success", kind="inventory")
    return f"Đã đồng bộ {count} mặt hàng"
```

Bạn **không cần** tự báo khi tác vụ lỗi: `main.py` đã nghe bộ lập lịch và tự thêm thông báo "Tác vụ tự động lỗi: ..."
hoặc "Tác vụ tự động bị lỡ giờ chạy: ..." (mỗi tác vụ nhiều nhất một dòng mỗi loại mỗi ngày). Hai loại này chỉ hiện
cho người mở được trang "Lập lịch" (mặc định là Admin); người dùng thường không nhận, vì nội dung lỗi có thể chứa tên
máy chủ, đường dẫn, và họ cũng không xử lý được.

Cũng đừng báo mỗi lần tác vụ chạy **thành công**: tác vụ chạy hằng giờ sẽ lấp đầy chuông. Ví dụ trên chỉ hợp với việc
chạy thưa mà người dùng đang chờ kết quả.

### 3.4. Các hàm khác của kho

| Hàm / thuộc tính | Tác dụng |
|---|---|
| `items()` | Mọi thông báo còn trong hạn giữ, mới nhất trước |
| `unread_count` | Số chưa đọc (gồm cả phần máy chủ báo còn nhưng chưa tải về) |
| `mark_read(notification_id, source=None)` | Đánh dấu đã đọc một thông báo; trả `True` nếu có thay đổi |
| `mark_all_read()` | Đọc hết; trả số thông báo vừa đổi trạng thái |
| `clear(source=None)` | Xóa thông báo của một nguồn (`None` = tất cả) |
| `status` | `(trạng thái, chi tiết)` của nguồn máy chủ, xem mục 7.3 |
| `subscribe(listener)` | Đăng ký hàm nhận sự kiện; trả về hàm để hủy đăng ký |

`subscribe()` dùng khi bạn muốn một widget riêng phản ứng với thông báo (ví dụ một trang "Nhật ký thông báo"):

```python
from services.notification_service import EVENT_ADDED

def on_show(self):
    self._stop_listening = self.context.notifications.subscribe(self._on_notification_event)

def _on_notification_event(self, event, notification):
    # Hàm này chạy trên LUỒNG VỪA GHI KHO (có thể là luồng nền): không chạm widget ở đây
    if event == EVENT_ADDED and notification.kind == "inventory":
        self.ui(self.reload)                 # chuyển về luồng giao diện rồi mới vẽ

def cleanup(self):
    if getattr(self, "_stop_listening", None):
        self._stop_listening()               # không hủy đăng ký thì trang đã đóng vẫn bị gọi
    super().cleanup()
```

| Sự kiện | Khi nào | Tham số thứ hai |
|---|---|---|
| `EVENT_ADDED` (`"added"`) | Có thông báo mới | Thông báo đó |
| `EVENT_READ` (`"read"`) | Người dùng vừa đánh dấu đã đọc một thông báo | Thông báo đó |
| `EVENT_READ_ALL` (`"read_all"`) | Vừa đánh dấu đã đọc tất cả | `None` |
| `EVENT_RESET` (`"reset"`) | Danh sách đổi nhiều (đồng bộ lại, nạp lịch sử, xóa, cập nhật nội dung): hãy vẽ lại toàn bộ | `None` |
| `EVENT_STATUS` (`"status"`) | Trạng thái kết nối máy chủ thay đổi | `None` |

### 3.5. Gửi cho tài khoản khác

`notifications.add(...)` chỉ báo cho người đang đăng nhập trên máy này. Muốn báo cho **người khác** (kể cả người
chưa mở phần mềm), ghi thẳng vào bảng thông báo bằng dịch vụ CSDL:

```python
def approve_request(self, request):
    def work():
        result = self.db.approve_request(request.id)                 # hàm nghiệp vụ của bạn
        if result["success"]:
            self.db.send_notification(
                "Yêu cầu của bạn đã được duyệt", f"Yêu cầu số {request.id} được duyệt lúc {datetime.now():%H:%M}.",
                email=request.owner_email, severity="success", kind="request",
                source_id=f"request.approved.{request.id}")
        return result

    self.run_async(work, on_success=self._on_approved, loading=True)
```

| Tham số | Ý nghĩa |
|---|---|
| `email=...` | Một tài khoản |
| `permission=PERMISSION["ADMIN"]` | Mọi tài khoản có quyền đó |
| `everyone=True` | Mọi tài khoản |
| `source_id` | Mã cố định của sự việc. Người nhận đã có thông báo cùng mã thì **không gửi lại**: hai máy cùng báo một việc không sinh hai dòng. Bỏ trống thì mỗi lần gọi là một thông báo mới |
| `severity`, `kind` | Như `add()` |

Chỉ định đúng **một** trong ba nhóm người nhận; chỉ tài khoản đang được kích hoạt mới nhận. Hàm truy vấn CSDL nên
phải gọi trong luồng nền (`run_async`). Người nhận đang mở phần mềm thấy thông báo sau tối đa 30 giây; cần có bảng
`dbo.UserNotifications` (mục 4).

Việc đã được giải quyết thì thông báo không còn cần đọc nữa. Đánh dấu đã đọc cho mọi người nhận:

```python
self.db.resolve_notifications(f"request.pending.{request.id}")
```

---

## 4. Thông báo được lưu ở đâu và trong bao lâu

Kho thông báo nằm trong bộ nhớ, nhưng phần mềm **ghi mọi thông báo xuống CSDL theo từng tài khoản** và nạp lại ở
lần đăng nhập sau. Bạn không phải làm gì thêm: cứ `notifications.add(...)` như mục 3.

### 4.1. Bảng `dbo.UserNotifications`

Tạo bằng [`docs/database/08_table_user_notifications.sql`](database/08_table_user_notifications.sql) (chạy một lần bằng
SSMS, chạy lại được). Mỗi dòng là một thông báo của một tài khoản:

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| `NotificationId` | `BIGINT IDENTITY` | Khóa chính; tăng dần nên phần mềm biết dòng nào là mới |
| `UserId` | `VARCHAR(16)` | Người nhận. Khóa ngoại tới `Users`, `ON DELETE CASCADE`: xóa tài khoản thì thông báo của tài khoản đó tự xóa |
| `Source` | `NVARCHAR(32)` | Nguồn: `local` (phần mềm tạo), `server` (Notification Server), hoặc tên nguồn riêng của bạn |
| `SourceId` | `NVARCHAR(128)` | Mã thông báo trong nguồn. `(UserId, Source, SourceId)` là duy nhất: cùng một sự việc không thành hai dòng |
| `Title`, `Body` | `NVARCHAR(200)`, `NVARCHAR(2000)` | Tiêu đề, nội dung (dài hơn thì bị cắt khi lưu) |
| `Severity`, `Kind` | `NVARCHAR(16)`, `NVARCHAR(64)` | Mức độ (`info`, `success`, `warning`, `error`, `critical`) và nhãn phân loại |
| `CreatedAt` | `DATETIME2` | Thời điểm tạo, giờ UTC. Dòng cũ hơn 30 ngày bị xóa |
| `ReadAt` | `DATETIME2`, cho phép `NULL` | Thời điểm đánh dấu đã đọc; `NULL` = chưa đọc |

Tài khoản SQL của phần mềm cần `SELECT`, `INSERT`, `UPDATE`, `DELETE` trên bảng này. Tài khoản tạo bằng
`30_create_login_and_user.sql` đã có sẵn (thuộc `db_datareader` và `db_datawriter`).

### 4.2. Việc gì xảy ra lúc nào

Lớp [`NotificationStore`](../src/services/notification_store.py) chạy ở một luồng nền trong lúc có người đăng nhập.
`main.py` tự bật và tắt nó; trang không gọi lớp này.

```mermaid
sequenceDiagram
    autonumber
    participant P as Trang hoặc tác vụ
    participant C as Kho (bộ nhớ)
    participant S as NotificationStore
    participant D as dbo.UserNotifications
    participant M as Máy khác, cùng tài khoản

    Note over S,D: Đăng nhập
    S->>D: đọc thông báo 30 ngày gần đây của tài khoản
    D-->>S: tối đa 200 dòng
    S->>C: restore (không dội bong bóng)
    S->>D: xóa dòng quá 30 ngày
    P->>C: add("Xuất báo cáo xong")
    C-->>S: kho vừa đổi
    S->>D: ghi dòng mới
    Note over C: người dùng bấm "đã đọc"
    C-->>S: kho vừa đổi
    S->>D: ghi ReadAt
    M->>D: ghi một thông báo, hoặc đánh dấu đã đọc
    loop 30 giây một lần
        S->>D: có gì mới từ lần hỏi trước?
        D-->>S: dòng mới, dòng vừa được đọc
        S->>C: add hoặc mark_read
    end
    Note over S,D: Đăng xuất hoặc thoát
    S->>D: ghi nốt phần chưa lưu
```

| Lúc | Phần mềm làm gì |
|---|---|
| Đăng nhập | Nạp thông báo còn hạn của tài khoản vào chuông. Thông báo cũ nạp lại **không** dội bong bóng ở khay |
| Có thông báo mới, nội dung đổi, bấm "đã đọc" | Ghi phần thay đổi xuống CSDL sau khoảng 0,2 giây (gom nhiều thay đổi liền nhau vào một lượt) |
| Mỗi 30 giây | Hỏi CSDL phần thay đổi do máy khác ghi: thông báo người khác gửi tới (mục 3.5), thông báo đã đọc ở máy khác |
| Mỗi 10 phút | Đọc lại toàn bộ thông báo còn hạn của tài khoản để bù phần lượt hỏi nhanh có thể bỏ sót |
| Lúc đăng nhập và mỗi 24 giờ | Xóa dòng quá hạn giữ, của mọi tài khoản, mỗi lượt tối đa 5000 dòng |
| Đăng xuất | Ghi nốt phần chưa lưu ở luồng nền rồi xóa thông báo khỏi chuông |
| Thoát phần mềm | Chờ tối đa 1,5 giây để ghi nốt phần chưa lưu |

### 4.3. Các quy tắc

- **Giữ tối đa 30 ngày.** Hằng số `NOTIFICATION_KEEP_DAYS` trong [`src/utils/constants.py`](../src/utils/constants.py).
  Chuông không hiện thông báo quá hạn kể cả khi phần mềm mở liên tục nhiều tuần, và dòng quá hạn bị xóa khỏi CSDL.
  Không cần tạo tác vụ dọn dẹp riêng.
- **Chuông hiện tối đa 200 thông báo** (`NOTIFICATION_MAX_ITEMS`), cũ nhất bị bỏ khỏi chuông trước. Dòng trong CSDL
  vẫn còn tới khi quá hạn.
- **Đã đọc thì không quay lại chưa đọc.** Đọc ở máy nào cũng tính; máy khác thấy sau tối đa 30 giây.
- **Thông báo từ Notification Server cũng được lưu** (cột `Source` = `server`). Máy chủ chỉ trả 50 thông báo gần nhất
  và tự xóa thông báo hết hạn của nó; chuông vẫn giữ những thông báo đã từng nhận làm lịch sử, tới khi quá 30 ngày.
- **Tin chỉ có nghĩa trong lần chạy này thì đừng lưu**: thêm `persist=False` (mục 3.2).
- **Mỗi tài khoản một danh sách.** Đăng xuất là chuông trống; người đăng nhập sau chỉ thấy thông báo của mình.

### 4.4. Chưa chạy script 08, hoặc mất kết nối CSDL

Bảng `UserNotifications` là **tùy chọn**. Phần mềm không dừng lại vì thiếu nó:

| Tình huống | Hành vi |
|---|---|
| CSDL chưa có bảng, hoặc tài khoản SQL chưa có quyền trên bảng | Chuông chạy như trước đây, thông báo chỉ nằm trong bộ nhớ. Log có **một** dòng cảnh báo nêu tên script cần chạy. Phần mềm thử lại sau 10 phút, nên chạy script xong không phải mở lại phần mềm |
| Mất kết nối CSDL giữa chừng | Thông báo vẫn hiện ở chuông. Phần chưa ghi được sẽ ghi khi nối lại (thử lại sau 30 giây, thưa dần tới 5 phút). Thoát phần mềm trước khi nối lại thì phần đó mất |
| `db.send_notification(...)` khi chưa có bảng | Trả `success=False`, `code="NOTIFICATIONS_UNAVAILABLE"`; không ném lỗi |

### 4.5. Giới hạn cần biết

- Thông báo do máy khác ghi tới chậm tối đa 30 giây (`NOTIFICATION_DB_POLL_SECONDS`). Cần tức thời thì dùng
  Notification Server (mục 6).
- Hai máy cùng một tài khoản cùng sửa **nội dung** của một thông báo: máy kia thấy nội dung mới ở lượt đọc lại toàn bộ
  (tối đa 10 phút) hoặc lần đăng nhập sau.
- Bảng không lưu ai đã gửi thông báo. Cần lưu vết thì ghi thêm vào log hoặc bảng nghiệp vụ của bạn.

---

## 5. Thông báo phần mềm tự tạo

Mẫu chỉ tự báo **năm** việc. Mỗi việc đều thỏa hai điều kiện: người nhận cần biết hoặc phải làm gì đó sau khi đọc,
và một sự việc chỉ sinh một thông báo. Tất cả nằm trong [`src/services/app_notices.py`](../src/services/app_notices.py).

| Thông báo | Khi nào | Ai nhận | Chống báo lặp |
|---|---|---|---|
| **Phần mềm đã cập nhật lên phiên bản X** (xanh lá) | Lần đăng nhập đầu tiên sau khi Updater cài bản mới trên máy đó, trong vòng 7 ngày | Người đăng nhập trên máy vừa cập nhật | Mỗi tài khoản một lần cho mỗi máy và mỗi phiên bản |
| **Có bản cập nhật đang chờ cài** (xanh dương) | Bản mới đã tải xong hơn 24 giờ mà phần mềm chưa thoát (nằm dưới khay nhiều ngày) | Người đang đăng nhập | Một dòng cho mỗi phiên bản; không lưu vào CSDL |
| **Tài khoản mới chờ kích hoạt** (xanh dương) | Có người vừa tự đăng ký (bằng email, Google hoặc Facebook) và tài khoản chưa dùng được | Mọi quản trị viên đang được kích hoạt | Một dòng cho mỗi tài khoản đăng ký; khi một quản trị viên kích hoạt xong, dòng này thành "đã đọc" với mọi quản trị viên khác |
| **Đăng nhập trên thiết bị mới** (cam) | Đăng nhập thật (không phải tự đăng nhập lại bằng phiên đã ghi nhớ) trên máy chưa có trong lịch sử đăng nhập của tài khoản | Chủ tài khoản | Một dòng cho mỗi máy; lần đăng nhập đầu tiên của tài khoản thì không báo |
| **Tác vụ tự động lỗi / bị lỡ giờ chạy** (đỏ / cam) | Bộ lập lịch báo một tác vụ lỗi hoặc không chạy đúng giờ | Người đang đăng nhập mở được trang "Lập lịch" (mặc định là Admin) | Mỗi tác vụ một dòng lỗi và một dòng lỡ giờ **mỗi ngày**; lỗi lặp lại trong ngày chỉ cập nhật nội dung dòng đó |

Chi tiết từng loại:

- **Đã cập nhật.** Updater thay tệp xong là xóa gói chờ cài, không để lại gì cho phần mềm đọc. Vì vậy mỗi lần khởi
  động phần mềm so phiên bản đang chạy với phiên bản của lần chạy trước, ghi trong `update_journal.json` (thư mục dữ
  liệu của người dùng Windows, lớp `UpdateJournal`). Nội dung thông báo có tên máy, phiên bản cũ, phiên bản mới và
  phần "Nội dung thay đổi" lấy từ ghi chú phát hành (`notes` trong `update_app/publish_settings.json`), được phần mềm
  nhớ lại từ lúc tải gói. Lần chạy đầu tiên trên một máy và việc quay về bản cũ hơn thì không báo.
- **Chờ cài.** Bản thường chỉ được cài khi phần mềm thoát. Thông báo nhắc người dùng thoát hẳn phần mềm (bấm chuột
  phải vào biểu tượng ở khay, chọn "Đóng chương trình"). Bản vá khẩn (`force_restart`) có luồng báo riêng, không dùng
  thông báo này.
- **Tài khoản chờ kích hoạt.** Máy của người đăng ký ghi thẳng thông báo cho các quản trị viên bằng
  `db.send_notification(...)`. Quản trị viên đang mở phần mềm thấy sau tối đa 30 giây (có bong bóng nếu cửa sổ đang
  ẩn); người chưa mở thấy ở lần đăng nhập sau. Thông báo chỉ dẫn tới Trang chủ, nút "Kích hoạt tài khoản".
- **Thiết bị mới.** Sau khi đăng nhập, phần mềm đọc lịch sử đăng nhập của chính tài khoản đó
  (`db.list_own_login_devices`) và so tên máy. Nội dung có tên máy, người dùng Windows, địa chỉ IP, giờ đăng nhập và
  việc cần làm nếu không phải mình: đổi mật khẩu bằng "Quên mật khẩu?" và báo quản trị viên. Thông báo được lưu theo
  tài khoản nên chủ tài khoản thấy nó cả trên máy quen của mình.
- **Tác vụ tự động.** Như trước đây, chỉ khác là không còn lặp: tác vụ chạy mỗi giờ mà lỗi suốt ngày chỉ có một dòng.

Những việc mẫu **cố ý không** báo: tác vụ tự động chạy thành công, mỗi lần đăng nhập, mỗi lần lưu dữ liệu. Chuông mà
ngày nào cũng đầy tin không cần đọc thì người dùng sẽ thôi nhìn chuông.

### 5.1. Thêm một thông báo của ứng dụng bạn

Việc xảy ra trong một trang và chỉ người đang dùng cần biết: gọi thẳng `notifications.add(...)` (mục 3). Việc thuộc
về cả ứng dụng (cảnh báo tồn kho, hạn nộp báo cáo...) thì viết thêm một hàm vào `app_notices.py`, cùng kiểu với các
hàm có sẵn:

```python
def low_stock_notice(item_code: str, item_name: str, quantity: int, today: Optional[date] = None) -> Notice:
    """Một mặt hàng xuống dưới mức tồn tối thiểu: mỗi mặt hàng một thông báo mỗi ngày."""
    day = (today or date.today()).strftime("%Y%m%d")
    return Notice(f"Sắp hết hàng: {item_name}", f"Mã {item_code} chỉ còn {quantity}. Mở trang \"Kho\" để đặt thêm.",
                  "warning", "inventory", _identifier("inventory.low", day, item_code))
```

Rồi gọi ở nơi sự việc xảy ra:

```python
low_stock_notice(code, name, quantity).add_to(self.context.notifications)                  # người đang đăng nhập
low_stock_notice(code, name, quantity).send(self.db, permission=PERMISSION["ADMIN"])      # mọi quản trị viên
```

Hàm `*_notice()` chỉ dựng nội dung, không đụng tới giao diện hay CSDL, nên kiểm thử được bằng vài dòng (xem
[`tests/test_app_notices.py`](../tests/test_app_notices.py)).

Ba câu hỏi trước khi thêm một thông báo:

1. Người nhận có làm gì khác đi sau khi đọc không? Không thì đừng thêm.
2. Sự việc có lặp lại không? Có thì mã thông báo phải cố định (kèm ngày, mã đối tượng) để không sinh dòng trùng.
3. Ai cần biết? Chỉ gửi cho người xử lý được việc đó.

### 5.2. Bỏ một thông báo có sẵn

Xóa lời gọi tương ứng: `_add_login_notices()` và `_remind_pending_update()` trong `main.py` (đã cập nhật, thiết bị
mới, chờ cài), `notify_new_account(...)` trong `gui/login_gui.py` và `services/auth_adapter.py` (tài khoản chờ kích
hoạt), `_on_scheduler_event()` trong `main.py` (tác vụ tự động).

---

## 6. Kết nối Notification Server

Dự án Notification Server gồm hai máy chủ mà phần mềm cần nói chuyện:

| Máy chủ | Cổng mặc định | Phần mềm dùng để |
|---|---|---|
| API Server (FastAPI) | 8000 | Đăng nhập lấy JWT, tải lịch sử thông báo, báo "đã đọc", xin vé mở WebSocket |
| Notification Server | 1234, đường dẫn `/noti` | Giữ kết nối WebSocket, đẩy thông báo mới tới ngay khi có |

### 6.1. Chuẩn bị ở phía máy chủ

Nhờ quản trị viên Notification Server tạo **một tài khoản dịch vụ** cho phần mềm, có quyền `notification:subscribe`
(quyền nghe kênh `user`), và không có quyền quản trị nào khác.

> **Phần mềm đăng nhập máy chủ thông báo bằng MỘT tài khoản dùng chung.** Mọi người dùng phần mềm thấy cùng các
> thông báo gửi cho tài khoản đó (và các thông báo gửi cho tất cả), và trạng thái "đã đọc" cũng dùng chung. Cách
> này hợp với thông báo vận hành chung của cả bộ phận. Cần mỗi người một hộp thư riêng thì xem mục 9.3.

### 6.2. Khai báo thông số

Bảy giá trị, đều đọc qua `services.secret_store.get_secret()`, tức là theo thứ tự ưu tiên: biến môi trường / tệp
`.env` → kho của người dùng → kho của máy → nhúng trong exe (xem [HUONG_DAN_KHOA_BI_MAT.md](HUONG_DAN_KHOA_BI_MAT.md)).

| Tên | Bắt buộc | Ví dụ | Ý nghĩa |
|---|---|---|---|
| `NOTIFICATION_API_URL` | Có | `http://192.168.1.50:8000` | Địa chỉ API Server. Để trống = không kết nối |
| `NOTIFICATION_USERNAME` | Có | `app_thong_bao` | Tài khoản dịch vụ |
| `NOTIFICATION_PASSWORD` | Có | | Mật khẩu của tài khoản đó |
| `NOTIFICATION_WS_URL` | Không | `ws://192.168.1.50:1234/noti` | Địa chỉ Notification Server. Bỏ trống = chỉ hỏi định kỳ, không nhận tức thời |
| `NOTIFICATION_POLL_SECONDS` | Không | `30` | Số giây giữa hai lần hỏi khi không có WebSocket (tối thiểu 5) |
| `NOTIFICATION_TIMEOUT` | Không | `10` | Số giây chờ máy chủ trả lời (tối thiểu 2) |
| `NOTIFICATION_VERIFY_TLS` | Không | `1` | `0` = chấp nhận chứng chỉ tự ký cho `https://` và `wss://`; chỉ dùng trong mạng nội bộ |

Lưu ý khi điền địa chỉ: `NOTIFICATION_WS_URL` dừng ở `/noti`; phần mềm tự nối thêm `/ws/events`. Dấu `/` thừa ở cuối
cả hai địa chỉ được tự bỏ.

**Lúc phát triển** — ghi vào tệp `.env` ở gốc dự án (tệp này không lên git; mẫu nằm trong `.env.example`):

```ini
NOTIFICATION_API_URL=http://192.168.1.50:8000
NOTIFICATION_WS_URL=ws://192.168.1.50:1234/noti
NOTIFICATION_USERNAME=app_thong_bao
NOTIFICATION_PASSWORD=mat-khau-cua-tai-khoan-dich-vu
```

**Khi phát hành** — người dùng cuối không có `.env`. Chọn một trong hai cách, chi tiết ở
[HUONG_DAN_KHOA_BI_MAT.md](HUONG_DAN_KHOA_BI_MAT.md) (mục 6 và mục 8):

| Cách | Làm thế nào | Hợp khi |
|---|---|---|
| Nhúng vào exe | Mở `tools/embed_secrets.py`, bỏ dấu `#` trước bốn dòng `NOTIFICATION_...` trong `SECRET_NAMES`, chạy tệp, rồi đóng gói exe | Muốn người dùng tải exe về là dùng |
| Cấp cho từng máy | `TenApp.exe --provision-secrets D:\secrets_provision.json` (chạy bằng quyền Administrator, một lần mỗi máy) | Không muốn mật khẩu nằm trong exe |

### 6.3. Kiểm tra trước khi mở phần mềm

```powershell
cd src
python -m services.notification_service
```

Lệnh in ra mỗi giá trị đang lấy **từ nguồn nào** (không in giá trị; giá trị chưa có ở đâu thì ghi
`CHƯA ĐƯỢC CẤP`), rồi thử đăng nhập và tải lịch sử:

```text
  NOTIFICATION_API_URL     biến môi trường / tệp .env
  NOTIFICATION_WS_URL      biến môi trường / tệp .env
  NOTIFICATION_USERNAME    nhúng trong chương trình (làm rối)
  NOTIFICATION_PASSWORD    nhúng trong chương trình (làm rối)
Kết nối được http://192.168.1.50:8000: 12 thông báo, 3 chưa đọc.
Nhận tức thời (WebSocket): có
```

| Dòng cuối in ra | Nghĩa là |
|---|---|
| `CHƯA DÙNG ĐƯỢC: Chưa khai báo NOTIFICATION_...` | Thiếu giá trị bắt buộc được nêu tên |
| `LỖI: Không kết nối được máy chủ thông báo (...)` | Sai địa chỉ, máy chủ chưa chạy, hoặc tường lửa chặn cổng 8000 |
| `LỖI: Máy chủ thông báo từ chối tài khoản đã cấu hình` | Sai tên đăng nhập hoặc mật khẩu |
| `LỖI: Không thấy API đăng nhập ... (kiểm tra NOTIFICATION_API_URL)` | Địa chỉ trỏ nhầm sang dịch vụ khác, hoặc thừa đường dẫn |
| `Nhận tức thời (WebSocket): không - sẽ hỏi định kỳ` | Chưa khai báo `NOTIFICATION_WS_URL`, hoặc chưa cài thư viện `websockets` |

Lệnh này chỉ thử phần API. Đường WebSocket được thử khi mở phần mềm: xem dòng trạng thái trong bảng thông báo (mục 7.3).

### 6.4. Thư viện `websockets`

Nhận tức thời cần thư viện `websockets` (đã có trong `requirements.txt`). Thiếu thư viện thì phần mềm không lỗi: nó
tự chuyển sang hỏi định kỳ. PyInstaller tự đưa thư viện vào exe, không cần khai báo thêm.

---

## 7. Bên trong: nguồn máy chủ chạy thế nào

### 7.1. Vòng đời

- **Đăng nhập phần mềm xong** → `main.py` gọi `_start_notifications()`: bật việc lưu thông báo (mục 4), rồi đọc thông
  số, tạo một `NotificationServerSource` và bật luồng nền tên `NotificationSource`. Thiếu thông số thì không bật nguồn
  máy chủ, chỉ ghi một dòng vào log.
- **Đăng xuất hoặc thoát** → `_stop_notifications()` dừng việc lưu trước (ghi nốt phần chưa lưu), rồi dừng luồng của
  nguồn máy chủ và xóa thông báo khỏi kho. Việc dừng không chờ mạng nên giao diện không khựng; từ lúc đó các luồng cũ
  không ghi được gì vào kho nữa.
- Mỗi lần đăng nhập tạo một đối tượng nguồn mới. Đối tượng đã `stop()` không chạy lại được.

### 7.2. Trình tự làm việc

```mermaid
sequenceDiagram
    autonumber
    participant U as Người dùng
    participant B as Chuông và kho
    participant S as Luồng nền
    participant A as API Server
    participant W as Notification Server

    S->>A: POST /auth/login (tài khoản dịch vụ)
    A-->>S: JWT
    S->>A: GET /notifications/feed?limit=50
    A-->>S: lịch sử và số chưa đọc
    S->>B: replace_source (cập nhật phần của máy chủ)
    S->>A: POST /notifications/ws-ticket?channel=user
    A-->>S: vé dùng một lần
    S->>W: mở WebSocket /ws/events (vé, con trỏ)
    W-->>S: connected
    loop Trong lúc đang nối
        W-->>S: thông báo mới
        S->>B: add
        B-->>U: huy hiệu tăng, bong bóng nếu cửa sổ đang ẩn
        W-->>S: heartbeat (15 giây một lần khi không có tin)
    end
    U->>B: bấm vào một thông báo
    B->>S: xếp việc "đã đọc"
    S->>A: POST /notifications/{id}/read
```

Những điểm đáng biết:

- **JWT hết hạn** (máy chủ trả 401): luồng tự đăng nhập lại và gọi lại đúng một lần. Bạn không phải làm gì.
- **Lịch sử lấy qua API, tin mới lấy qua WebSocket.** Lần nối đầu, con trỏ được đặt là "bây giờ" theo đồng hồ của
  **máy chủ** (đọc từ tiêu đề `Date` của phản hồi HTTP), lùi 5 giây. Đồng hồ máy người dùng chạy sai cũng không làm
  lỡ thông báo; tin trùng với lịch sử được kho gộp theo mã.
- **Tự sửa sai.** Đang nối WebSocket, cứ 5 phút luồng vẫn tải lại lịch sử một lần. Vừa nối lại xong, hoặc máy chủ báo
  `replay_incomplete` (lỡ quá nhiều sự kiện), cũng tải lại ngay.
- **Mất kết nối im lặng.** Máy chủ gửi nhịp tim 15 giây một lần; im quá 60 giây thì luồng coi là đứt và nối lại.
- **"Đã đọc" không bị mất.** Bấm đã đọc có hiệu lực ngay trên màn hình rồi mới gửi lên máy chủ ở luồng nền. Gặp lỗi
  tạm thời (mất mạng, máy chủ lỗi 5xx) thì gửi lại, tối đa 3 lần; máy chủ đang từ chối tài khoản thì thao tác được giữ
  tới khi đăng nhập lại được. Bấm đúng lúc đang đồng bộ thì kết quả cũ từ máy chủ cũng không làm thông báo bật lại
  thành chưa đọc.

### 7.3. Dòng trạng thái trong bảng thông báo

| Dòng hiện trong bảng | Trạng thái | Ý nghĩa |
|---|---|---|
| Thông báo trong phần mềm (chưa nối máy chủ thông báo) | `off` | Chưa đủ thông số, hoặc chưa đăng nhập |
| Đang kết nối máy chủ thông báo… | `connecting` | Đang đăng nhập và tải lịch sử lần đầu |
| Đã nối máy chủ thông báo - nhận tức thời | `realtime` | Đang giữ WebSocket |
| Đã nối máy chủ thông báo - tự hỏi định kỳ | `polling` | API tốt nhưng không dùng WebSocket; hỏi lại mỗi `NOTIFICATION_POLL_SECONDS` giây |
| Chưa lấy được thông báo từ máy chủ: *lý do* | `error` | Không gọi được API hoặc sai tài khoản; đang tự thử lại |

### 7.4. Khi có sự cố, nguồn làm gì

```mermaid
stateDiagram-v2
    [*] --> connecting: đăng nhập phần mềm
    connecting --> realtime: API tốt, mở được WebSocket
    connecting --> polling: không có WS_URL hoặc thiếu thư viện
    connecting --> error: không gọi được API
    realtime --> polling: WebSocket hỏng, API vẫn tốt
    polling --> realtime: thử lại WebSocket thành công
    realtime --> error: API hỏng
    polling --> error: API hỏng
    error --> connecting: tự thử lại
    realtime --> [*]: đăng xuất hoặc thoát
    polling --> [*]: đăng xuất hoặc thoát
    error --> [*]: đăng xuất hoặc thoát
```

| Tình huống | Hiển thị | Thử lại |
|---|---|---|
| Mất mạng, API Server chưa chạy | `error` kèm lý do | Tăng dần 2, 4, 8... tối đa 60 giây (cộng thêm một khoảng ngẫu nhiên) |
| Sai tài khoản / mật khẩu | `error`: "từ chối tài khoản đã cấu hình" | 5 phút một lần. Bấm "đã đọc" không làm phần mềm thử lại sớm hơn, để tài khoản không bị máy chủ khóa |
| Chỉ WebSocket hỏng (sai `NOTIFICATION_WS_URL`, tường lửa chặn cổng 1234, lỗi chứng chỉ) | `polling`, **không báo lỗi đỏ** vì thông báo vẫn tới | Nối lại với thời gian chờ tăng dần; hỏng 3 lần liên tiếp mà chưa nhận được tin nào thì hỏi định kỳ trong 5 phút rồi mới thử WebSocket lại |
| Máy chủ từ chối hẳn WebSocket (mã đóng 4400, 4403: thiếu quyền `notification:subscribe`) | `polling` | Không thử WebSocket nữa cho tới lần đăng nhập sau |
| Vé hết hạn hoặc đã dùng (4401) | `polling` trong lúc chờ nối lại | Xin vé mới sau nửa giây |
| Máy chủ khởi động lại (1012) | `polling` trong lúc chờ nối lại | Sau 1–5 giây |
| Máy chủ quá tải, quá nhiều kết nối (1013, 4429) | `polling` trong lúc chờ nối lại | Sau 15–30 giây |

Mọi lỗi mạng đều được xử lý trong luồng nền. Nguồn thông báo không bao giờ làm sập hay làm treo phần mềm, và lỗi khi
khởi động nguồn không chặn việc đăng nhập.

---

## 8. Tùy chỉnh

| Muốn đổi | Sửa ở đâu |
|---|---|
| Số ngày giữ thông báo (30) | `NOTIFICATION_KEEP_DAYS` trong [`src/utils/constants.py`](../src/utils/constants.py). Áp dụng cho cả chuông lẫn việc xóa dòng cũ trong CSDL |
| Số thông báo tối đa hiện ở chuông (200) | `NOTIFICATION_MAX_ITEMS` trong `constants.py` |
| Chu kỳ hỏi CSDL về thông báo do máy khác ghi (30 giây) | `NOTIFICATION_DB_POLL_SECONDS` trong `constants.py` |
| Thông báo "đã cập nhật" còn hiện bao lâu sau khi cập nhật (7 ngày) | `UPDATE_NOTICE_DAYS` trong `constants.py` |
| Bản đã tải chờ bao lâu thì nhắc thoát phần mềm (24 giờ) | `UPDATE_PENDING_NOTICE_HOURS` trong `constants.py` |
| Chu kỳ hỏi Notification Server mặc định (30 giây) | `NOTIFICATION_POLL_SECONDS` trong `constants.py`; hoặc đặt riêng cho một nơi triển khai bằng giá trị cấu hình cùng tên |
| Tắt bong bóng ở khay khi cửa sổ đang ẩn | `NOTIFICATION_TOAST_WHEN_HIDDEN = False` trong `constants.py` |
| Kích thước bảng (400 × 480), số dòng mỗi lượt (50), ngưỡng "99+" | `PANEL_WIDTH`, `PANEL_HEIGHT`, `PAGE_SIZE`, `MAX_BADGE` ở đầu [`src/gui/notification_bell.py`](../src/gui/notification_bell.py) |
| Màu chấm theo mức độ, màu bảng | `SEVERITY_COLORS`, `PANEL_COLOR`... cùng tệp. Mỗi màu là một cặp (giao diện sáng, giao diện tối) |
| Câu chữ của dòng trạng thái | `STATUS_TEXT` cùng tệp |
| Hình chuông | `assets/images/navigation/notification_light.png` (dùng cho giao diện sáng) và `notification_dark.png` (giao diện tối) |
| Số thông báo tải mỗi lần đồng bộ (50) | `feed_limit` của `NotificationServerSettings` |
| Ai nhận thông báo "tác vụ tự động lỗi" | `required_permissions` của trang "Lập lịch" trong [`src/gui/navigation.py`](../src/gui/navigation.py) |
| Câu chữ, mức độ của thông báo phần mềm tự tạo | Các hàm `*_notice()` trong [`src/services/app_notices.py`](../src/services/app_notices.py) |

Muốn tự xử lý mỗi khi có thông báo mới (phát âm thanh, ghi log...), sửa `_on_new_notification()` trong `main.py`.
Hàm này chạy trên luồng giao diện và nhận đúng thông báo vừa tới. Thông báo cũ nạp lại lúc đăng nhập không đi qua
hàm này.

---

## 9. Viết một nguồn thông báo riêng

Nguồn là bất kỳ đối tượng nào có `start()` / `stop()` và ghi vào kho. Giao diện không phải sửa.

### 9.1. Hai cách ghi

| Hàm | Dùng khi | Hành vi |
|---|---|---|
| `center.add(..., source="ten_nguon")` | Nguồn đẩy **từng sự kiện** | Thêm một thông báo; trùng mã thì cập nhật |
| `center.replace_source("ten_nguon", danh_sách, unread_total=None, keep_missing=False)` | Nguồn đọc **cả danh sách** mỗi lượt | Thay toàn bộ thông báo của nguồn đó, giữ nguyên nguồn khác. Thông báo chưa đọc mới xuất hiện so với lượt trước được báo như thông báo mới (tối đa 3 lần báo mỗi lượt; lượt đầu tiên không báo để mở phần mềm không bị dội bong bóng) |

Tên nguồn (tối đa 32 ký tự) tách các nguồn khỏi nhau: hai nguồn được phép trùng mã thông báo, và
`clear("ten_nguon")` chỉ xóa phần của nguồn đó.

Hai lựa chọn cần quyết định cho nguồn của bạn:

- **`keep_missing`.** Mặc định `False`: thông báo mà danh sách mới không còn nhắc tới thì biến mất khỏi chuông (hợp
  với nguồn mà "không còn trong danh sách" nghĩa là việc đã xong). `True`: vẫn giữ làm lịch sử tới khi quá hạn giữ
  của kho; nguồn Notification Server có sẵn dùng cách này.
- **`persist`.** Thông báo của nguồn riêng cũng được ghi vào `dbo.UserNotifications` (cột `Source` = tên nguồn) như
  mọi thông báo khác. Nguồn đã có nơi lưu riêng và đọc lại được toàn bộ mỗi lượt thì tạo
  `Notification(..., persist=False)` để không lưu hai lần.

### 9.2. Ví dụ: đọc từ một bảng trong CSDL mỗi phút

```python
"""Nguồn thông báo đọc từ CSDL (ví dụ). Đặt ở src/services/inventory_notifications.py."""
import logging
import threading

from services.notification_service import EVENT_READ, SEVERITIES, Notification

logger = logging.getLogger(__name__)
SOURCE = "inventory"


class InventoryNotificationSource:
    def __init__(self, center, database, email, interval=60.0):
        self._center, self._database, self._email, self._interval = center, database, email, interval
        self._stop = threading.Event()
        self._thread = None
        self._unsubscribe = None

    def start(self):
        self._unsubscribe = self._center.subscribe(self._on_event)
        self._thread = threading.Thread(target=self._run, name="InventoryNotifications", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()                        # luồng tự thoát ở lượt chờ kế tiếp
        if self._unsubscribe:
            self._unsubscribe()
        self._center.clear(SOURCE)              # đăng xuất: người sau không thấy thông báo của người trước

    def _run(self):
        while not self._stop.is_set():
            try:
                result = self._database.get_inventory_alerts(self._email)       # hàm CSDL của bạn
                if result["success"] and not self._stop.is_set():
                    items = [Notification(notification_id=str(row["AlertId"]), title=row["Title"],
                                          body=row["Body"] or "",
                                          severity=row["Severity"] if row["Severity"] in SEVERITIES else "info",
                                          created_at=row["CreatedAt"], read=bool(row["IsRead"]), source=SOURCE,
                                          persist=False)     # bảng cảnh báo đã là nơi lưu, không ghi lần hai
                             for row in result["records"]]
                    self._center.replace_source(SOURCE, items)
            except Exception:  # pylint: disable=broad-except
                logger.exception("Không đọc được cảnh báo tồn kho")     # luồng nền không được chết vì một lần lỗi
            self._stop.wait(self._interval)

    def _on_event(self, event, notification):
        # Người dùng bấm "đã đọc" trên chuông -> ghi lại vào CSDL. Hàm này có thể chạy trên luồng giao diện,
        # nên không truy vấn CSDL trực tiếp ở đây: giao cho một luồng ngắn.
        if event == EVENT_READ and notification is not None and notification.source == SOURCE:
            threading.Thread(target=self._database.mark_inventory_alert_read,
                             args=(notification.notification_id,), daemon=True).start()
```

Ghép vào `main.py`, ngay cạnh nguồn máy chủ có sẵn:

```python
def _start_notifications(self):
    ...                                         # phần có sẵn của mẫu
    self._inventory_source = InventoryNotificationSource(
        self.notifications, self.database_service, self.current_auth.email)
    self._inventory_source.start()

def _stop_notifications(self, flush_timeout=0.0):
    ...                                         # phần có sẵn của mẫu
    source, self._inventory_source = getattr(self, "_inventory_source", None), None
    if source is not None:
        source.stop()
```

Ba quy tắc khi viết nguồn:

1. **Không chạm widget.** Nguồn chỉ gọi kho; kho và chuông tự lo việc vẽ.
2. **Dừng là dừng hẳn.** Sau `stop()` không được ghi thêm vào kho, nếu không thông báo của phiên trước lọt sang
   người đăng nhập sau. Ví dụ trên kiểm `self._stop.is_set()` ngay trước khi ghi; nguồn có sẵn của mẫu còn dùng thêm
   một khóa (`_gate`) để chặn tuyệt đối.
3. **Thời gian là giờ của máy, không kèm múi giờ.** CSDL lưu giờ UTC thì đổi trước khi đưa vào `created_at`
   (có sẵn hàm `parse_time()` cho chuỗi ISO).

### 9.3. Mỗi người dùng một hộp thư trên Notification Server

Mặc định mọi người dùng chung một tài khoản dịch vụ (mục 6.1). Nếu mỗi người dùng phần mềm có tài khoản riêng trên
Notification Server, thay cách tạo thông số trong `_start_notifications()`:

```python
from dataclasses import replace

settings = NotificationServerSettings.load()                    # vẫn lấy địa chỉ máy chủ từ cấu hình chung
settings = replace(settings, username=ten_dang_nhap_cua_nguoi_nay, password=mat_khau_cua_nguoi_nay)
```

Phần lấy tên đăng nhập và mật khẩu của từng người là việc của ứng dụng bạn (ví dụ lưu bằng
`secret_store.set_user_secret()`, mã hóa riêng cho từng tài khoản Windows). Mẫu không làm sẵn phần này.

---

## 10. Kiểm thử

| Tệp | Loại | Kiểm những gì |
|---|---|---|
| [`tests/test_notification_service.py`](../tests/test_notification_service.py) | Nhanh, không cần màn hình | Kho (thêm, đọc, giới hạn, hạn giữ 30 ngày, nạp lại lịch sử, giữ trạng thái đã đọc), đổi dữ liệu máy chủ thành thông báo, đọc cấu hình, lời gọi API với một máy chủ HTTP giả chạy tại chỗ, luồng nền với máy khách giả (WebSocket, hỏi định kỳ, sai tài khoản, WebSocket hỏng, gửi lại "đã đọc") |
| [`tests/test_notification_store.py`](../tests/test_notification_store.py) | Nhanh, không cần màn hình | Các câu lệnh của bảng `dbo.UserNotifications` (tham số, chia lô, chặn đầu vào sai, bảng chưa có); luồng lưu với một bảng giả lập trong bộ nhớ: nạp lúc đăng nhập, ghi thay đổi, nhận thông báo máy khác ghi, xóa dòng quá hạn, mất kết nối, dừng |
| [`tests/test_app_notices.py`](../tests/test_app_notices.py) | Nhanh, không cần màn hình | Nhật ký phiên bản (báo một lần mỗi tài khoản, tệp hỏng, quay về bản cũ) và nội dung, mã chống lặp của từng thông báo phần mềm tự tạo |
| [`tests/test_gui_notifications.py`](../tests/test_gui_notifications.py) | Cần màn hình | Huy hiệu, mở/đóng bảng, bấm để đọc, "Hiện thêm", đổi sáng/tối, thanh trên cùng |
| [`tests/app_smoke_harness.py`](../tests/app_smoke_harness.py) | Cả ứng dụng | Chuông trong ứng dụng thật: thêm từ luồng nền, đăng xuất xóa thông báo, ai nhận lỗi tác vụ tự động. Kịch bản `notifications`: đăng nhập nạp lại thông báo đã lưu, báo "đã cập nhật" và "thiết bị mới" đúng một lần, đăng xuất rồi đăng nhập lại vẫn còn nguyên |

```powershell
python -m unittest tests.test_notification_service tests.test_notification_store tests.test_app_notices -v
python -m unittest tests.test_gui_notifications -v
python tests\app_smoke_harness.py notifications
```

Không kiểm thử nào cần Notification Server hay SQL Server thật.

**Kiểm thử trang của bạn có báo thông báo.** Đưa một kho thật vào `AppContext` rồi xem kho có gì:

```python
from core.context import AppContext
from services.notification_service import NotificationCenter

def test_export_tells_the_user(self):
    center = NotificationCenter()
    context = AppContext(app=None, database=database, scheduler=None, ui=None,
                         get_session=lambda: None, notifications=center)
    page = ReportPage(self.root, database, app_context=context)
    page.export_report()
    self.assertTrue(self.pump(lambda: center.unread_count == 1))
    self.assertEqual(center.items()[0].severity, "success")
```

---

## 11. Xử lý sự cố

| Hiện tượng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| Bảng ghi "chưa nối máy chủ thông báo" dù đã cấu hình | Thiếu một trong ba giá trị bắt buộc; hoặc sửa `.env` nhưng chưa mở lại phần mềm | Chạy lệnh ở mục 6.3 để xem giá trị nào thiếu và đang lấy từ đâu |
| "Chưa lấy được thông báo từ máy chủ: Không kết nối được..." | Sai địa chỉ, API Server chưa chạy, tường lửa chặn cổng 8000 | Từ máy đó mở `http://<máy chủ>:8000/docs` bằng trình duyệt |
| "...từ chối tài khoản đã cấu hình" | Sai tên đăng nhập / mật khẩu, tài khoản bị khóa | Sửa thông số rồi đăng xuất, đăng nhập lại (phần mềm tự thử lại sau 5 phút) |
| Luôn ở "tự hỏi định kỳ", không lên "nhận tức thời" | Chưa khai báo `NOTIFICATION_WS_URL`; thiếu `/noti` ở cuối; tường lửa chặn cổng 1234; tài khoản thiếu quyền `notification:subscribe`; chưa cài `websockets` | Xem log: dòng "WebSocket của máy chủ thông báo lỗi ... lần liên tiếp" hoặc "từ chối WebSocket (mã 4403)" cho biết lý do |
| Dùng `wss://` với chứng chỉ tự ký không nối được | Chứng chỉ không được Windows tin | Cài chứng chỉ gốc vào máy; hoặc trong mạng nội bộ đặt `NOTIFICATION_VERIFY_TLS=0` |
| Thông báo tới chậm khoảng nửa phút | Đang ở chế độ hỏi định kỳ | Xử lý như dòng "Luôn ở tự hỏi định kỳ", hoặc giảm `NOTIFICATION_POLL_SECONDS` |
| Huy hiệu lớn hơn số thông báo đếm được trong bảng | Máy chủ còn thông báo chưa đọc nằm ngoài 50 thông báo mới nhất đã tải | Bấm "Đánh dấu đã đọc tất cả", hoặc tăng `feed_limit` |
| Người dùng thường không thấy thông báo "Tác vụ tự động lỗi" | Đúng thiết kế: chỉ người mở được trang "Lập lịch" mới nhận | Xem mục 8 nếu muốn đổi |
| Thông báo biến mất sau khi mở lại phần mềm | CSDL chưa có bảng `dbo.UserNotifications` (log có dòng "CSDL chưa dùng được bảng dbo.UserNotifications"); thông báo được tạo với `persist=False`; hoặc đã quá 30 ngày | Chạy [`08_table_user_notifications.sql`](database/08_table_user_notifications.sql) bằng SSMS; phần mềm tự nhận ra trong vòng 10 phút |
| Thông báo gửi bằng `send_notification` không tới người nhận | Người nhận chưa được kích hoạt; `email`/`permission` không khớp tài khoản nào; người nhận đã có thông báo cùng `source_id`; chưa có bảng | Xem kết quả trả về: `data` rỗng nghĩa là không ghi dòng nào; `code` = `NOTIFICATIONS_UNAVAILABLE` nghĩa là chưa có bảng. Người nhận đang mở phần mềm thấy sau tối đa 30 giây |
| Vừa cập nhật mà không thấy thông báo "Phần mềm đã cập nhật" | Lần chạy đầu tiên của phần mềm trên máy đó (chưa có phiên bản cũ để so); tài khoản này đã được báo rồi; đã quá 7 ngày kể từ lúc cập nhật; phiên bản mới không lớn hơn phiên bản cũ | Đúng thiết kế. Xem `update_journal.json` trong thư mục dữ liệu của phần mềm (`%APPDATA%`) để biết phần mềm đang nhớ gì |
| Thông báo "Đăng nhập trên thiết bị mới" hiện trên máy vẫn dùng | Máy vừa đổi tên hoặc cài lại Windows; hoặc lịch sử đăng nhập cũ đã bị tác vụ dọn phiên xóa | Đúng thiết kế: phần mềm nhận máy theo tên máy trong lịch sử đăng nhập còn giữ |
| Cùng một việc sinh nhiều thông báo giống nhau | Gọi `add()` nhiều lần mà không truyền `notification_id` | Truyền mã cố định cho sự việc đó (mục 3.2) |
| Trong exe không nhận được thông báo, chạy mã nguồn thì được | Máy người dùng không có `.env` | Nhúng hoặc cấp thông số như mục 6.2; trên máy đó chạy `TenApp.exe --show-machine-secrets` để xem kho của máy |

Log của phần mềm ghi mỗi lần nguồn đổi chế độ. Tìm các dòng bắt đầu bằng `Thông báo:` (lúc đăng nhập) và các dòng có
chữ `máy chủ thông báo`.

---

## 12. Bảo mật

- **Tài khoản dịch vụ quyền tối thiểu.** Chỉ `notification:subscribe`. Không dùng tài khoản quản trị của Notification
  Server cho phần mềm: mật khẩu nhúng trong exe chỉ được làm rối, người biết dịch ngược vẫn lấy được.
- **Không viết mật khẩu vào mã nguồn hay tệp đưa lên git.** Bốn giá trị `NOTIFICATION_...` chỉ nằm trong `.env`
  (không lên git), kho của máy, hoặc tệp nhúng `src/core/_embedded_secrets.py` (đã nằm trong `.gitignore`).
- **Mật khẩu và JWT không được ghi vào log.** Khi lỗi, log chỉ ghi tên loại lỗi và mã HTTP.
- **`NOTIFICATION_VERIFY_TLS=0` tắt kiểm tra chứng chỉ** cho cả API lẫn WebSocket. Chỉ dùng trong mạng nội bộ; qua
  Internet thì dùng `https://`, `wss://` với chứng chỉ hợp lệ.
- **Nội dung thông báo là dữ liệu, không phải lệnh.** Chuông hiển thị tiêu đề và nội dung dạng chữ thường, không
  chạy liên kết hay mã nào trong đó.
- **Thông báo có thể chứa thông tin nội bộ.** Vì vậy đăng xuất là xóa kho, và lỗi của tác vụ hệ thống chỉ hiện cho
  người quản lý được chúng.
- **Thông báo được lưu dạng chữ thường trong CSDL** và giữ 30 ngày. Đừng đưa mật khẩu, mã OTP, token hay dữ liệu cá
  nhân không cần thiết vào tiêu đề và nội dung.
- **Phần mềm chỉ đọc thông báo của tài khoản đang đăng nhập** (lọc theo email của phiên). Việc lọc nằm ở phần mềm:
  ai có tài khoản SQL đọc được bảng thì đọc được mọi dòng, như với các bảng khác.
- **`send_notification(everyone=True)` ghi cho mọi tài khoản.** Chỉ gọi từ chức năng mà quyền của người đang đăng nhập
  cho phép (kiểm tra quyền ở trang, như các thao tác quản trị khác).
- **Nhật ký phiên bản `update_journal.json` không chứa email**: tài khoản đã được báo được ghi bằng một đoạn mã băm.

---

## 13. Tra nhanh

```python
# Báo cho người dùng (mọi luồng)
self.context.notifications.add("Tiêu đề", "Nội dung", severity="success")     # info|success|warning|error|critical

# Cập nhật một thông báo đã có / sự việc lặp lại chỉ sinh một dòng
self.context.notifications.add("Tiêu đề mới", "Nội dung mới", notification_id="ma.co.dinh")

# Chỉ trong lần chạy này, không lưu vào CSDL
self.context.notifications.add("Đang đồng bộ", "3/10 chi nhánh", notification_id="sync", persist=False)

# Gửi cho tài khoản khác (gọi trong run_async) và đánh dấu việc đã xong cho mọi người nhận
self.db.send_notification("Tiêu đề", "Nội dung", permission=PERMISSION["ADMIN"], source_id="ma.co.dinh")
self.db.send_notification("Tiêu đề", "Nội dung", email="an@example.com")       # hoặc everyone=True
self.db.resolve_notifications("ma.co.dinh")

# Trong tác vụ tự động
ctx.app_context.notifications.add("Tiêu đề", "Nội dung")

# Đọc kho
center = self.context.notifications
center.items(); center.unread_count; center.status
center.mark_read(notification_id, source); center.mark_all_read(); center.clear(source)
stop = center.subscribe(lambda event, notification: ...); stop()
```

```powershell
cd src; python -m services.notification_service          # kiểm tra cấu hình và kết nối API
python -m unittest tests.test_notification_service tests.test_notification_store tests.test_app_notices -v
```

Tài liệu liên quan:

- [database/08_table_user_notifications.sql](database/08_table_user_notifications.sql) — script tạo bảng lưu thông báo;
  [HUONG_DAN_CO_SO_DU_LIEU.md](HUONG_DAN_CO_SO_DU_LIEU.md) — bảng này trong sơ đồ CSDL.
- [HUONG_DAN_KHOA_BI_MAT.md](HUONG_DAN_KHOA_BI_MAT.md) — cấp `NOTIFICATION_...` cho máy người dùng mà họ không cần biết.
- [HUONG_DAN_THEM_TRANG_DIEU_HUONG.md](HUONG_DAN_THEM_TRANG_DIEU_HUONG.md) — viết một trang mới (và báo thông báo từ trang đó).
- [giai_thich_ma_nguon/12c_dich_vu_thong_bao.md](giai_thich_ma_nguon/12c_dich_vu_thong_bao.md),
  [12f_luu_thong_bao.md](giai_thich_ma_nguon/12f_luu_thong_bao.md) và
  [06c_gui_dieu_huong_thong_bao.md](giai_thich_ma_nguon/06c_gui_dieu_huong_thong_bao.md) — giải thích từng dòng mã của kho,
  nguồn máy chủ, việc lưu thông báo, các thông báo phần mềm tự tạo, chuông và thanh trên cùng.
