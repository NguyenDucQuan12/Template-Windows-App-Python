# Hướng dẫn: đóng gói, phát hành và cập nhật phần mềm tự động

Tài liệu này dành cho **người phát triển / quản trị** phần mềm. Người dùng cuối không phải làm gì:
phần mềm tự tải bản mới chạy ngầm và tự cài khi họ tắt phần mềm.

- Làm lần đầu, từng bước một (khóa ký, thư mục chung, máy chủ nhỏ):
  [HUONG_DAN_MAY_CHU_CAP_NHAT.md](HUONG_DAN_MAY_CHU_CAP_NHAT.md).
- Giải thích chi tiết từng bước phát hành (không cần gõ tham số) và cài lần đầu:
  [HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md](HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md).
- Mã nguồn trình cập nhật: [`update_app/`](../update_app/README.md) (tạo ra `Updater.exe`).
- Phía phần mềm chính: [`src/services/update_service.py`](../src/services/update_service.py) và các hàm
  `_periodic_update_check`, `_schedule_force_restart`, `restart_for_update`, `_install_update_on_exit`
  trong [`src/main.py`](../src/main.py).

---

## 1. Bức tranh tổng thể

```
 MÁY PHÁT HÀNH (bạn)                      NƠI PHÁT HÀNH                         MÁY NGƯỜI DÙNG
 ┌──────────────────────────┐     (thư mục chia sẻ \\server\releases      %LOCALAPPDATA%\Programs\DucQuan
 │ 1. Build DucQuan.exe     │      hoặc web tĩnh http(s)://...)          ┌──────────────────────────────┐
 │ 2. run_publish.py        │──▶  DucQuan\latest.json         ◀─ đọc ───│ DucQuan.exe   (phần mềm)     │
 │    - kiểm tra bí mật     │     DucQuan\latest.json.sig                │ Updater.exe  (trình cập nhật)│
 │    - chạy thử exe        │     DucQuan\packages\DucQuan-x.y.z.zip     │ data\update_information.json │
 │    - nén + ký số         │     DucQuan\history\x.y.z.json             │ .updates\   (thư mục ẩn)     │
 └──────────────────────────┘     DucQuan\DucQuan-Setup.exe              └──────────────────────────────┘
```

Ba thành phần:

| Thành phần | Vai trò |
|---|---|
| **Phần mềm chính** (`DucQuan.exe`) | Định kỳ gọi `Updater.exe stage` (tải ngầm). Khi thoát, nếu có gói chờ thì gọi `Updater.exe apply`. Không tự tải hay thay tệp. |
| **Updater.exe** | Làm mọi việc nặng: tải, kiểm chữ ký, kiểm SHA-256, thay tệp có nhật ký, chạy thử bản mới, khôi phục khi lỗi. |
| **Công cụ phát hành** (`update_app/`) | `run_keygen.py` tạo khóa ký (1 lần), `build_exe.py` đóng gói `Updater.exe` và `DucQuan-Setup.exe`, `run_audit.py` rà bản build, `run_publish.py` đóng gói + ký + đưa lên nơi phát hành. Tệp nào cũng dùng theo một cách: **sửa khối thông số ở đầu tệp rồi chạy tệp**, không gõ tham số dòng lệnh. Bộ máy thật nằm trong `tools/` (`keygen.py`, `audit.py`, `publish.py`); trong tài liệu này `publish.py` là bộ máy mà `run_publish.py` gọi. `DucQuan-Setup.exe` (đóng gói từ `updater/install.py`) cài lần đầu cho máy mới. |

### 1.1 Trên máy người dùng, theo thời gian

| Khi nào | Phần mềm chính | Updater.exe |
|---|---|---|
| Mở phần mềm được 1–5 phút (ngẫu nhiên), sau đó 4 giờ/lần | Chạy `Updater.exe stage` ở luồng nền | Đọc `latest.json` + kiểm chữ ký. Có bản mới hơn → tải gói zip vào `.updates\packages`, kiểm SHA-256, ghi `.updates\staged.json` |
| Người dùng tắt phần mềm (menu khay → *Đóng chương trình*) | Thấy có gói chờ → chạy `Updater.exe apply --wait-pid <pid>` rồi thoát | Chờ phần mềm tắt hẳn → thay tệp → chạy thử bản mới → chốt. Lần mở sau là bản mới |
| Mở phần mềm mà vẫn còn gói chờ (VD lần trước tắt máy ngang) | Chạy `Updater.exe apply --relaunch` rồi thoát ngay (chưa hiện giao diện) | Cài → tự mở lại phần mềm (chậm hơn bình thường vài giây) |
| Bản vá khẩn (phát hành với `FORCE_RESTART = True`) | Tải xong → báo bong bóng "sẽ khởi động lại sau 2 phút" → tự khởi động lại | Cài → tự mở lại phần mềm |

Thời gian được đặt trong [`src/utils/constants.py`](../src/utils/constants.py):
`UPDATE_FIRST_CHECK_MS`, `UPDATE_CHECK_JITTER_MS`, `UPDATE_CHECK_INTERVAL_MS`, `UPDATE_FORCE_RESTART_DELAY_MS`.

### 1.2 Các lớp bảo vệ

| Rủi ro | Cách xử lý |
|---|---|
| Ai đó giả mạo máy chủ / sửa tệp trên thư mục chia sẻ | `latest.json` được **ký số Ed25519**; máy người dùng chỉ tin khóa công khai nằm trong `data\update_information.json`. Bản kê khai chứa SHA-256 của gói → ký bản kê khai = bảo vệ cả gói. |
| Gói tải dở, mạng chập chờn | Tải vào tệp `.part`, đủ kích thước + đúng SHA-256 mới đổi tên. Trước khi cài kiểm tra **lại lần nữa**. |
| Mất điện giữa lúc thay tệp | Tệp cũ được *đổi tên* sang `.updates\backup` (không xóa), có nhật ký `journal.json` ghi trước. Lần chạy sau Updater đọc nhật ký và tự khôi phục. |
| Bản build hỏng (thiếu module, thiếu ảnh) | `publish.py` chạy thử `DucQuan.exe --update-self-test` **trước khi phát hành**. Trên máy người dùng, Updater cũng chạy thử ngay sau khi thay tệp; lỗi → trả lại bản cũ và đánh dấu bản đó là lỗi (không tải lại). |
| Bản mới mở lên rồi chết ngay | Khi Updater tự mở lại phần mềm, nó theo dõi 20 giây; thoát với mã lỗi → quay về bản cũ, đánh dấu lỗi. |
| Cài thất bại lặp đi lặp lại | Sau 3 lần thất bại bỏ phiên bản đó. Cài lỗi thì Updater mở lại phần mềm kèm `--skip-update` để không lặp vòng cài. |
| Lỡ đóng gói mật khẩu/khóa vào exe | `publish.py` gọi `tools\audit.py` soi cả các tệp nhúng bên trong exe; thấy bí mật thì **dừng phát hành**. Muốn rà riêng trước khi phát hành: chạy `run_audit.py`. Cấu hình CSDL và khóa bí mật được nhúng có chủ ý (đã làm rối) thì chỉ in `CẢNH BÁO`: xem [HUONG_DAN_KHOA_BI_MAT.md](HUONG_DAN_KHOA_BI_MAT.md). |

---

## 2. Thiết lập một lần

### 2.1 Môi trường ảo cho `update_app`

Dự án cập nhật dùng môi trường ảo riêng (nhẹ, chỉ cần `packaging`, `pycryptodome`, `pyinstaller`, `pytest`):

```powershell
cd D:\Project\Window_App_Template\update_app
py -3 -m venv .venv_update         # Python 3.12 trở lên
.venv_update\Scripts\activate
python -m pip install -r requirements.txt
python -m pytest -q tests          # phải ĐẠT hết
```

Các công cụ tạo khóa, đóng gói và phát hành ở những mục sau không cần gõ tham số dòng lệnh. Mỗi công cụ là một tệp
`.py` trong `update_app`, đầu tệp có khối `THÔNG SỐ ... — sửa ở đây rồi chạy tệp`: mở tệp, sửa giá trị, lưu, rồi chạy
(nhấp đúp tệp, nút Run của VS Code, hoặc `python <tên tệp>`). Các tệp này tự dùng `.venv_update` nên chạy bằng Python
nào trên máy cũng được; chạy xong, cửa sổ dừng ở `Nhấn Enter để đóng...` để kịp đọc kết quả hoặc lỗi. Đường dẫn
tương đối trong khối thông số tính từ thư mục `update_app`.

### 2.2 Tạo khóa ký

Mở `update_app\run_keygen.py`, xem lại khối thông số (thường để nguyên) rồi chạy tệp:

```python
USE_PASSPHRASE = True             # True = hỏi một mật khẩu để bảo vệ tệp khóa bí mật (khuyên dùng)
OVERWRITE_EXISTING_KEY = False    # True = GHI ĐÈ khóa đang có (NGUY HIỂM: máy đã cài không nhận bản mới nữa)
KEY_FILE = ""                     # "" = update_app/keys/private_key.pem
```

Công cụ hỏi mật khẩu bảo vệ khóa hai lần; để trống thì nó từ chối tạo khóa (thật sự muốn khóa không có mật khẩu thì
đặt `USE_PASSPHRASE = False`). Đã có khóa thì nó từ chối ghi đè, trừ khi đặt `OVERWRITE_EXISTING_KEY = True`.

- `update_app\keys\private_key.pem` — **BÍ MẬT**. Sao lưu vào nơi an toàn (USB/két mật khẩu). Thư mục `keys\`
  đã nằm trong `.gitignore`; `run_checks.py` của skill báo lỗi nếu nó lọt vào git.
- **Mất khóa = các máy đã cài không nhận bản mới nữa** (phải cài lại bằng
  `DucQuan-Setup.exe` đóng gói với khóa mới). Mỗi phần mềm nên có khóa riêng:
  xem phần khóa ký trong [HUONG_DAN_MAY_CHU_CAP_NHAT.md](HUONG_DAN_MAY_CHU_CAP_NHAT.md).
- Có mật khẩu bảo vệ khóa thì khi phát hành sẽ được hỏi, hoặc đặt biến môi trường `UPDATE_KEY_PASSPHRASE`.
- Không cần chép khóa công khai bằng tay: `publish.py` tự ghi nó vào gói.

### 2.3 Chọn nơi phát hành

Một trong hai cách (máy người dùng chỉ cần quyền **đọc**):

**a) Thư mục chia sẻ mạng nội bộ (cách A)** — đơn giản nhất, ví dụ `\\fileserver\releases`. Không phải chạy chương
trình nào.

**b) Máy chủ HTTP (cách B)** — một máy chủ web tĩnh trỏ vào thư mục phát hành. Ví dụ:

- Máy chủ nhỏ có sẵn trong dự án, `update_server\server.py`: mở tệp, sửa khối thông số ở đầu tệp (`HOST`, `PORT`,
  `RELEASE_ROOT`, `LOG_DIR`) rồi chạy tệp; không có tham số dòng lệnh. Máy người dùng tải qua
  `http://<máy chủ>:3838`. Từng bước: phần cách B (máy chủ HTTP) trong
  [HUONG_DAN_MAY_CHU_CAP_NHAT.md](HUONG_DAN_MAY_CHU_CAP_NHAT.md) và [update_server/README.md](../update_server/README.md).
- IIS: tạo Site trỏ vào `D:\releases`, thêm MIME type `.sig` → `text/plain` và `.json` (nếu chưa có).
- Đang có sẵn máy chủ FastAPI (ví dụ `http://192.168.1.10:3838`) thì gắn thêm thư mục tĩnh:

  ```python
  from fastapi.staticfiles import StaticFiles
  app.mount("/releases", StaticFiles(directory=r"D:\releases"), name="releases")
  ```

  khi đó `server` = `http://192.168.1.10:3838/releases`.

Dù chọn cách nào, nơi phát hành có cùng một định dạng: `<nơi phát hành>\<app_name>\latest.json`, `latest.json.sig`,
`packages\`, `DucQuan-Setup.exe`. Công cụ phát hành **ghi** vào đó qua thông số `RELEASE_ROOT` của `run_publish.py`;
máy người dùng **đọc** qua `server` (mục 2.4).

> Cơ chế cũ gọi API `/update/<app>/latest-version` **không còn dùng**. Updater chỉ đọc tệp tĩnh theo đường
> dẫn `<server>/<app_name>/latest.json`.

### 2.4 Sửa `data/update_information.json`

```json
{
    "Update_app": {
        "server": "\\\\fileserver\\releases",
        "app_name": "DucQuan",
        "current_version": "0.0.20",
        "exe_name": "DucQuan.exe",
        "public_key": ""
    }
}
```

| Trường | Ý nghĩa |
|---|---|
| `server` | Nơi phát hành (mục 2.3). JSON phải viết `\\` cho mỗi dấu `\`. |
| `app_name` | Phải **trùng** `APP_NAME_SYSTEM` trong `src/utils/constants.py`. Khác nhau → cập nhật tự động TẮT. |
| `current_version` | Phiên bản đang chạy. `publish.py` tự ghi vào gói — không cần sửa tay khi phát hành. |
| `exe_name` | Tên exe sau khi đóng gói (= `name` trong `assets/pyinstaller/exe_config.json` + `.exe`). |
| `public_key` | Khóa công khai. `publish.py` tự điền vào gói. Để trống thì Updater **từ chối** cài (trừ khi đặt `"allow_unsigned": true` — chỉ dùng khi thử nghiệm). |

### 2.5 Đóng gói Updater.exe và trình cài đặt

Cách 1 — `update_app\build_exe.py` (cần `.venv_update`): mở tệp, để nguyên `TARGET = "all"` rồi chạy tệp. Làm sau
khi đã có khóa ký (mục 2.2) và đã điền `server` (mục 2.4).

```python
TARGET = "all"        # "all" = cả hai tệp | "updater" = chỉ Updater.exe | "setup" = chỉ DucQuan-Setup.exe
```

Kết quả: `update_app\dist\Updater.exe` và `update_app\dist\DucQuan-Setup.exe`.

Cách 2 — chỉ cho `Updater.exe`: auto-py-to-exe (dùng `.venv_source` của phần mềm chính, đã có sẵn `pycryptodome`, `packaging`):

1. Mở auto-py-to-exe → *Settings* → *Configuration* → **Import Config From JSON File** → chọn
   `assets\pyinstaller\exe_config_updater.json` (onefile, không console, tên `Updater`,
   hidden import `Crypto.Signature.eddsa`).
2. *Settings* → *Output Directory* đặt `update_app\dist` (nơi công cụ phát hành tìm `Updater.exe` mặc định;
   để chỗ khác thì điền đường dẫn vào thông số `UPDATER_EXE` của `run_publish.py`).
3. Bấm **Convert .py to .exe**.

> Đường dẫn trong tệp cấu hình là tuyệt đối (`D:/Project/Window_App_Template/...`). Đổi thư mục dự án
> thì sửa lại các dòng `filenames`, `icon_file`, `pathex`.

Chỉ cần làm lại khi bạn sửa mã trong `update_app\updater\`; riêng `DucQuan-Setup.exe` còn phải làm lại khi đổi
`server`, `app_name`, `exe_name` hoặc khóa ký (đặt `TARGET = "setup"` trong `build_exe.py` rồi chạy). Mỗi lần phát
hành, `publish.py` đưa `Updater.exe` mới nhất vào gói, nên Updater trên máy người dùng cũng được cập nhật theo.

---

## 3. Quy trình MỖI LẦN ra phiên bản mới

**Bước 1 — Kiểm tra mã nguồn**

```powershell
cd D:\Project\Window_App_Template
.venv_source\Scripts\activate
python .claude\skills\python-windows-app-template\scripts\run_checks.py
```

**Bước 2 — Build phần mềm chính** bằng auto-py-to-exe, nạp cấu hình
`assets\pyinstaller\exe_config.json` (onefile, không console), xuất ra ví dụ `D:\Project\Window_App_Template\output`.

- Thư mục `data` chỉ đóng gói **`update_information.json`** (không đóng gói cả thư mục `data` vì trong đó
  có thể có `db_provision.json`, `backup\scheduler.json` chứa mật khẩu).
- Thêm tài nguyên mới (ảnh, tệp mẫu) → thêm `datas` tương ứng, nếu không bước chạy thử sẽ báo thiếu.

Tự chạy thử bản build (không mở giao diện, mã thoát 0 là đạt):

```powershell
.\output\DucQuan.exe --update-self-test; echo $LASTEXITCODE
```

**Bước 3 — Phát hành**: mở `update_app\run_publish.py`, xem lại khối thông số ở đầu tệp, lưu rồi chạy tệp.

```python
VERSION = ""                              # "" = tự tăng số cuối của bản đang phát hành (0.0.21 -> 0.0.22)
BUILD_DIR = "../output"                   # thư mục chứa DucQuan.exe vừa build (tính từ thư mục update_app)
RELEASE_ROOT = "//fileserver/releases"    # nơi phát hành nhìn từ máy này, tức nơi công cụ GHI tệp vào
NOTES = ""                                # "" = được hỏi khi chạy
FORCE_RESTART = False                     # True = bản vá khẩn
CONFIRM = True                            # True = in bảng tóm tắt rồi hỏi "Phát hành? [y/N]"
```

`BUILD_DIR` và `RELEASE_ROOT` điền một lần lúc thiết lập; bản thường không phải sửa gì thêm. Khi chạy:

- `VERSION = ""` → tự tăng số cuối của bản đang phát hành trong `latest.json` (`0.0.21` → `0.0.22`);
  chưa phát hành lần nào thì tăng từ `current_version` của `data\update_information.json`. Bản thử
  (`1.1.0b1`) hay nhảy số lớn (`1.0.0`) thì ghi rõ, ví dụ `VERSION = "1.0.0"`; phát hành xong trả về `""`.
- `NOTES = ""` → được hỏi ghi chú phát hành. Sau đó công cụ in bảng tóm tắt (phiên bản, bản build, nơi phát hành,
  ghi chú, có khởi động lại ngay không) rồi hỏi `Phát hành? [y/N]`.
- `CONFIRM = True` mà nơi chạy không nhận được bàn phím (ví dụ khung *Output* của trình soạn thảo) → công cụ dừng
  kèm lời giải thích, không phát hành. Hãy chạy trong cửa sổ lệnh (Terminal) hoặc nhấp đúp tệp.
- Khóa ký có mật khẩu thì được hỏi mật khẩu (hoặc đặt biến môi trường `UPDATE_KEY_PASSPHRASE`).

`publish.py` lần lượt: soi bí mật trong bản build → chạy thử `DucQuan.exe --update-self-test` → đọc khóa ký →
kiểm tra số phiên bản lớn hơn bản đang phát hành → chép `DucQuan-Setup.exe` ra nơi phát hành → nén gói (kèm
`Updater.exe` + `data\update_information.json` có `current_version` và `public_key` mới) → ký → ghi
`latest.json.sig` rồi `latest.json`.

Thông số đổi theo tình huống (phát hành xong nhớ trả về giá trị cũ):

| Đặt thông số | Khi nào dùng |
|---|---|
| `FORCE_RESTART = True` | Bản vá khẩn: phần mềm đang mở sẽ báo trước 2 phút rồi tự khởi động lại để cài. |
| `VERSION = "1.0.0"` | Tự chọn số phiên bản: nhảy số lớn, bản thử (`"1.1.0b1"`). |
| `NOTES = "Sửa lỗi đăng nhập"` | Điền sẵn ghi chú, không bị hỏi khi chạy. |
| `SELF_TEST = False` | Bản build cũ chưa hỗ trợ cờ `--update-self-test`. Hạn chế dùng. |
| `INCLUDE_UPDATER = False` | Không kèm Updater.exe vào gói (giữ Updater cũ trên máy người dùng). |
| `CONFIG_FILE = "<tệp>"` | Dùng tệp cấu hình khác thay cho `data\update_information.json` của dự án. |
| `CONFIRM = False` | Không hỏi xác nhận (chạy tự động/không người trông). |

Bảng đầy đủ các thông số, ví dụ theo tình huống và cách chạy tự động:
[HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md](HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md) mục 3.6, 3.7 và 7.

**Bước 4 — Kiểm tra trên một máy thử**: mở phần mềm, chờ ~5 phút, tắt hẳn, mở lại → xem phiên bản
mới trong log (`Cập nhật tự động: bật (phiên bản đang chạy ...)`).

Sau khi phát hành: máy đang mở phần mềm sẽ tải ngầm trong tối đa ~4 giờ và cài khi người dùng tắt phần
mềm. Máy đang tắt nhận bản mới ở lần mở kế tiếp (tải) và lần mở sau nữa (cài) — hoặc ngay khi họ tắt.

Quy tắc số phiên bản: chuẩn PEP 440, luôn **tăng**: `0.0.21`, `0.1.0`, `1.0.0`, `1.1.0b1` (bản thử).

---

## 4. Thu hồi một bản phát hành lỗi

Updater **không bao giờ hạ phiên bản** theo máy chủ. Muốn đưa mọi máy về bản cũ:

1. Lấy lại mã nguồn bản tốt (`git checkout <tag>`), build lại.
2. Phát hành với số phiên bản **cao hơn** bản lỗi, ví dụ bản lỗi `0.0.21` → phát hành `0.0.22` (nội dung của `0.0.20`).
   Để `VERSION = ""` trong `run_publish.py` là công cụ tự chọn đúng số đó.
3. Nên đặt `FORCE_RESTART = True` nếu bản lỗi gây hại; phát hành xong trả về `False`.

Trên một máy cụ thể, quay về bản liền trước (phần mềm phải đang tắt):

```powershell
cd $env:LOCALAPPDATA\Programs\DucQuan
.\Updater.exe rollback --relaunch
```

Phiên bản vừa gỡ được đánh dấu lỗi trên máy đó, không tự tải lại.

---

## 5. Cài đặt lần đầu cho máy người dùng

Mỗi lần phát hành, `publish.py` chép `DucQuan-Setup.exe` vào `<RELEASE_ROOT>\DucQuan\`. Trong exe đã đóng sẵn nơi tải
và khóa công khai, nên lần cài đầu cũng kiểm chữ ký số.

Người dùng mở `\\fileserver\releases\DucQuan` và **nhấp đúp `DucQuan-Setup.exe`**; qua web thì tải tệp đó về rồi chạy.

- Cài vào `%LOCALAPPDATA%\Programs\DucQuan` (không cần quyền admin, cập nhật không hiện UAC), tạo
  shortcut ở Start Menu + Desktop, rồi mở phần mềm.
- Tùy chọn: `--source`, `--install-dir`, `--no-desktop-shortcut`, `--no-shortcuts`, `--no-start`, `--quiet`.
- Triển khai hàng loạt: đặt `DucQuan-Setup.exe --no-start --quiet` vào GPO logon script.
- **Đừng cài vào `C:\Program Files`**: thư mục đó cần quyền admin để ghi, việc cập nhật tự động sẽ thất bại.

Máy đang dùng bản cũ (cơ chế hỏi "Cập nhật ngay?") phải cài lại một lần bằng `DucQuan-Setup.exe`; từ đó trở đi
mọi bản mới đều tự động. (Updater.exe mới chạy không tham số = `update`, nên bản cũ gọi nó vẫn cập nhật được.)

---

## 6. Xử lý sự cố trên máy người dùng

Mọi hoạt động của Updater được ghi vào `<thư mục cài đặt>\.updates\logs\updater.log`:

```powershell
cd $env:LOCALAPPDATA\Programs\DucQuan
Get-Content .updates\logs\updater.log -Tail 50 -Encoding UTF8
```

Log của phần mềm chính (dòng `services.update_service`) nằm ở thư mục log thông thường của phần mềm.

| Triệu chứng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| Không bao giờ cập nhật, log phần mềm không có dòng "Cập nhật tự động: bật" | Đang chạy mã nguồn; thiếu `Updater.exe` cạnh exe; `app_name` ≠ `APP_NAME_SYSTEM`; thiếu `exe_name` | Sửa `data\update_information.json`, đặt Updater.exe cạnh exe |
| `Thiếu chữ ký` / `Chữ ký bản kê khai KHÔNG hợp lệ` | Tệp trên máy chủ bị sửa tay, hoặc ký bằng khóa khác | Phát hành lại bằng đúng khóa |
| `Chưa cấu hình 'public_key'` | Máy được cài bằng cách chép tay tệp cấu hình chưa có khóa | Cài lại bằng `DucQuan-Setup.exe` |
| `Máy chủ trả lỗi HTTP 404` | Sai `server`, hoặc máy chủ web không phục vụ đúng thư mục | Mở thử `<server>/<app_name>/latest.json` bằng trình duyệt |
| `Bỏ qua phiên bản x (đã từng lỗi)` | Bản đó từng không chạy được trên máy này | Phát hành bản mới hơn; hoặc xóa `.updates\bad_versions.json` |
| `Chạy thử bản mới thất bại` | Bản build thiếu module/tài nguyên trên máy đó | Xem log phần mềm; sửa cấu hình đóng gói, phát hành bản mới |
| `Phần mềm (pid ...) chưa thoát sau 180 giây` | Phần mềm bị treo khi thoát | Tắt bằng Task Manager; lần mở sau sẽ cài |

Mã thoát của Updater: `0` không có gì mới · `10` có gói chờ / đã cài · `2` lỗi cấu hình · `3` đang bận
(trình cập nhật khác đang chạy) · `4` lỗi · `5` bản mới lỗi, đã quay về bản cũ.

Updater.exe đóng gói không có console nên `status`/`check` không in ra màn hình. Xem trạng thái bằng mã nguồn:

```powershell
cd D:\Project\Window_App_Template\update_app
python -m updater --install-dir "$env:LOCALAPPDATA\Programs\DucQuan" status
```

Cấu trúc thư mục `.updates` (ẩn) trên máy người dùng:

```
.updates\
├─ staged.json          gói đã tải xong, đang chờ cài (phần mềm chính cũng đọc tệp này)
├─ packages\            gói zip + bản sao latest.json và chữ ký của gói đang chờ
├─ new\                 nơi giải nén tạm khi đang cài
├─ backup\              tệp cũ + journal.json TRONG LÚC đang cài (để khôi phục khi mất điện)
├─ previous\            bản sao phiên bản liền trước (cho lệnh rollback)
├─ bad_versions.json    các phiên bản không chạy được trên máy này
└─ logs\updater.log
```

---

## 7. Bản đồ mã nguồn

| Tệp | Nhiệm vụ |
|---|---|
| `src/services/update_service.py` | Đọc cấu hình, kiểm tra điều kiện bật, gọi `Updater.exe stage/apply`, đọc `staged.json`, chạy thử `--update-self-test` |
| `src/main.py` | Hẹn giờ tải ngầm, báo trước + khởi động lại với bản vá khẩn, giao việc cài khi thoát / khi khởi động, xử lý cờ `--skip-update` và `--update-self-test` |
| `src/schedule_work/builtin_tasks.py` | Tác vụ "Kiểm tra cập nhật" (mặc định tắt) cho Admin đặt giờ riêng |
| `update_app/updater/cli.py` | Các lệnh `stage`, `apply`, `update`, `rollback`, `check`, `status`; khóa liên tiến trình; luôn mở lại phần mềm nếu đã hứa |
| `update_app/updater/stage.py` | Tải bản kê khai, kiểm chữ ký, tải gói, quản lý `staged.json`, đếm lần cài lỗi, danh sách bản lỗi |
| `update_app/updater/apply.py` | Giải nén, thay tệp có nhật ký, chạy thử, khôi phục, rollback, mở lại + theo dõi |
| `update_app/updater/manifest.py` | Định dạng `latest.json` và kiểm tra hợp lệ |
| `update_app/updater/signing.py` | Ký / kiểm chữ ký Ed25519 |
| `update_app/updater/source.py` | Đọc từ http(s) hoặc thư mục chia sẻ |
| `update_app/updater/fsutil.py`, `winapi.py` | Ghi tệp nguyên tử, thử lại khi tệp bị khóa, chặn zip-slip; mutex, chờ tiến trình, chạy tách rời |
| `update_app/updater/install.py` | Cài lần đầu (mã nguồn của `DucQuan-Setup.exe`), dùng chung `stage.py`/`apply.py` |
| `update_app/run_keygen.py` | Tạo cặp khóa ký (1 lần). Thông số ở đầu tệp: `USE_PASSPHRASE`, `OVERWRITE_EXISTING_KEY`, `KEY_FILE` |
| `update_app/build_exe.py` | Đóng gói `Updater.exe` và `DucQuan-Setup.exe`. Thông số: `TARGET` (`"all"` / `"updater"` / `"setup"`) |
| `update_app/run_audit.py` | Rà bản build tìm mật khẩu, khóa, tệp cấu hình nhạy cảm lọt vào. Thông số: `BUILD_DIR` |
| `update_app/run_publish.py` | Phát hành một phiên bản. Thông số: `VERSION`, `BUILD_DIR`, `RELEASE_ROOT`, `NOTES`, `FORCE_RESTART`, `CONFIRM`... |
| `update_app/launcher.py` | Dùng chung cho bốn tệp trên: tìm Python của `.venv_update`, in lỗi và giữ cửa sổ chờ Enter khi chạy xong |
| `update_app/tools/publish.py`, `audit.py`, `keygen.py` | Bộ máy của công cụ phát hành. Vẫn nhận tham số dòng lệnh vì các tệp `run_*.py` gọi chúng bằng `.venv_update`; không chạy trực tiếp trong các bước thường ngày |
| `update_server/server.py` | Máy chủ HTTP nhỏ, chỉ cho tải bản phát hành. Thông số ở đầu tệp: `HOST`, `PORT`, `RELEASE_ROOT`, `LOG_DIR`; không có tham số dòng lệnh |

Kiểm thử: `tests/test_update_service.py`, `tests/test_update_server.py` (`python -m unittest`) và `update_app/tests/`
(phía Updater, `python -m pytest`). `run_checks.py` của skill chạy cả hai.
