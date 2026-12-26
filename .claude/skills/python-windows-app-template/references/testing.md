# Quy trình test

Đọc tệp này khi viết test hoặc trước khi báo một chức năng là "xong".

## 1. Các cấp độ

| Cấp | Gồm | Cần gì | Khi nào chạy |
| --- | --- | --- | --- |
| **quick** | biên dịch, `check_sql_conflicts.py`, quét mật khẩu viết cứng, mọi `tests/test_*.py` không phải giao diện/tích hợp | Python + thư viện | Sau mỗi thay đổi |
| **full** | quick + `test_gui_smoke`, `test_app_smoke` và `tests/test_*gui*.py` | Máy Windows có màn hình | Trước khi commit |
| **db** | `tests/test_*integration*.py` gọi procedure thật | CSDL THỬ NGHIỆM (`..._Test`) đã chạy migration | Khi thêm/sửa bảng, procedure |
| **thủ công** | danh sách ở mục 6 | Người dùng | Trước khi phát hành exe |

Lệnh (ở thư mục gốc dự án, trong `.venv_source`):
```bash
python "${CLAUDE_SKILL_DIR}/scripts/run_checks.py"                # Windows: full; máy khác: quick
python "${CLAUDE_SKILL_DIR}/scripts/run_checks.py" --level quick --lint
python "${CLAUDE_SKILL_DIR}/scripts/run_checks.py" --only test_inventory_service
python -m unittest discover -s tests -t . -v                      # lệnh gốc của mẫu
```
Cấp của một tệp test do **tên tệp** quyết định: tên có `gui` hoặc là `test_app_smoke` → chỉ chạy ở `full`; tên có
`integration` → chỉ chạy ở `db`; còn lại chạy ở mọi cấp. `--only` nhận `test_x`, `tests.test_x` hay `tests/test_x.py`;
gõ sai tên là **LỖI** (mã thoát 1), không bị bỏ qua lặng lẽ.
Trong Claude app (môi trường Linux trên cloud) chỉ chạy được **quick**; các test DPAPI/giao diện báo lỗi
hoặc bị bỏ qua là bình thường – nhắc người dùng chạy **full** trên máy Windows (Claude Code trong VS Code).

## 2. Mỗi chức năng mới phải có

1. **Test service** (không cần SQL Server) – mục 3.
2. **Test giao diện** cho trang mới – mẫu ở `references/patterns.md` mục 5 (`GuiTestCase` + `FakeDatabase`).
   Thêm phương thức mới vào `FakeDatabase` trả dict đúng cấu trúc thật.
   `test_app_smoke` (kịch bản ở `tests/app_smoke_harness.py`, chạy ở tiến trình riêng) tự mở **mọi trang khai báo
   trong `build_nav_items()`** bằng từng quyền: trang mới gọi CSDL ngay khi mở thì thêm phương thức tương ứng vào
   `FakeDatabase` **của tệp đó** nữa, nếu không ca này báo lỗi Tk. Không phải sửa kịch bản khi thêm/ẩn trang.
3. **Test tác vụ lập lịch** nếu có – mục 4.
4. **Test tích hợp CSDL** nếu có procedure mới – mục 5 (tệp `*_integration.py`).
5. `run_checks.py` cấp quick ĐẠT (trên Windows: full) và `check_sql_conflicts.py` ra `OK`.
Báo cho người dùng lệnh đã chạy và kết quả; phần nào chưa chạy được (giao diện, CSDL) thì nói rõ.

## 3. Test service CSDL không cần SQL Server

Tạo `MyDatabase` không qua `__init__` (không cần ODBC driver), thay `_execute_query` để ghi lại lời gọi:
```python
"""Kiểm thử service Inventory: đúng procedure, đúng tham số, ánh xạ lỗi (không cần SQL Server)."""
import os
import sys
import unittest
from contextlib import contextmanager

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position,protected-access
import pyodbc

from services.database_service import MyDatabase


def make_db(rows=None):
    """MyDatabase giả: không kết nối, ghi lại câu lệnh và tham số."""
    db = object.__new__(MyDatabase)
    db.calls = []

    def fake_execute(query, params=None, **_kwargs):
        db.calls.append((query, tuple(params or ())))
        columns = ["ItemCode", "Quantity"]
        data = rows or []
        return MyDatabase._success([{"columns": columns, "data": data,
                                     "records": [dict(zip(columns, r)) for r in data]}])

    db._execute_query = fake_execute
    return db


class InventoryServiceTests(unittest.TestCase):
    def test_calls_whitelisted_procedure_with_parameters(self):
        db = make_db([("A01", 5)])
        result = db.set_inventory_quantity("A01", 5, "U001")
        self.assertTrue(result["success"])
        query, params = db.calls[0]
        self.assertIn("EXEC dbo.usp_Inventory_SetQuantity", query)
        self.assertEqual(params, ("A01", 5, "U001"))

    def test_invalid_input_is_rejected_before_database(self):
        db = make_db()
        with self.assertRaises(Exception):
            db.set_inventory_quantity("", 5, "U001")
        self.assertEqual(db.calls, [])

    def test_sql_error_code_maps_to_message(self):
        db = object.__new__(MyDatabase)

        @contextmanager
        def broken_cursor(*_args, **_kwargs):
            raise pyodbc.Error("42000", "[SQL Server]Không tìm thấy mặt hàng. (52100) (SQLExecDirectW)")
            yield  # pragma: no cover

        db._cursor = broken_cursor
        result = db.set_inventory_quantity("A01", 5, "U001")
        self.assertFalse(result["success"])
        self.assertEqual(result["code"], "ITEM_NOT_FOUND")


if __name__ == "__main__":
    unittest.main()
```
Kiểm tra đầu vào bằng helper của mẫu (`_text`, `_positive`…) ném `DatabaseError`/`ValueError` trước khi gọi CSDL.

**Test cấu hình kết nối CSDL** (`DatabaseSettings.load/load_draft`, hộp thoại cấu hình, luồng lần chạy đầu
của `App`): cấu hình nhúng (`src/core/_embedded_db.py`, tạo bằng `tools/embed_db_config.py`) và
cấu hình chung của máy (`%PROGRAMDATA%\<APP>\database.json`) được ưu tiên hơn tệp đi kèm, và khi bị **khóa**
thì `App` bỏ qua hộp thoại. Máy lập trình có thể có các tệp này → test phải giả lập máy sạch:
```python
with mock.patch.object(db_config.db_embedded_config, "_embedded_module", lambda: None), \
        mock.patch.object(db_config.db_machine_config, "machine_config_path",
                          lambda: Path(folder, "machine", "database.json")):
    settings, problem = DatabaseSettings.load_draft(environ={})
```
(Trong `tests/app_smoke_harness.py` chạy ở tiến trình riêng: gán thẳng hai hàm đó trước khi tạo `main.App`.)
Truyền `config_path=` cho `load_draft` thì cấu hình nhúng đã tự bị bỏ qua.

**Test đụng tới khóa bí mật** (`services.secret_store.get_secret`, dịch vụ đọc khóa qua nó): máy lập trình có thể có
`.env`, kho `%APPDATA%`, kho `%PROGRAMDATA%` và tệp nhúng `src/core/_embedded_secrets.py` → dựng cả bốn nguồn trong
thư mục tạm như `StoreTestCase` của `tests/test_secret_store.py`:
```python
for module, target, replacement in (
        (secret_store, "user_store_path", lambda: self.user_file),
        (secret_store, "machine_store_path", lambda: self.machine_file),
        (secret_store, "_embedded_module", lambda: None),
        (secret_store, "env_secret", lambda name, default=None: self.environment.get(name, default)),
        (secret_store, "set_admin_owner", self.owner_calls.append),      # đổi chủ sở hữu cần quyền Administrator
        (db_machine_config, "is_trusted", lambda path: True)):          # tệp trong thư mục tạm không do admin tạo
    patcher = mock.patch.object(module, target, replacement)
    patcher.start()
    self.addCleanup(patcher.stop)
```
Tệp chung của máy chỉ được tin khi **chủ sở hữu** là Administrators/SYSTEM (`db_machine_config.is_trusted`): test
dùng tệp tạm phải giả lập hàm này, và không gọi `icacls`/đổi chủ sở hữu thật ngoài thư mục tạm. Dịch vụ chỉ cần
"có khóa X" thì patch thẳng `secret_store.get_secret` trong module của dịch vụ.

## 4. Test tác vụ lập lịch

```python
from types import SimpleNamespace
from schedule_work import builtin_tasks

ctx = SimpleNamespace(param=lambda key, default="": {"folder": tmp_dir}.get(key, default),
                      database=FakeDatabase(), app=None)
message = builtin_tasks.export_inventory(ctx)     # trả chuỗi kết quả, lỗi thì ném ngoại lệ
self.assertIn("Đã xuất", message)
```
Tác vụ chạy trong luồng nền: test không được tạo widget.

## 5. Test tích hợp với CSDL thử nghiệm

Tệp `tests/test_<module>_integration.py`, tự bỏ qua khi chưa cấu hình; **từ chối chạy nếu tên CSDL không kết thúc `_Test`**:
```python
import os, sys, unittest, uuid
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
from services.database_service import MyDatabase   # pylint: disable=wrong-import-position

SERVER = os.environ.get("APP_TEST_DB_SERVER")
DATABASE = os.environ.get("APP_TEST_DB_NAME", "")


@unittest.skipUnless(SERVER and DATABASE.endswith("_Test"),
                     "Đặt APP_TEST_DB_SERVER và APP_TEST_DB_NAME (tên kết thúc _Test) để chạy")
class InventoryIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Tài khoản lấy từ DB_USER/DB_PASSWORD trong .env; để trống = tài khoản Windows
        cls.db = MyDatabase(server_name=SERVER, database_name=DATABASE)
        cls.code = "TEST_" + uuid.uuid4().hex[:8].upper()       # dữ liệu thử có tiền tố riêng

    @classmethod
    def tearDownClass(cls):
        cls.db._execute_query("DELETE FROM dbo.InventoryItems WHERE ItemCode LIKE 'TEST[_]%'")

    def test_not_found_is_reported(self):
        result = self.db.set_inventory_quantity(self.code, 1, "U001")
        self.assertEqual(result["code"], "ITEM_NOT_FOUND")
```
Chạy (PowerShell): `$env:APP_TEST_DB_SERVER="localhost"; $env:APP_TEST_DB_NAME="QLKho_Test"; python "<skill>/scripts/run_checks.py" --level db`

Kiểm tra migration trên CSDL thử nghiệm: chạy mỗi tệp **hai lần** (lần 2 phải in "đã chạy trước đó - bỏ qua"
hoặc chạy lại không lỗi), rồi chạy `--live-check` để mọi dòng là `OK: do migration tạo`.

## 6. Danh sách kiểm tra thủ công trước khi phát hành

- [ ] Máy chưa có `.env`: hộp thoại cấu hình CSDL hiện ra, lưu xong đăng nhập được.
- [ ] Đăng nhập bằng từng quyền (Admin/User/Guest): chỉ thấy đúng các trang được phép.
- [ ] Mở từng trang mới: tải dữ liệu có màn hình chờ, không đơ; lỗi CSDL hiện thông báo tiếng Việt.
- [ ] Kéo cửa sổ sang màn hình khác tỉ lệ (100% ↔ 150%): bảng, chữ, nút không vỡ.
- [ ] Đổi Dark/Light/System khi các trang đang mở.
- [ ] Bấm X: xuống khay hệ thống; mở lại từ khay; thoát hẳn từ khay.
- [ ] Trang "Lập lịch": tác vụ mới hiện ra, "Chạy ngay" cho kết quả đúng.
- [ ] Đóng gói exe (`exe_config.json` đã sửa đường dẫn), chạy exe trên máy sạch: không lỗi thiếu ảnh/thư viện,
      log ghi vào `%APPDATA%\<APP_FOLDER_LOG>\log\`.
- [ ] `git status` không có `.env`, `database.json`, `email.json`, `update_app/keys/`, `src/core/_embedded_db.py`,
      `src/core/_embedded_secrets.py`; thư mục `data/` chỉ có tệp mặc định.
- [ ] `<exe> --update-self-test` trả mã 0; `run_publish.py` không dừng vì bí mật trong bản build (thử trước bằng `run_audit.py`).
- [ ] Bản phát hành có nhúng cấu hình/khóa (`tools/embed_db_config.py`, `tools/embed_secrets.py`): máy sạch không có
      `.env` vẫn đăng nhập, gửi email, nhận thông báo được; tài khoản SQL nhúng chỉ có quyền tối thiểu.
- [ ] Máy thử đã cài bản trước: phát hành bản mới → mở phần mềm ~5 phút → thoát hẳn → mở lại là bản mới
      (log: "Cập nhật tự động: bật (phiên bản đang chạy ...)"). Chi tiết: `references/release.md`.
