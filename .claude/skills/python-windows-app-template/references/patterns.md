# Mẫu code theo dự án Template-Windows-App-Python

Đọc tệp này khi bắt đầu viết code. Các đoạn dưới đây đúng với API của mẫu tại commit ghi trong SKILL.md.

## 1. Thêm một trang mới (ví dụ "Kho hàng")

### 1.1 `src/utils/constants.py`
```python
# Các tên của navigation
INVENTORY_NAV = "Kho hàng"

IMAGE = {
    ...
    "INVENTORY_NAVIGATION_LIGHT_IMG": "assets\\images\\navigation\\inventory_light.png",
    "INVENTORY_NAVIGATION_DARK_IMG": "assets\\images\\navigation\\inventory_dark.png",
}
```
Cần 2 ảnh PNG ~ 20x20 (bản sáng/tối) trong `assets/images/navigation/`. Chưa có ảnh thì tạm dùng
ảnh có sẵn (ví dụ `home_light.png`) và báo người dùng thay sau.

### 1.2 `src/gui/inventory_window.py`
```python
"""
Trang "Kho hàng": xem và cập nhật tồn kho.
"""
import logging

import customtkinter as ctk

from gui.base_page import BasePage
from gui.widgets import create_table, replace_rows
from services.database_service import MyDatabase

logger = logging.getLogger(__name__)

# (mã cột, tiêu đề, độ rộng ở tỉ lệ 100%, căn lề)
COLUMNS = [
    ("code", "Mã hàng", 120, "w"),
    ("name", "Tên hàng", 260, "w"),
    ("qty", "Tồn kho", 90, "e"),
]


class InventoryPage(BasePage):
    """Trang quản lý tồn kho."""

    def __init__(self, parent, database_service: MyDatabase, app_context=None):
        super().__init__(parent, database_service, app_context=app_context)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 5))
        self.reload_button = ctk.CTkButton(toolbar, text="Tải lại", command=self.load_data)
        self.reload_button.pack(side="left")

        self.tree, scrollbar = create_table(self, COLUMNS)
        self.tree.grid(row=1, column=0, sticky="nsew", padx=(10, 0), pady=(0, 10))
        scrollbar.grid(row=1, column=1, sticky="ns", pady=(0, 10))

        self._loaded = False

    def on_show(self) -> None:
        """Lần đầu mở trang thì tải dữ liệu."""
        if not self._loaded:
            self.load_data()

    def load_data(self) -> None:
        self.reload_button.configure(state="disabled")
        self.run_async(
            self.db.list_inventory,                    # LUỒNG NỀN
            on_success=self._show_rows,                # luồng giao diện
            on_done=lambda: self.reload_button.configure(state="normal"),
            loading=True,
        )

    def _show_rows(self, result: dict) -> None:
        if not result["success"]:
            self.show_error("Lỗi", result["message"])
            return
        self._loaded = True
        replace_rows(self.tree, result["data"])
```

Khi trang có tham số tải (trang, ô tìm kiếm) — ví dụ đầy đủ trong README mục 3.3 (`UserListPage`):
- Đọc widget trên luồng giao diện **trước**, truyền vào hàm nền qua `run_async(func, arg1, arg2, ...)`;
  hàm nền không chạm widget, nên chuẩn bị luôn giá trị hiển thị ở đó.
- Người dùng bấm liên tục: tăng `self._request_id` mỗi lần tải, `on_success=lambda r: self._show(rid, r)`
  và bỏ kết quả có `rid` cũ.
- Lỗi nghiệp vụ = `result["success"] is False` (xử lý trong `on_success`, hiện `result["message"]`);
  `on_error` chỉ nhận ngoại lệ bất ngờ.

### 1.3 `src/gui/navigation.py` → `build_nav_items()`
```python
from gui.inventory_window import InventoryPage
from utils.constants import INVENTORY_NAV

NavItem(
    name=INVENTORY_NAV,
    icon_light="INVENTORY_NAVIGATION_LIGHT_IMG",
    icon_dark="INVENTORY_NAVIGATION_DARK_IMG",
    required_permissions=(PERMISSION["ADMIN"], PERMISSION["USER"]),
    frame_class=InventoryPage,
),
```
Trang nặng: thay `frame_class` bằng `frame_loader=_load_inventory_page` (hàm import bên trong).
Thứ tự trong danh sách = thứ tự hiển thị; trang đầu tiên người dùng có quyền được mở sau đăng nhập.

## 2. Thêm hàm truy cập CSDL

Trong `src/services/database_service.py`:
```python
PROCEDURES = {
    ...
    'inventory_list': ('usp_Inventory_List', ('Keyword', 'PageNumber', 'PageSize')),
    'inventory_set' : ('usp_Inventory_SetQuantity', ('ItemCode', 'Quantity', 'UpdatedBy')),
}

class MyDatabase(DatabaseConcurrencyMixin):
    ...
    def list_inventory(self, keyword=None, page_number=1, page_size=200):
        """
        Lấy danh sách tồn kho (có phân trang).
        Trả dict chuẩn: data = list[tuple], columns, records = list[dict].
        """
        return self._call('inventory_list',
                          _optional(keyword, 'Keyword', 100),
                          _positive(page_number, 'PageNumber'),
                          _positive(page_size, 'PageSize', 1000))

    def set_inventory_quantity(self, item_code, quantity, updated_by):
        """Cập nhật số lượng. Không tìm thấy -> procedure THROW 52100 -> code ITEM_NOT_FOUND."""
        return self._call('inventory_set', _text(item_code, 'ItemCode', 50),
                          quantity, _user_id(updated_by))
```
Kết quả có nhiều result set: `result['result_sets'][i]['records']`.
Script SQL (bảng, procedure, mã lỗi, khai báo `ERRORS`) theo `references/database.md`.
Không dùng `_require_changed()` cho module mới (thông báo của nó nói về tài khoản).
Nếu nghiệp vụ lớn, có thể tách sang tệp riêng nhưng vẫn **dùng chung instance MyDatabase** (truyền vào),
không tự tạo kết nối/semaphore mới. Kèm theo: script SQL của procedure + `GRANT EXECUTE ON dbo.usp_... TO <role>`.

## 3. Tác vụ tự động (trang "Lập lịch")

`src/schedule_work/builtin_tasks.py` → thêm vào danh sách trong `builtin_task_definitions()`:
```python
def export_inventory(ctx: TaskRunContext) -> str:
    """Chạy trong LUỒNG NỀN – không chạm widget. Ném lỗi = thất bại."""
    folder = ctx.param("folder")
    result = ctx.database.list_inventory()
    if not result["success"]:
        raise RuntimeError(result["message"])
    ...
    return f"Đã xuất {len(result['data'])} dòng"

TaskDefinition(
    key="inventory.export_daily",          # cố định sau khi phát hành
    title="Xuất tồn kho hằng ngày",
    description="Xuất danh sách tồn kho ra thư mục chỉ định.",
    handler=export_inventory,
    default_schedule=ScheduleSpec(kind="daily", time="18:00"),
    parameters=(TaskParameter("folder", "Thư mục lưu", required=True),),
    max_retries=2, retry_delay_seconds=600,
),
```
Lịch cố định trong code (không cần Admin chỉnh):
```python
self.context.scheduler.add_daily_job(func, "07:30", job_id="report.daily")
self.context.scheduler.add_weekly_job(func, ["MON", "THU"], 8, 0, job_id="data.sync")
self.context.scheduler.add_monthly_job(func, 31, 17, 0, job_id="month.close")
self.context.scheduler.add_interval_job(func, minutes=15, job_id="health.check")
```

## 4. Cấu hình theo máy

```python
from core.env import env_text, env_flag
from services.secret_store import get_secret

verbose = env_flag("INVENTORY_VERBOSE")           # tùy chọn của máy lập trình: chỉ đọc .env / biến môi trường
api_url = get_secret("INVENTORY_API_URL")         # giá trị bản exe cũng phải có (địa chỉ dịch vụ, tài khoản, API key):
api_key = get_secret("INVENTORY_API_KEY")         # .env -> kho người dùng -> kho của máy -> nhúng trong exe; "" nếu chưa cấp
```
Thêm biến mới vào `.env.example` (có chú thích tiếng Việt); khóa đọc bằng `get_secret` thì thêm tên vào `SECRET_NAMES`
của `tools/embed_secrets.py` (không bắt buộc: cả `OPTIONAL_NAMES`; không nhạy cảm: cả `VISIBLE_NAMES`). Thiếu khóa thì
tính năng tự tắt và ghi log, không ném lỗi lúc khởi động. Tệp JSON do app ghi:
```python
import json
from pathlib import Path
from core.paths import data_path
from utils.secure_session_store import atomic_write

path = data_path("inventory.json", for_write=True)   # %APPDATA%\<APP_FOLDER_DATA>\data\inventory.json
atomic_write(Path(path), json.dumps(cfg, ensure_ascii=False, indent=2).encode("utf-8"))
```

## 5. Kiểm thử trang mới (`tests/test_gui_smoke.py`)

```python
class InventoryPageTests(GuiTestCase):
    def test_load_rows(self):
        from gui import inventory_window

        database = FakeDatabase()
        database.list_inventory = lambda *a, **k: FakeDatabase._ok([("A01", "Bút bi", 10)])
        page = inventory_window.InventoryPage(self.root, database)
        page.pack(fill="both", expand=True)
        page.show_error = lambda title, message: None      # không bật hộp thoại thật
        try:
            page.load_data()
            self.assertTrue(self.pump(lambda: len(page.tree.get_children()) == 1))
            self.assert_no_tk_errors()
        finally:
            page.destroy()
            self.settle(0.2)
```
`FakeDatabase._ok(data)` trả dict đúng cấu trúc thật. Test không cần giao diện (logic thuần) đặt trong tệp
`tests/test_<ten>.py` riêng, dùng `unittest`.

## 6. Chạy thử riêng một tệp

Đầu nhiều tệp có sẵn 3 dòng (để chạy `if __name__ == "__main__"` trực tiếp):
```python
# import os,sys
# PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# sys.path.append(PROJECT_DIR)
```
Giữ dạng comment khi bàn giao.

## 7. Hộp thoại / cửa sổ phụ riêng (`gui/app_toplevel.py`)

Hỏi/báo đơn giản vẫn dùng `self.show_info/ask_yes_no...` của `BasePage`. Hỏi một dòng chữ (không dùng `ctk.CTkInputDialog`):

```python
from gui.app_toplevel import AppInputDialog

name = AppInputDialog(self, title="Đổi tên", text="Tên mới:", initial_value=old).get_input()   # chặn tới khi đóng
if name is None:        # người dùng bấm Hủy / Esc / nút X
    return
```

Cần biểu mẫu riêng thì kế thừa `AppToplevel`
(không dùng thẳng `ctk.CTkToplevel`: CustomTkinter 5.2.2 cho cửa sổ hiện – ẩn – hiện lại và đổi icon sau 200 ms):

```python
import customtkinter as ctk

from gui.app_toplevel import AppToplevel


class InventoryItemDialog(AppToplevel):
    """Hộp thoại nhập một mặt hàng; trả kết quả qua hàm on_submit."""

    def __init__(self, master, on_submit):
        super().__init__(master)                       # cửa sổ được tạo ở trạng thái ẨN, đã có icon của app
        self.title("Thêm mặt hàng")
        self.resizable(False, False)
        self._on_submit = on_submit
        self.ent_code = ctk.CTkEntry(self, width=260, placeholder_text="Mã hàng")
        self.ent_code.pack(padx=24, pady=(24, 8))
        ctk.CTkButton(self, text="Lưu", command=self._submit).pack(padx=24, pady=(8, 24))
        self.bind("<Escape>", lambda _event: self.destroy())
        # LUÔN là dòng cuối: hiện MỘT lần phía trên cửa sổ chính, giữ quyền nhập liệu, con trỏ ở ô đầu
        self.present(center_on=master, modal=True, focus=self.ent_code)

    def _submit(self):
        self._on_submit(self.ent_code.get().strip())
        self.destroy()
```
- Mở từ trang: `InventoryItemDialog(self, self._save_item)`. Việc nặng (ghi CSDL) do TRANG chạy bằng `self.run_async(...)`.
- `present()`: `center_on=None` hoặc cửa sổ mốc đang ẩn → cửa sổ độc lập giữa màn hình; `modal=False` → không giữ quyền nhập liệu.
- Quên `present()` → cửa sổ không bao giờ hiện. Ghi đè `destroy()` → phải gọi `super().destroy()`.
- Không tự `after()` để đặt icon, vị trí, `transient`, `grab_set`, `focus`: `present()` đã làm đủ, đúng thứ tự.
- Test: kế thừa `GuiTestCase`, mẫu ở `tests/test_gui_app_toplevel.py` (đếm `<Map>`/`<Unmap>` phải là 1 và 0).
