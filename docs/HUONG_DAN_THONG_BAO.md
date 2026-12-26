# Hướng dẫn chuông thông báo và kết nối Notification Server

Tài liệu dành cho lập trình viên dùng dự án mẫu này. Đọc xong bạn làm được ba việc:

1. Báo cho người dùng một việc vừa xảy ra trong phần mềm bằng **một dòng lệnh**, từ bất kỳ trang hay luồng nền nào.
2. Nối chuông với dự án **Notification Server** để nhận thông báo từ máy chủ, người dùng cuối không phải nhập gì.
3. Viết một **nguồn thông báo riêng** (bảng trong CSDL, hàng đợi, máy chủ khác) mà không sửa giao diện.

## Mục lục

1. [Chuông thông báo trông thế nào](#1-chuông-thông-báo-trông-thế-nào)
2. [Kiến trúc: một kho, nhiều nguồn](#2-kiến-trúc-một-kho-nhiều-nguồn)
3. [Báo cho người dùng từ mã của bạn](#3-báo-cho-người-dùng-từ-mã-của-bạn)
4. [Kết nối Notification Server](#4-kết-nối-notification-server)
5. [Bên trong: nguồn máy chủ chạy thế nào](#5-bên-trong-nguồn-máy-chủ-chạy-thế-nào)
6. [Tùy chỉnh](#6-tùy-chỉnh)
7. [Viết một nguồn thông báo riêng](#7-viết-một-nguồn-thông-báo-riêng)
8. [Kiểm thử](#8-kiểm-thử)
9. [Xử lý sự cố](#9-xử-lý-sự-cố)
10. [Bảo mật](#10-bảo-mật)
11. [Tra nhanh](#11-tra-nhanh)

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
| Đăng xuất | Xóa hết thông báo: người đăng nhập sau không thấy thông báo của người trước |

Hai điều cần biết trước khi dùng:

- **Kho thông báo nằm trong bộ nhớ**, giữ tối đa 200 thông báo (cũ nhất bị bỏ trước). Thoát phần mềm là hết. Thông
  báo lấy từ máy chủ sẽ được tải lại ở lần đăng nhập sau; thông báo do chính phần mềm tạo thì không. Việc nào cần
  lưu vết lâu dài, hãy ghi thêm vào log hoặc CSDL.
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
        CENTER[("NotificationCenter<br/>kho trong bộ nhớ")]
        BELL["NotificationBell<br/>chuông và bảng"]
        TRAY["Khay hệ thống<br/>bong bóng"]
    end
    API["API Server<br/>cổng 8000"]
    WS["Notification Server<br/>cổng 1234, đường dẫn /noti"]

    PAGE -->|add| CENTER
    SCHED -->|add| CENTER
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
| `NotificationBell`, `NotificationPanel` | [`src/gui/notification_bell.py`](../src/gui/notification_bell.py) | Nút chuông, huy hiệu, bảng danh sách |
| `TopBar` | [`src/gui/top_bar.py`](../src/gui/top_bar.py) | Thanh trên cùng: tên trang, tài khoản, chuông |
| Ghép nối | [`src/main.py`](../src/main.py) | Tạo kho, đưa vào `AppContext`, bật nguồn máy chủ sau đăng nhập, tắt khi đăng xuất |

Chưa cấu hình máy chủ nào thì sơ đồ chỉ còn nửa trái: chuông vẫn chạy với thông báo do phần mềm tự tạo.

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
add(title, body="", *, severity="info", kind="", notification_id=None, created_at=None, read=False, source="local")
```

| Tham số | Ý nghĩa |
|---|---|
| `title` | Dòng tiêu đề (in đậm khi chưa đọc). Nên ngắn, nói ngay việc gì |
| `body` | Nội dung chi tiết, có thể nhiều dòng |
| `severity` | Màu của chấm tròn, xem bảng dưới. Giá trị lạ được coi là `info` |
| `kind` | Nhãn tự đặt để phân loại (`"report"`, `"scheduler"`...). Chuông không dùng; dành cho mã của bạn lọc |
| `notification_id` | Mã riêng. Bỏ trống thì kho tự đánh số. **Truyền lại cùng một mã để cập nhật thông báo cũ** thay vì thêm dòng mới |
| `created_at` | Thời điểm (giờ của máy). Bỏ trống = bây giờ |
| `read` | `True` nếu muốn thêm vào ở trạng thái đã đọc (không tăng huy hiệu) |
| `source` | Nguồn của thông báo. Giữ mặc định `"local"` trừ khi bạn viết nguồn riêng (mục 7) |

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
hoặc "Tác vụ tự động bị lỡ giờ chạy: ...". Hai loại này chỉ hiện cho người mở được trang "Lập lịch" (mặc định là
Admin); người dùng thường không nhận, vì nội dung lỗi có thể chứa tên máy chủ, đường dẫn, và họ cũng không xử lý được.

### 3.4. Các hàm khác của kho

| Hàm / thuộc tính | Tác dụng |
|---|---|
| `items()` | Mọi thông báo, mới nhất trước |
| `unread_count` | Số chưa đọc (gồm cả phần máy chủ báo còn nhưng chưa tải về) |
| `mark_read(notification_id, source=None)` | Đánh dấu đã đọc một thông báo; trả `True` nếu có thay đổi |
| `mark_all_read()` | Đọc hết; trả số thông báo vừa đổi trạng thái |
| `clear(source=None)` | Xóa thông báo của một nguồn (`None` = tất cả) |
| `status` | `(trạng thái, chi tiết)` của nguồn máy chủ, xem mục 5.3 |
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
| `EVENT_RESET` (`"reset"`) | Danh sách đổi nhiều (đồng bộ lại, xóa, cập nhật nội dung): hãy vẽ lại toàn bộ | `None` |
| `EVENT_STATUS` (`"status"`) | Trạng thái kết nối máy chủ thay đổi | `None` |

---

## 4. Kết nối Notification Server

Dự án Notification Server gồm hai máy chủ mà phần mềm cần nói chuyện:

| Máy chủ | Cổng mặc định | Phần mềm dùng để |
|---|---|---|
| API Server (FastAPI) | 8000 | Đăng nhập lấy JWT, tải lịch sử thông báo, báo "đã đọc", xin vé mở WebSocket |
| Notification Server | 1234, đường dẫn `/noti` | Giữ kết nối WebSocket, đẩy thông báo mới tới ngay khi có |

### 4.1. Chuẩn bị ở phía máy chủ

Nhờ quản trị viên Notification Server tạo **một tài khoản dịch vụ** cho phần mềm, có quyền `notification:subscribe`
(quyền nghe kênh `user`), và không có quyền quản trị nào khác.

> **Phần mềm đăng nhập máy chủ thông báo bằng MỘT tài khoản dùng chung.** Mọi người dùng phần mềm thấy cùng các
> thông báo gửi cho tài khoản đó (và các thông báo gửi cho tất cả), và trạng thái "đã đọc" cũng dùng chung. Cách
> này hợp với thông báo vận hành chung của cả bộ phận. Cần mỗi người một hộp thư riêng thì xem mục 7.3.

### 4.2. Khai báo thông số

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

### 4.3. Kiểm tra trước khi mở phần mềm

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

Lệnh này chỉ thử phần API. Đường WebSocket được thử khi mở phần mềm: xem dòng trạng thái trong bảng thông báo (mục 5.3).

### 4.4. Thư viện `websockets`

Nhận tức thời cần thư viện `websockets` (đã có trong `requirements.txt`). Thiếu thư viện thì phần mềm không lỗi: nó
tự chuyển sang hỏi định kỳ. PyInstaller tự đưa thư viện vào exe, không cần khai báo thêm.

---

## 5. Bên trong: nguồn máy chủ chạy thế nào

### 5.1. Vòng đời

- **Đăng nhập phần mềm xong** → `main.py` gọi `_start_notifications()`: đọc thông số, tạo một
  `NotificationServerSource` và bật luồng nền tên `NotificationSource`. Thiếu thông số thì không bật gì cả, chỉ ghi
  một dòng vào log.
- **Đăng xuất hoặc thoát** → `_stop_notifications()` dừng luồng, xóa thông báo của máy chủ khỏi kho. Việc dừng không
  chờ mạng nên giao diện không khựng; từ lúc đó luồng cũ không ghi được gì vào kho nữa.
- Mỗi lần đăng nhập tạo một đối tượng nguồn mới. Đối tượng đã `stop()` không chạy lại được.

### 5.2. Trình tự làm việc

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
    S->>B: replace_source (thay phần của máy chủ)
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

### 5.3. Dòng trạng thái trong bảng thông báo

| Dòng hiện trong bảng | Trạng thái | Ý nghĩa |
|---|---|---|
| Thông báo trong phần mềm (chưa nối máy chủ thông báo) | `off` | Chưa đủ thông số, hoặc chưa đăng nhập |
| Đang kết nối máy chủ thông báo… | `connecting` | Đang đăng nhập và tải lịch sử lần đầu |
| Đã nối máy chủ thông báo - nhận tức thời | `realtime` | Đang giữ WebSocket |
| Đã nối máy chủ thông báo - tự hỏi định kỳ | `polling` | API tốt nhưng không dùng WebSocket; hỏi lại mỗi `NOTIFICATION_POLL_SECONDS` giây |
| Chưa lấy được thông báo từ máy chủ: *lý do* | `error` | Không gọi được API hoặc sai tài khoản; đang tự thử lại |

### 5.4. Khi có sự cố, nguồn làm gì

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

## 6. Tùy chỉnh

| Muốn đổi | Sửa ở đâu |
|---|---|
| Số thông báo tối đa giữ trong bộ nhớ (200) | `NOTIFICATION_MAX_ITEMS` trong [`src/utils/constants.py`](../src/utils/constants.py) |
| Chu kỳ hỏi mặc định (30 giây) | `NOTIFICATION_POLL_SECONDS` trong `constants.py`; hoặc đặt riêng cho một nơi triển khai bằng giá trị cấu hình cùng tên |
| Tắt bong bóng ở khay khi cửa sổ đang ẩn | `NOTIFICATION_TOAST_WHEN_HIDDEN = False` trong `constants.py` |
| Kích thước bảng (400 × 480), số dòng mỗi lượt (50), ngưỡng "99+" | `PANEL_WIDTH`, `PANEL_HEIGHT`, `PAGE_SIZE`, `MAX_BADGE` ở đầu [`src/gui/notification_bell.py`](../src/gui/notification_bell.py) |
| Màu chấm theo mức độ, màu bảng | `SEVERITY_COLORS`, `PANEL_COLOR`... cùng tệp. Mỗi màu là một cặp (giao diện sáng, giao diện tối) |
| Câu chữ của dòng trạng thái | `STATUS_TEXT` cùng tệp |
| Hình chuông | `assets/images/navigation/notification_light.png` (dùng cho giao diện sáng) và `notification_dark.png` (giao diện tối) |
| Số thông báo tải mỗi lần đồng bộ (50) | `feed_limit` của `NotificationServerSettings` |
| Ai nhận thông báo "tác vụ tự động lỗi" | `required_permissions` của trang "Lập lịch" trong [`src/gui/navigation.py`](../src/gui/navigation.py) |

Muốn tự xử lý mỗi khi có thông báo mới (phát âm thanh, ghi log...), sửa `_on_new_notification()` trong `main.py`.
Hàm này chạy trên luồng giao diện và nhận đúng thông báo vừa tới.

---

## 7. Viết một nguồn thông báo riêng

Nguồn là bất kỳ đối tượng nào có `start()` / `stop()` và ghi vào kho. Giao diện không phải sửa.

### 7.1. Hai cách ghi

| Hàm | Dùng khi | Hành vi |
|---|---|---|
| `center.add(..., source="ten_nguon")` | Nguồn đẩy **từng sự kiện** | Thêm một thông báo; trùng mã thì cập nhật |
| `center.replace_source("ten_nguon", danh_sách, unread_total=None)` | Nguồn đọc **cả danh sách** mỗi lượt | Thay toàn bộ thông báo của nguồn đó, giữ nguyên nguồn khác. Thông báo chưa đọc mới xuất hiện so với lượt trước được báo như thông báo mới (tối đa 3 lần báo mỗi lượt; lượt đầu tiên không báo để mở phần mềm không bị dội bong bóng) |

Tên nguồn tách các nguồn khỏi nhau: hai nguồn được phép trùng mã thông báo, và `clear("ten_nguon")` chỉ xóa phần của
nguồn đó.

### 7.2. Ví dụ: đọc từ một bảng trong CSDL mỗi phút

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
                                          created_at=row["CreatedAt"], read=bool(row["IsRead"]), source=SOURCE)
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

def _stop_notifications(self):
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

### 7.3. Mỗi người dùng một hộp thư trên Notification Server

Mặc định mọi người dùng chung một tài khoản dịch vụ (mục 4.1). Nếu mỗi người dùng phần mềm có tài khoản riêng trên
Notification Server, thay cách tạo thông số trong `_start_notifications()`:

```python
from dataclasses import replace

settings = NotificationServerSettings.load()                    # vẫn lấy địa chỉ máy chủ từ cấu hình chung
settings = replace(settings, username=ten_dang_nhap_cua_nguoi_nay, password=mat_khau_cua_nguoi_nay)
```

Phần lấy tên đăng nhập và mật khẩu của từng người là việc của ứng dụng bạn (ví dụ lưu bằng
`secret_store.set_user_secret()`, mã hóa riêng cho từng tài khoản Windows). Mẫu không làm sẵn phần này.

---

## 8. Kiểm thử

| Tệp | Loại | Kiểm những gì |
|---|---|---|
| [`tests/test_notification_service.py`](../tests/test_notification_service.py) | Nhanh, không cần màn hình | Kho (thêm, đọc, giới hạn, giữ trạng thái đã đọc), đổi dữ liệu máy chủ thành thông báo, đọc cấu hình, lời gọi API với một máy chủ HTTP giả chạy tại chỗ, luồng nền với máy khách giả (WebSocket, hỏi định kỳ, sai tài khoản, WebSocket hỏng, gửi lại "đã đọc") |
| [`tests/test_gui_notifications.py`](../tests/test_gui_notifications.py) | Cần màn hình | Huy hiệu, mở/đóng bảng, bấm để đọc, "Hiện thêm", đổi sáng/tối, thanh trên cùng |
| [`tests/app_smoke_harness.py`](../tests/app_smoke_harness.py) | Cả ứng dụng | Chuông trong ứng dụng thật: thêm từ luồng nền, đăng xuất xóa thông báo, ai nhận lỗi tác vụ tự động |

```powershell
python -m unittest tests.test_notification_service -v
python -m unittest tests.test_gui_notifications -v
```

Không kiểm thử nào cần Notification Server thật.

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

## 9. Xử lý sự cố

| Hiện tượng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| Bảng ghi "chưa nối máy chủ thông báo" dù đã cấu hình | Thiếu một trong ba giá trị bắt buộc; hoặc sửa `.env` nhưng chưa mở lại phần mềm | Chạy lệnh ở mục 4.3 để xem giá trị nào thiếu và đang lấy từ đâu |
| "Chưa lấy được thông báo từ máy chủ: Không kết nối được..." | Sai địa chỉ, API Server chưa chạy, tường lửa chặn cổng 8000 | Từ máy đó mở `http://<máy chủ>:8000/docs` bằng trình duyệt |
| "...từ chối tài khoản đã cấu hình" | Sai tên đăng nhập / mật khẩu, tài khoản bị khóa | Sửa thông số rồi đăng xuất, đăng nhập lại (phần mềm tự thử lại sau 5 phút) |
| Luôn ở "tự hỏi định kỳ", không lên "nhận tức thời" | Chưa khai báo `NOTIFICATION_WS_URL`; thiếu `/noti` ở cuối; tường lửa chặn cổng 1234; tài khoản thiếu quyền `notification:subscribe`; chưa cài `websockets` | Xem log: dòng "WebSocket của máy chủ thông báo lỗi ... lần liên tiếp" hoặc "từ chối WebSocket (mã 4403)" cho biết lý do |
| Dùng `wss://` với chứng chỉ tự ký không nối được | Chứng chỉ không được Windows tin | Cài chứng chỉ gốc vào máy; hoặc trong mạng nội bộ đặt `NOTIFICATION_VERIFY_TLS=0` |
| Thông báo tới chậm khoảng nửa phút | Đang ở chế độ hỏi định kỳ | Xử lý như dòng "Luôn ở tự hỏi định kỳ", hoặc giảm `NOTIFICATION_POLL_SECONDS` |
| Huy hiệu lớn hơn số thông báo đếm được trong bảng | Máy chủ còn thông báo chưa đọc nằm ngoài 50 thông báo mới nhất đã tải | Bấm "Đánh dấu đã đọc tất cả", hoặc tăng `feed_limit` |
| Người dùng thường không thấy thông báo "Tác vụ tự động lỗi" | Đúng thiết kế: chỉ người mở được trang "Lập lịch" mới nhận | Xem mục 6 nếu muốn đổi |
| Thông báo do trang tự tạo biến mất sau khi mở lại phần mềm | Kho nằm trong bộ nhớ | Việc cần lưu vết thì ghi thêm vào CSDL hoặc log |
| Trong exe không nhận được thông báo, chạy mã nguồn thì được | Máy người dùng không có `.env` | Nhúng hoặc cấp thông số như mục 4.2; trên máy đó chạy `TenApp.exe --show-machine-secrets` để xem kho của máy |

Log của phần mềm ghi mỗi lần nguồn đổi chế độ. Tìm các dòng bắt đầu bằng `Thông báo:` (lúc đăng nhập) và các dòng có
chữ `máy chủ thông báo`.

---

## 10. Bảo mật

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

---

## 11. Tra nhanh

```python
# Báo cho người dùng (mọi luồng)
self.context.notifications.add("Tiêu đề", "Nội dung", severity="success")     # info|success|warning|error|critical

# Cập nhật một thông báo đã có
self.context.notifications.add("Tiêu đề mới", "Nội dung mới", notification_id="ma.co.dinh")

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
python -m unittest tests.test_notification_service -v     # kiểm thử
```

Tài liệu liên quan:

- [HUONG_DAN_KHOA_BI_MAT.md](HUONG_DAN_KHOA_BI_MAT.md) — cấp `NOTIFICATION_...` cho máy người dùng mà họ không cần biết.
- [HUONG_DAN_THEM_TRANG_DIEU_HUONG.md](HUONG_DAN_THEM_TRANG_DIEU_HUONG.md) — viết một trang mới (và báo thông báo từ trang đó).
- [giai_thich_ma_nguon/12c_dich_vu_thong_bao.md](giai_thich_ma_nguon/12c_dich_vu_thong_bao.md) và
  [06c_gui_dieu_huong_thong_bao.md](giai_thich_ma_nguon/06c_gui_dieu_huong_thong_bao.md) — giải thích từng dòng mã của kho,
  nguồn máy chủ, chuông và thanh trên cùng.
