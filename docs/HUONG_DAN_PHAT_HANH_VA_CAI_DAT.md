# Hướng dẫn chi tiết: phát hành phiên bản và cài đặt lần đầu cho máy người dùng

Tài liệu này giải thích **từng bước** hai việc:

1. **Phát hành** — đưa một phiên bản mới của `DucQuan.exe` lên nơi phát hành (`update_app\run_publish.py`).
2. **Cài đặt lần đầu** — đưa phần mềm vào một máy chưa có (`DucQuan-Setup.exe`).

> Mới làm lần đầu? Bắt đầu từ [HUONG_DAN_MAY_CHU_CAP_NHAT.md](HUONG_DAN_MAY_CHU_CAP_NHAT.md): khóa ký, thư mục chung hoặc máy chủ nhỏ, từng bước một.
> Tài liệu này giải thích kỹ hơn từng thông số, từng bước và từng thông báo lỗi.

Sau lần cài đầu, máy người dùng **tự cập nhật**, không ai phải thao tác. Cơ chế cập nhật tự động, thu hồi
bản lỗi và xử lý sự cố trên máy người dùng xem thêm [HUONG_DAN_CAP_NHAT_PHAN_MEM.md](HUONG_DAN_CAP_NHAT_PHAN_MEM.md).

---

## 0. Tóm tắt nhanh

| Việc | Làm một lần | Mỗi lần |
|---|---|---|
| Phát hành | Tạo khóa ký, chọn nơi phát hành, sửa `data\update_information.json`, đóng gói `Updater.exe` + `DucQuan-Setup.exe`, điền thông số trong `update_app\run_publish.py` | Build `DucQuan.exe` → **chạy `update_app\run_publish.py`** → nhập ghi chú → gõ `y` |
| Cài máy mới | — | Người dùng mở thư mục phát hành → **nhấp đúp `DucQuan-Setup.exe`** |

### Cách làm chung: sửa thông số ở đầu tệp rồi chạy

Không có tham số dòng lệnh phải nhớ, không có tệp cài đặt JSON. Mỗi việc là **một tệp `.py`**; ngay đầu tệp có một
khối đóng khung `THÔNG SỐ ... — sửa ở đây rồi chạy tệp`:

| Việc | Tệp chạy (trong `update_app`) | Thông số ở đầu tệp | Xem mục |
|---|---|---|---|
| Tạo cặp khóa ký (một lần) | `run_keygen.py` | `USE_PASSPHRASE`, `OVERWRITE_EXISTING_KEY`, `KEY_FILE` | 2.2 |
| Đóng gói `Updater.exe` + `DucQuan-Setup.exe` | `build_exe.py` | `TARGET` | 2.4 |
| Rà bản build tìm bí mật lọt vào | `run_audit.py` | `BUILD_DIR` | 3.1 |
| Phát hành một phiên bản | `run_publish.py` | `VERSION`, `BUILD_DIR`, `RELEASE_ROOT`, `NOTES`, `FORCE_RESTART`, `CONFIRM`... | 2.5, 3 |

Việc nào cũng theo ba bước:

1. **Mở tệp** bằng trình soạn thảo (VS Code, Notepad...).
2. **Sửa giá trị** trong khối thông số rồi **lưu** tệp.
3. **Chạy tệp**, bằng một trong ba cách:
   - nhấp đúp tệp `.py` trong Explorer (nếu nhấp đúp lại mở trình soạn thảo thì dùng hai cách dưới);
   - mở tệp trong VS Code rồi bấm nút **Run** (▷ *Run Python File*, chạy trong Terminal);
   - gõ `python <tên tệp>` trong cửa sổ lệnh, ví dụ `python update_app\run_publish.py`.

Điều cần biết:

- Chạy bằng Python nào trên máy cũng được: các tệp này tự tìm Python của môi trường ảo `update_app\.venv_update`
  (mục 2.1) để làm việc thật.
- Chạy xong, cửa sổ dừng ở dòng `Nhấn Enter để đóng...` để bạn kịp đọc kết quả. Gặp lỗi, kể cả lỗi ngoài dự kiến,
  nội dung lỗi được in ra và cửa sổ vẫn chờ Enter chứ không tự đóng.
- Đường dẫn tương đối trong khối thông số được tính từ thư mục `update_app`. Đường dẫn Windows viết bằng dấu `/`
  cho gọn (`"D:/releases"`, `"//fileserver/releases"`) hoặc chuỗi thô `r"\\fileserver\releases"`; trong chuỗi thường,
  mỗi dấu `\` phải viết thành `\\`.
- `True` / `False` viết hoa chữ đầu, không đặt trong dấu nháy.
- Tên `publish.py` trong tài liệu này là bộ máy `update_app\tools\publish.py`. Bạn không chạy nó trực tiếp:
  `run_publish.py` đổi khối thông số thành tham số rồi gọi nó bằng `.venv_update`.

---

## 1. Bức tranh tổng thể

```
 MÁY PHÁT HÀNH (bạn)              NƠI PHÁT HÀNH                          MÁY NGƯỜI DÙNG
 ┌──────────────────────┐        (thư mục chia sẻ hoặc web tĩnh)         %LOCALAPPDATA%\Programs\DucQuan\
 │ output\DucQuan.exe   │        ┌───────────────────────────────┐       ┌──────────────────────────────┐
 │ update_app\          │ ghi ─▶ │ DucQuan\latest.json           │ ◀─đọc─│ DucQuan.exe                  │
 │   run_publish.py     │        │ DucQuan\latest.json.sig       │       │ Updater.exe                  │
 │   keys\private_key   │        │ DucQuan\packages\*.zip        │       │ data\update_information.json │
 │   dist\Updater.exe   │        │ DucQuan\DucQuan-Setup.exe     │       │ .updates\ (ẩn)               │
 └──────────────────────┘        └───────────────────────────────┘       └──────────────────────────────┘
```

Thuật ngữ:

| Từ | Nghĩa |
|---|---|
| **Nơi phát hành** | Thư mục chứa các bản phát hành. Máy người dùng chỉ cần quyền **đọc**. |
| `RELEASE_ROOT` | Đường dẫn tới nơi phát hành **nhìn từ máy của bạn** — nơi `publish.py` **ghi** vào. Là một thông số ở đầu tệp `update_app\run_publish.py`. |
| `server` | Đường dẫn/URL tới nơi phát hành **nhìn từ máy người dùng** — nơi Updater và `DucQuan-Setup.exe` **đọc**. Nằm trong `data\update_information.json`. |
| `latest.json` | "Bảng tin" cho biết bản mới nhất là gì, gói zip ở đâu, mã băm SHA-256 bao nhiêu. |
| `latest.json.sig` | Chữ ký số của `latest.json`, tạo bằng khóa bí mật của bạn. Máy người dùng chỉ tin bản có chữ ký đúng. |
| Gói (package) | Tệp zip chứa toàn bộ phần mềm của một phiên bản. |

`RELEASE_ROOT` và `server` trỏ về **cùng một thư mục**, chỉ khác cách nhìn. Có hai cách đặt nơi phát hành
(cách dựng từng loại: [HUONG_DAN_MAY_CHU_CAP_NHAT.md](HUONG_DAN_MAY_CHU_CAP_NHAT.md)):

| Trường hợp | `RELEASE_ROOT` (`run_publish.py`) | `server` (`update_information.json`) |
|---|---|---|
| **Cách A** — thư mục chia sẻ | `"//fileserver/releases"` | `"\\\\fileserver\\releases"` |
| **Cách B** — máy chủ cập nhật `update_server\server.py` (hoặc web tĩnh khác) phục vụ `D:\releases` ở gốc | `"D:/releases"` | `"http://192.168.1.10:3838"` |
| FastAPI gắn `D:\releases` ở `/releases` | `"D:/releases"` | `"http://192.168.1.10:3838/releases"` |

Ở cách B, `"D:/releases"` là khi bạn phát hành ngay trên máy chủ. Phát hành từ máy khác thì chia sẻ thư mục đó cho
riêng tài khoản phát hành rồi điền đường dẫn chia sẻ (ví dụ `"//fileserver/update_releases"`); máy người dùng vẫn
tải qua HTTP. `RELEASE_ROOT` trong `run_publish.py` và `RELEASE_ROOT` trong `update_server\server.py` phải trỏ tới
cùng một thư mục.

Máy người dùng luôn đọc `<server>/DucQuan/latest.json` (`DucQuan` = `app_name`). Mở thử địa chỉ đó trên
trình duyệt hoặc Explorer: thấy nội dung JSON là cấu hình đúng.

> Trong JSON (`update_information.json`), dấu `\` phải viết thành `\\`. Trong `run_publish.py` (chuỗi Python), dùng
> `/` cho gọn (`"D:/releases"`, `"//fileserver/releases"`) hoặc chuỗi thô `r"\\fileserver\releases"`.

---

## 2. Chuẩn bị một lần

### 2.1 Môi trường ảo cho `update_app`

```powershell
cd D:\Project\Window_App_Template\update_app
py -3 -m venv .venv_update          # Python 3.12 trở lên
.venv_update\Scripts\python -m pip install -r requirements.txt
```

Chỉ phải gõ các lệnh này một lần. Các tệp `run_keygen.py`, `build_exe.py`, `run_audit.py` và `run_publish.py` tự
dùng môi trường này (qua `launcher.py`), không cần kích hoạt mỗi lần. Chưa tạo môi trường thì chúng dừng với thông
báo `Chưa có môi trường ảo .venv_update` kèm hai lệnh cần chạy.

### 2.2 Tạo khóa ký

Làm **một lần** cho cả vòng đời của mỗi phần mềm. Mở `update_app\run_keygen.py`, xem lại khối thông số (thường để
nguyên) rồi chạy tệp:

```python
USE_PASSPHRASE = True             # True = hỏi một mật khẩu để bảo vệ tệp khóa bí mật (khuyên dùng)
OVERWRITE_EXISTING_KEY = False    # True = GHI ĐÈ khóa đang có (NGUY HIỂM)
KEY_FILE = ""                     # "" = update_app/keys/private_key.pem
```

| Thông số | Ý nghĩa | Khi nào đổi |
|---|---|---|
| `USE_PASSPHRASE` | `True`: hỏi mật khẩu bảo vệ khóa, nhập hai lần; mỗi lần phát hành phải nhập lại mật khẩu này. Để trống mật khẩu thì công cụ từ chối tạo khóa. `False`: khóa không có mật khẩu, ai chép được `private_key.pem` là ký được bản phát hành. | Chỉ đặt `False` khi thật sự muốn khóa không có mật khẩu. |
| `OVERWRITE_EXISTING_KEY` | `False`: đã có khóa thì từ chối ghi đè. `True`: ghi đè khóa đang có; mọi máy đã cài chỉ tin khóa cũ nên sẽ không nhận bản mới nữa. | Chỉ bật khi mất khóa, lộ khóa hoặc chưa máy nào cài; xong đặt lại `False`. |
| `KEY_FILE` | Nơi ghi khóa bí mật; `public_key.txt` nằm cùng thư mục. `""` = `update_app\keys\private_key.pem`. | Hầu như không: `build_exe.py` luôn đọc khóa công khai ở `update_app\keys\public_key.txt`. Nếu vẫn đổi, điền cùng đường dẫn vào `KEY_FILE` của `run_publish.py`. |

Cửa sổ hiện ra (mật khẩu không hiện khi gõ):

```
Mật khẩu bảo vệ khóa:
Nhập lại:
Khóa bí mật : D:\Project\Window_App_Template\update_app\keys\private_key.pem
Khóa công khai: <chuỗi khóa công khai>

Nhấn Enter để đóng...
```

Khóa dùng để làm gì, mỗi phần mềm một khóa hay dùng chung, mất/lộ khóa thì sao: xem phần khóa ký trong
[HUONG_DAN_MAY_CHU_CAP_NHAT.md](HUONG_DAN_MAY_CHU_CAP_NHAT.md).

- `update_app\keys\private_key.pem` là **bí mật**: sao lưu ra nơi an toàn (kèm mật khẩu), không đưa lên git (đã có
  trong `.gitignore`), không gửi cho ai.
- **Mất khóa = các máy đã cài không nhận bản mới nữa** (phải cài lại từng máy). Vì vậy đừng đặt
  `OVERWRITE_EXISTING_KEY = True` khi đã có máy cài.
- Khóa công khai **không** cần chép tay: `publish.py` tự ghi vào gói.

### 2.3 Chọn nơi phát hành và sửa `data\update_information.json`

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

| Trường | Ghi chú |
|---|---|
| `server` | Xem bảng ở mục 1: ví dụ trên là cách A; cách B thì ghi `"http://192.168.1.10:3838"`. Đây cũng là nguồn mà `DucQuan-Setup.exe` dùng khi bị chép đi nơi khác. |
| `app_name` | Phải trùng `APP_NAME_SYSTEM` trong `src/utils/constants.py`, nếu khác thì cập nhật tự động **tắt**. |
| `current_version` | Bản đang chạy. `publish.py` tự ghi số mới vào gói. Chưa phát hành lần nào thì đây là gốc để tự tăng. |
| `exe_name` | `name` trong `assets\pyinstaller\exe_config.json` + `.exe`. |
| `public_key` | Để trống; `publish.py` tự điền vào gói. |

### 2.4 Đóng gói `Updater.exe` và `DucQuan-Setup.exe`

Làm **sau khi** đã có khóa ký (mục 2.2) và đã điền `server` (mục 2.3), vì nơi tải và khóa công khai được đóng sẵn
vào `DucQuan-Setup.exe`. Mở `update_app\build_exe.py`, chọn `TARGET` rồi chạy tệp:

```python
TARGET = "all"
```

| `TARGET` | Tạo ra trong `update_app\dist` | Khi nào dùng |
|---|---|---|
| `"all"` | `Updater.exe` và `DucQuan-Setup.exe` | Lần đầu, hoặc khi không chắc. |
| `"updater"` | Chỉ `Updater.exe` | Làm lại khi sửa mã trong `update_app\updater\`. |
| `"setup"` | Chỉ `DucQuan-Setup.exe` | Làm lại khi sửa mã trong `update_app\updater\`, hoặc khi đổi `server` / `app_name` / `exe_name` / khóa ký. |

Mỗi tệp đóng gói xong được báo bằng một dòng `Đã tạo ...\update_app\dist\Updater.exe`. Đặt giá trị khác ba giá trị
trên thì công cụ dừng: `TARGET = '...' không hợp lệ. Chọn một trong: all, updater, setup.`

Riêng `Updater.exe` có thể đóng gói bằng auto-py-to-exe với `assets\pyinstaller\exe_config_updater.json`
(*Output Directory* = `update_app\dist`).

### 2.5 Điền thông số trong `update_app\run_publish.py`

Mở `update_app\run_publish.py`. Khối thông số ở đầu tệp (ở đây đã rút gọn chú thích):

```python
VERSION = ""                              # "" = tự tăng số cuối của bản đang phát hành (0.0.20 -> 0.0.21)
BUILD_DIR = "../output"                   # thư mục chứa DucQuan.exe sau khi build
RELEASE_ROOT = "//fileserver/releases"    # nơi phát hành NHÌN TỪ MÁY NÀY, tức nơi công cụ GHI tệp vào
NOTES = ""                                # "" = được hỏi khi chạy
FORCE_RESTART = False                     # True = bản vá khẩn
CONFIRM = True                            # True = in bảng tóm tắt rồi hỏi "Phát hành? [y/N]"

# ── Ít khi phải sửa ──
SELF_TEST = True
INCLUDE_UPDATER = True
COPY_SETUP = True
CONFIG_FILE = ""        # mặc định: ../data/update_information.json
KEY_FILE = ""           # mặc định: keys/private_key.pem
UPDATER_EXE = ""        # mặc định: dist/Updater.exe
SETUP_EXE = ""          # mặc định: dist/<app_name>-Setup.exe
```

Lúc chuẩn bị chỉ cần điền đúng **hai** thông số. Các thông số còn lại đổi theo từng lần phát hành; bảng đầy đủ ở mục 3.6.

| Thông số | Ý nghĩa | Khi nào đổi |
|---|---|---|
| `BUILD_DIR` | Thư mục chứa `DucQuan.exe` sau khi build. Tương đối thì tính từ thư mục `update_app`. Mẫu để `"../output"` (= `D:\Project\Window_App_Template\output`). | Khi build ra thư mục khác. |
| `RELEASE_ROOT` | Nơi phát hành nhìn từ máy bạn: lấy giá trị ở bảng mục 1 (cách A hoặc cách B). **Bắt buộc điền**; giá trị có sẵn trong mẫu chỉ là ví dụ. | Một lần lúc chuẩn bị, và khi đổi nơi phát hành. |

Để trống một trong hai thì công cụ dừng, ví dụ: `Chưa điền RELEASE_ROOT ở đầu tệp run_publish.py.`

Tệp này không chứa mật khẩu hay khóa (mật khẩu khóa ký được hỏi lúc chạy), có thể đưa lên git.

---

## 3. Phát hành một phiên bản mới

### 3.1 Bước 1 — Build `DucQuan.exe`

Mở auto-py-to-exe trong `.venv_source`, nạp `assets\pyinstaller\exe_config.json`, xuất vào thư mục `output`
của dự án. Tự kiểm tra nhanh (không mở giao diện, mã thoát 0 là đạt):

```powershell
.\output\DucQuan.exe --update-self-test; echo $LASTEXITCODE
```

Phần mềm cần tự kết nối SQL Server hoặc tự gửi email mà người dùng không phải nhập mật khẩu thì nhúng cấu hình và
khóa bí mật **trước khi build** (`tools\embed_db_config.py`, `tools\embed_secrets.py`): xem
[HUONG_DAN_KHOA_BI_MAT.md](HUONG_DAN_KHOA_BI_MAT.md).

**Rà riêng bản build (không bắt buộc).** `run_publish.py` luôn tự soi bản build trước khi phát hành. Muốn kiểm tra
sớm, ngay sau khi build: mở `update_app\run_audit.py`, xem `BUILD_DIR = "../output"` đã đúng chưa rồi chạy tệp.

| Dòng in ra | Nghĩa |
|---|---|
| `LỖI: ...` | Tệp hoặc giá trị không được phép nằm trong gói. `run_publish.py` sẽ **dừng** phát hành cho tới khi sửa xong. |
| `CẢNH BÁO: ...` | Exe có nhúng cấu hình CSDL hoặc khóa bí mật đã làm rối. Đây là chủ ý của bạn khi dùng hai công cụ nhúng ở trên, nên vẫn phát hành được; tài khoản tương ứng phải có quyền tối thiểu. |
| `Không phát hiện tệp nhạy cảm.` | Không có lỗi nào. |

### 3.2 Bước 2 — Phát hành

Mở `update_app\run_publish.py`, xem lại khối thông số, lưu rồi chạy tệp. Bản thường không phải sửa gì:
`VERSION = ""` tự tăng số, `NOTES = ""` được hỏi khi chạy. Cửa sổ hiện ra:

```
Ghi chú phát hành (Enter để bỏ trống): Sửa lỗi đăng nhập
  Phiên bản   : 0.0.21
  Bản build   : D:\Project\Window_App_Template\output
  Nơi phát hành: \\fileserver\releases
  Ghi chú     : Sửa lỗi đăng nhập
  Khởi động lại ngay: không
Phát hành? [y/N] y
Mật khẩu khóa ký:
...
Đã phát hành DucQuan 0.0.21

Nhấn Enter để đóng...
```

Từng dòng nghĩa là gì:

- `Ghi chú phát hành`: chỉ hỏi khi `NOTES = ""`. Điền sẵn `NOTES` thì không hỏi.
- Bảng tóm tắt và câu `Phát hành? [y/N]`: có khi `CONFIRM = True`. Gõ `y` rồi Enter để phát hành. Trả lời khác thì
  công cụ in `Đã hủy.` và chưa ghi gì ra nơi phát hành.
- Sau khi gõ `y`, công cụ soi bí mật và chạy thử bản build (mục 3.4), rồi mới hỏi `Mật khẩu khóa ký`: đó là mật
  khẩu đã đặt lúc tạo khóa (mục 2.2), không hiện khi gõ.
- Phần `...` là nội dung `latest.json` vừa ghi.

`CONFIRM = True` cần bàn phím để hỏi. Nơi chạy không nhận được bàn phím (ví dụ khung *Output* của trình soạn thảo)
thì công cụ **dừng kèm lời giải thích, không phát hành**: hãy chạy trong cửa sổ lệnh (Terminal) hoặc nhấp đúp tệp.
Chỉ đặt `CONFIRM = False` khi chạy tự động, không có người trông (mục 7).

### 3.3 Số phiên bản được chọn thế nào

| Tình huống | Kết quả |
|---|---|
| `VERSION = ""`, nơi phát hành đã có `latest.json` bản `0.0.21` | `0.0.22` (tăng số **cuối**) |
| `VERSION = ""`, chưa phát hành lần nào, `current_version` = `0.0.20` | `0.0.21` |
| `VERSION = ""`, bản đang phát hành là bản thử `1.1.0b1` | Dừng, yêu cầu ghi rõ số phiên bản vào `VERSION` |
| Muốn nhảy số lớn (`0.0.22` → `1.0.0`) hoặc phát hành bản thử | Ghi rõ: `VERSION = "1.0.0"` (bản thử: `VERSION = "1.1.0b1"`) |
| `VERSION` nhỏ hơn hoặc bằng bản đang phát hành | Dừng: "Phiên bản ... phải lớn hơn bản đang phát hành" |

Phát hành xong một bản có ghi rõ số thì **trả `VERSION` về `""`**. Nếu quên, lần sau công cụ dừng ở dòng cuối của
bảng (số ghi sẵn không còn lớn hơn bản đang phát hành) chứ không phát hành nhầm.

Số phiên bản theo chuẩn PEP 440 và luôn **tăng**. Updater không bao giờ hạ phiên bản, nên muốn thu hồi
bản lỗi thì phát hành lại mã cũ với số **cao hơn**.

### 3.4 `publish.py` làm gì, theo đúng thứ tự

`run_publish.py` đổi khối thông số thành tham số rồi gọi `tools\publish.py` bằng `.venv_update`. Từ đó:

| # | Việc | Dừng phát hành khi |
|---|---|---|
| 1 | Nhận thông số từ `run_publish.py`; tính số phiên bản; hỏi ghi chú và xác nhận | chưa điền `BUILD_DIR`/`RELEASE_ROOT`; `CONFIRM = True` mà nơi chạy không nhận được bàn phím; bạn trả lời khác `y` |
| 2 | Đọc `data\update_information.json` lấy `app_name`, `exe_name`, `server` | thiếu `exe_name`; không thấy `<BUILD_DIR>\DucQuan.exe`; không thấy `dist\Updater.exe` hoặc `dist\DucQuan-Setup.exe` |
| 3 | **Soi bí mật** trong bản build (`tools\audit.py`): `.env`, `db_provision.json`, khóa bí mật (`*.pem`, `*.key`...), mật khẩu... Tệp `.pem` chỉ gồm chứng chỉ công khai, như `certifi\cacert.pem` của thư viện `requests`, được cho qua. Exe có nhúng cấu hình CSDL hoặc khóa bí mật đã làm rối thì chỉ in `CẢNH BÁO` (mục 3.1) | tìm thấy thông tin nhạy cảm |
| 4 | **Chạy thử** `DucQuan.exe --update-self-test` (nạp mọi trang, kiểm tra ảnh, không mở giao diện); bỏ qua khi `SELF_TEST = False` | mã thoát khác 0 — thường do thiếu `datas`/`hiddenimports` |
| 5 | Đọc khóa bí mật; khóa có mật khẩu thì hỏi (hoặc lấy biến môi trường `UPDATE_KEY_PASSPHRASE`). Khóa khác `public_key` trong cấu hình thì cảnh báo | không thấy khóa; sai mật khẩu |
| 6 | So số phiên bản với `latest.json` hiện có; kiểm tra chưa có gói cùng số trong `packages\` | số mới không lớn hơn; đã có gói cùng tên |
| 7 | Chép `DucQuan-Setup.exe` ra nơi phát hành (không đổi thì bỏ qua; `COPY_SETUP = False` thì không chép) | nó được đóng gói với `server` hoặc khóa đã cũ |
| 8 | Nén gói: mọi tệp trong `BUILD_DIR` + `Updater.exe` + **bản mới** của `data\update_information.json` (đã ghi `current_version` mới và `public_key`) | — |
| 9 | Tính SHA-256, viết `latest.json`, **ký** thành `latest.json.sig`, lưu bản sao vào `history\` | — |

Ghi tệp an toàn: mỗi tệp được ghi ra `.tmp` rồi đổi tên; chữ ký được ghi **trước** `latest.json`. Máy
người dùng đọc đúng lúc đang phát hành chỉ thấy chữ ký không khớp và thử lại lần sau, không bao giờ cài
nhầm gói ghi dở.

### 3.5 Kết quả ở nơi phát hành

```
\\fileserver\releases\
└── DucQuan\
    ├── latest.json              ← bản mới nhất
    ├── latest.json.sig          ← chữ ký của latest.json
    ├── DucQuan-Setup.exe        ← cài lần đầu (đã đóng sẵn nơi tải và khóa công khai)
    ├── packages\
    │   ├── DucQuan-0.0.20.zip
    │   └── DucQuan-0.0.21.zip
    └── history\
        ├── 0.0.21.json
        └── 0.0.21.json.sig
```

Ví dụ `latest.json`:

```json
{
  "app_name": "DucQuan",
  "version": "0.0.21",
  "package": "packages/DucQuan-0.0.21.zip",
  "sha256": "9f2c...e41a",
  "size": 48213377,
  "released_at": "2026-12-13T08:15:02+00:00",
  "force_restart": false,
  "self_test": true,
  "notes": "Sửa lỗi đăng nhập"
}
```

Không sửa tay `latest.json`: sửa xong chữ ký không còn khớp và **mọi máy từ chối** bản đó.

### 3.6 Bảng thông số của `run_publish.py`

| Thông số | Ý nghĩa | Khi nào đổi |
|---|---|---|
| `VERSION` | Số phiên bản. `""` = tự tăng số cuối của bản đang phát hành (mục 3.3). | Muốn tự chọn số: nhảy số lớn (`"1.0.0"`), bản thử (`"1.1.0b1"`). Phát hành xong trả về `""`. |
| `BUILD_DIR` | Thư mục chứa bản build, trong đó phải có `DucQuan.exe`. | Khi build ra thư mục khác `output`. |
| `RELEASE_ROOT` | Nơi phát hành nhìn từ máy này, tức nơi công cụ ghi tệp vào (mục 1). | Khi đổi nơi phát hành; hoặc tạm thời, để phát hành thử vào một thư mục riêng. |
| `NOTES` | Ghi chú phát hành. Người dùng không thấy; ghi vào `latest.json` và hiện trên trang chủ của máy chủ cập nhật. `""` = được hỏi khi chạy. | Điền sẵn khi không muốn bị hỏi. Lần sau nhớ sửa hoặc trả về `""`, nếu không ghi chú cũ bị dùng lại. |
| `FORCE_RESTART` | `True` = bản vá khẩn: phần mềm đang mở báo trước 2 phút rồi tự khởi động lại để cài. | Chỉ khi cần mọi máy nhận bản mới ngay. Phát hành xong trả về `False`, nếu không bản sau cũng bắt mọi máy khởi động lại. |
| `CONFIRM` | `True` = in bảng tóm tắt rồi hỏi `Phát hành? [y/N]`; nơi chạy không nhận được bàn phím thì dừng, không phát hành. `False` = không hỏi gì. | Đặt `False` khi chạy tự động, không có người trông (mục 7). |
| `SELF_TEST` | `True` = chạy thử `DucQuan.exe --update-self-test` trước khi phát hành, và yêu cầu Updater trên máy người dùng chạy thử lại sau khi thay tệp. | Chỉ đặt `False` cho bản build cũ chưa hỗ trợ cờ này. Hạn chế dùng. |
| `INCLUDE_UPDATER` | `True` = kèm `Updater.exe` vào gói, nên Updater trên máy người dùng cũng được cập nhật. | Đặt `False` khi muốn máy người dùng giữ Updater cũ. |
| `COPY_SETUP` | `True` = chép `DucQuan-Setup.exe` ra nơi phát hành để cài cho máy mới. | Đặt `False` khi không muốn đụng tới trình cài đặt đang nằm ở nơi phát hành. |
| `CONFIG_FILE` | Tệp cấu hình cập nhật. `""` = `data\update_information.json` của dự án. | Phát hành bằng một cấu hình cập nhật khác. |
| `KEY_FILE` | Khóa bí mật dùng để ký. `""` = `update_app\keys\private_key.pem`. | Khóa được cất ở nơi khác. |
| `UPDATER_EXE` | `Updater.exe` đưa vào gói. `""` = `update_app\dist\Updater.exe`. | `Updater.exe` được đóng gói ra thư mục khác. |
| `SETUP_EXE` | Trình cài lần đầu. `""` = `update_app\dist\DucQuan-Setup.exe`. | Trình cài đặt được đóng gói ra thư mục khác. |

Đường dẫn tương đối trong mọi thông số được tính từ thư mục `update_app`.

### 3.7 Ví dụ theo tình huống

Với mỗi dòng: sửa thông số trong `run_publish.py` như cột giữa, lưu, rồi chạy tệp.

| Muốn | Đặt thông số | Sau khi phát hành |
|---|---|---|
| Bản thường, số tự tăng | Không sửa gì (`VERSION = ""`, `NOTES = ""`) | — |
| Bản vá khẩn, số tự tăng | `FORCE_RESTART = True` | Trả về `FORCE_RESTART = False` |
| Ra bản lớn | `VERSION = "1.0.0"`, `NOTES = "Giao diện mới"` | Trả về `VERSION = ""`, `NOTES = ""` |
| Ra bản thử | `VERSION = "1.1.0b1"` | Lần phát hành kế tiếp vẫn phải ghi rõ `VERSION` (mục 3.3) |
| Phát hành thử vào thư mục riêng, không đụng nơi phát hành thật | `RELEASE_ROOT = "D:/releases_test"` | Trả `RELEASE_ROOT` về nơi phát hành thật |
| Thu hồi bản lỗi | Build lại mã của bản tốt, để `VERSION = ""` (số mới cao hơn bản lỗi); bản lỗi gây hại thì thêm `FORCE_RESTART = True` | Trả về `FORCE_RESTART = False` |
| Chạy tự động (máy build), không hỏi gì | `CONFIRM = False`, `NOTES = "Bản đêm"`, rồi chạy theo mục 7 | — |

### 3.8 Sau khi phát hành

- Máy đang mở phần mềm: trong 1–5 phút đầu sau khi mở rồi cứ 4 giờ/lần, phần mềm chạy ngầm `Updater.exe stage`
  để tải gói. Người dùng tắt phần mềm → bản mới được cài. Lần mở sau là bản mới.
- Máy đang tắt: lần mở kế tiếp tải về, cài khi tắt (hoặc lần mở sau nữa).
- Kiểm tra trên một máy thử: mở phần mềm, chờ ~5 phút, tắt hẳn, mở lại, xem phiên bản trong log.

---

## 4. Cài đặt lần đầu cho máy người dùng

### 4.1 Vì sao cần bước này

Updater chỉ cập nhật được máy **đã có** phần mềm: nó nằm trong thư mục cài đặt và đọc
`data\update_information.json` ở đó. Máy mới chưa có gì, nên cần `DucQuan-Setup.exe` đưa bản đầu tiên vào.
Sau đó mọi bản mới đều tự động.

`DucQuan-Setup.exe` viết bằng Python (`update_app\updater\install.py`), đóng gói thành exe bằng `build_exe.py`
(mục 2.4) vì máy người dùng không có Python. Mỗi lần phát hành, `publish.py` chép nó ra nơi phát hành.

### 4.2 Cách cài (người dùng làm)

**Thư mục chia sẻ:** mở `\\fileserver\releases\DucQuan` trong Explorer → **nhấp đúp `DucQuan-Setup.exe`**.

**Qua web:** mở địa chỉ máy chủ cập nhật, bấm *Tải trình cài đặt* rồi chạy tệp vừa tải.

Windows có thể hiện "Windows protected your PC" vì exe chưa có chứng chỉ ký mã: bấm *More info* → *Run anyway*.
Không cần quyền admin. Xong, phần mềm tự mở và có biểu tượng ở Start Menu + Desktop. Cài lỗi thì cửa sổ dừng
lại để người dùng đọc/chụp lỗi.

### 4.3 `DucQuan-Setup.exe` lấy gói từ đâu

Theo thứ tự, dùng cái đầu tiên có:

1. Tham số `--source` nếu bạn truyền.
2. **Thư mục chứa exe**, nếu ở đó có `latest.json` — trường hợp chạy thẳng từ thư mục chia sẻ.
3. **Địa chỉ đóng sẵn** `<server>/<app_name>`, ghi vào lúc đóng gói. Nhờ vậy tệp tải về `Downloads` hay chép qua
   USB vẫn biết tải từ đâu.

Đổi `server` hoặc khóa ký thì phải đóng gói lại (`TARGET = "setup"` trong `build_exe.py`, mục 2.4); quên thì
`publish.py` dừng và nhắc.

### 4.4 `DucQuan-Setup.exe` làm gì, theo đúng thứ tự

| # | Việc | Ghi chú |
|---|---|---|
| 1 | Chọn nguồn (mục 4.3), kiểm tra phần mềm có đang chạy không | đang chạy → dừng, yêu cầu đóng phần mềm |
| 2 | Tải `latest.json` + chữ ký, **kiểm chữ ký số** bằng khóa công khai đóng sẵn trong exe | sai → dừng |
| 3 | Tải gói zip, **so SHA-256** với `latest.json` | lệch → dừng |
| 4 | Thay tệp trong `%LOCALAPPDATA%\Programs\DucQuan` (hoặc `--install-dir`), có nhật ký như Updater | lỗi giữa chừng → trả lại như trước khi cài |
| 5 | Chạy thử `DucQuan.exe --update-self-test` | không chạy được → trả lại như trước khi cài |
| 6 | Tạo shortcut `DucQuan.lnk` ở Start Menu và Desktop | |
| 7 | Mở phần mềm | trừ khi có `--no-start` |

### 4.5 Kết quả trên máy người dùng

```
%LOCALAPPDATA%\Programs\DucQuan\          (ví dụ C:\Users\an\AppData\Local\Programs\DucQuan)
├── DucQuan.exe
├── Updater.exe
├── data\
│   └── update_information.json         ← current_version + public_key do publish.py ghi
└── .updates\                           ← thư mục làm việc của Updater (ẩn): gói tải về, bản sao lưu, log
```

Vì sao cài vào `%LOCALAPPDATA%` mà không phải `C:\Program Files`: người dùng tự ghi được thư mục này, nên
Updater thay tệp được mà **không cần quyền admin, không hiện UAC**. Cài vào `Program Files` thì cập nhật tự
động sẽ thất bại.

### 4.6 Tùy chọn của `DucQuan-Setup.exe`

| Tùy chọn | Tác dụng |
|---|---|
| `--source <thư mục hoặc URL>` | Nguồn tải (thư mục chứa `latest.json`) |
| `--install-dir <thư mục>` | Cài chỗ khác (phải là thư mục người dùng ghi được) |
| `--no-desktop-shortcut` | Không tạo biểu tượng ngoài Desktop |
| `--no-shortcuts` | Không tạo biểu tượng nào |
| `--no-start` | Cài xong không mở phần mềm |
| `--quiet` | Lỗi thì thoát luôn, không chờ nhấn Enter |

Mã thoát: `0` đã cài · `2` lỗi cấu hình · `3` phần mềm đang chạy · `4` lỗi (mạng, chữ ký, ghi tệp...).

### 4.7 Triển khai cho nhiều máy

- **GPO logon script** (miền Active Directory): đặt lệnh
  `\\fileserver\releases\DucQuan\DucQuan-Setup.exe --no-start --quiet`. Chạy lại trên máy đã cài vẫn an toàn,
  nhưng tốn thời gian tải; nên chỉ chạy khi chưa có `%LOCALAPPDATA%\Programs\DucQuan\DucQuan.exe`.
- Gửi đường dẫn `\\fileserver\releases\DucQuan` qua email/chat để người dùng tự nhấp.

### 4.8 Máy đang dùng bản cũ

- Máy cài theo cơ chế cũ (hỏi "Cập nhật ngay?") hoặc chép tay vào chỗ khác: chạy `DucQuan-Setup.exe` **một lần**.
  Từ đó trở đi tự động.
- Bản cũ nằm ở chỗ khác vẫn còn đó; xóa shortcut cũ để người dùng không mở nhầm.
- Nơi phát hành từng dùng bộ cài PowerShell cũ có thể còn hai tệp `install.*`: xóa đi để không ai chạy nhầm, vì bộ
  cài đó không kiểm chữ ký số.

---

## 5. Lỗi thường gặp

| Thông báo | Nguyên nhân / cách xử lý |
|---|---|
| `Chưa điền RELEASE_ROOT ở đầu tệp run_publish.py.` (hoặc `BUILD_DIR`) | Thông số đang để trống: điền theo mục 2.5. |
| `Thiếu --release-root: điền RELEASE_ROOT ở đầu tệp run_publish.py (hoặc truyền tham số này)` | Chỉ gặp khi gọi thẳng `tools\publish.py` mà thiếu tham số (tương tự với `--build-dir`). Hãy chạy `run_publish.py`; gọi thẳng thì xem mục 7. |
| `CONFIRM = True nhưng nơi chạy không nhận được bàn phím (ví dụ khung Output của trình soạn thảo) nên không hỏi xác nhận được...` | Chưa có gì được phát hành. Chạy trong cửa sổ lệnh (Terminal) hoặc nhấp đúp tệp; nếu chấp nhận phát hành không hỏi thì đặt `CONFIRM = False` trong `run_publish.py`. |
| `Đã hủy.` | Bạn không gõ `y` ở câu `Phát hành? [y/N]`. Chưa có gì được ghi; chạy lại khi sẵn sàng. |
| `Không thấy DucQuan.exe trong ...` | Chưa build, hoặc `BUILD_DIR` sai. |
| `Không thấy ...\Updater.exe. Đóng gói trước: chạy build_exe.py (TARGET = "updater")` / `...-Setup.exe ... (TARGET = "setup")` | Chạy `build_exe.py` (mục 2.4). |
| `...-Setup.exe được đóng gói với cấu hình cũ` | Đã đổi `server`/khóa: đặt `TARGET = "setup"` trong `build_exe.py`, chạy, rồi phát hành lại. |
| `Không thấy khóa ký ...` | Chép thư mục `keys` từ máy phát hành cũ, hoặc tạo khóa (mục 2.2). |
| `Sai mật khẩu khóa ký, hoặc tệp khóa bị hỏng.` | Chạy lại và nhập đúng mật khẩu đã đặt lúc tạo khóa. Tệp khóa hỏng thì lấy lại từ bản sao lưu. |
| `DỪNG PHÁT HÀNH - bản build chứa thông tin nhạy cảm` | `exe_config.json` đóng gói nhầm tệp có mật khẩu; sửa `datas` rồi build lại. |
| `CẢNH BÁO: DucQuan.exe nhúng cấu hình CSDL (mật khẩu SQL)...` hoặc `...nhúng khóa bí mật của ứng dụng...` | Không phải lỗi, vẫn phát hành. Exe đang mang giá trị đã làm rối do `tools\embed_db_config.py` / `tools\embed_secrets.py` tạo; tài khoản tương ứng phải có quyền tối thiểu ([HUONG_DAN_KHOA_BI_MAT.md](HUONG_DAN_KHOA_BI_MAT.md)). |
| `DỪNG PHÁT HÀNH - DucQuan.exe --update-self-test trả mã ...` | Thiếu module/ảnh trong bản build; xem phần lỗi in ra, thêm `hiddenimports`/`datas`. |
| `Phiên bản X phải lớn hơn bản đang phát hành Y. Để trống số phiên bản (VERSION = "" trong run_publish.py) thì công cụ tự tăng.` | Thường do quên trả `VERSION` về `""` sau lần phát hành trước. Đặt `VERSION = ""`, hoặc ghi một số lớn hơn `Y`. |
| `Bản hiện tại 1.1.0b1 không phải dạng số thuần; hãy ghi rõ số phiên bản (VERSION trong run_publish.py, hoặc --version)` | Sau bản thử phải tự chọn số: điền `VERSION`, ví dụ `"1.1.0"`. |
| `Phiên bản không hợp lệ: '...'` (dòng cuối của một đoạn `Traceback`) | `VERSION` không theo chuẩn PEP 440. Viết dạng `"1.0.1"`, `"1.1.0b1"`. |
| `Đã có gói ...\packages\DucQuan-0.0.22.zip` | Lần phát hành trước dừng giữa chừng (ví dụ mất mạng) khi gói đã ghi xong mà `latest.json` chưa kịp đổi. Điền `VERSION` cao hơn một số (`"0.0.23"`) rồi phát hành lại; xong trả về `""`. |
| `Không thay được ...-Setup.exe: đang có máy chạy trình cài đặt...` | Chờ một lát rồi phát hành lại. |
| `Chưa có môi trường ảo .venv_update` | Làm mục 2.1. |
| `TARGET = '...' không hợp lệ. Chọn một trong: all, updater, setup.` (`build_exe.py`) | Sửa `TARGET` thành một trong ba giá trị đó (mục 2.4). |
| `Không thấy ...\keys\public_key.txt...` (`build_exe.py`) | Chưa có khóa thì chạy `run_keygen.py` (mục 2.2); đã có khóa ở máy khác thì chép cả thư mục `keys` sang. |
| `Đã có khóa tại ...` (`run_keygen.py`) | Khóa đã được tạo từ trước: không cần tạo lại. Chỉ ghi đè khi mất hoặc lộ khóa, bằng `OVERWRITE_EXISTING_KEY = True` (mục 2.2). |
| `Mật khẩu trống: khóa bí mật sẽ không được bảo vệ...` (`run_keygen.py`) | Chạy lại và nhập một mật khẩu. Thật sự muốn khóa không có mật khẩu thì đặt `USE_PASSPHRASE = False`. |
| `Không thấy thư mục build ... Build phần mềm trước, hoặc sửa BUILD_DIR.` (`run_audit.py`) | Chưa build, hoặc `BUILD_DIR` trong `run_audit.py` sai. |
| `DucQuan.exe đang chạy...` (Setup) | Đóng hẳn phần mềm ở khay hệ thống rồi chạy lại. |
| `Chữ ký bản kê khai KHÔNG hợp lệ` (Setup) | Setup.exe cũ (trước khi đổi khóa) hoặc `latest.json` bị sửa; tải lại Setup.exe từ nơi phát hành, vẫn lỗi thì phát hành lại. |
| `SHA-256 của gói tải về không khớp` (Setup) | Gói bị hỏng/bị sửa; chạy lại, vẫn lỗi thì phát hành lại. |
| Cài xong nhưng không tự cập nhật | `server` không truy cập được từ máy đó, hoặc `app_name` khác `APP_NAME_SYSTEM`; xem `.updates\logs\updater.log` ([HUONG_DAN_CAP_NHAT_PHAN_MEM.md](HUONG_DAN_CAP_NHAT_PHAN_MEM.md) mục 6). |

---

## 6. Câu hỏi thường gặp

**Phát hành có làm phần mềm đang mở của người dùng bị tắt không?** Không. Gói chỉ được tải ngầm và cài khi
người dùng tự tắt. Chỉ bản phát hành với `FORCE_RESTART = True` mới báo trước 2 phút rồi tự khởi động lại.

**Phát hành dở dang (mất mạng giữa chừng) thì sao?** Chạy lại `run_publish.py`. Máy người dùng không cài nhầm gói
ghi dở, vì `latest.json` được đổi sau cùng (mục 3.4). Nếu công cụ báo `Đã có gói ...` cho đúng số phiên bản đó thì
điền `VERSION` cao hơn một số rồi phát hành lại; xong trả `VERSION` về `""`.

**Sửa trình cài đặt thì làm sao đưa ra nơi phát hành?** Sửa `update_app\updater\install.py`, đặt
`TARGET = "setup"` trong `build_exe.py` rồi chạy, lần phát hành sau `publish.py` tự chép bản mới.

**Đổi máy chủ (`server`) thì sao?** Sửa `server` trong `data\update_information.json`, đóng gói lại
`DucQuan-Setup.exe` (mục 2.4) rồi phát hành một bản.
Các máy tải bản đó từ máy chủ **cũ** (nên giữ máy chủ cũ chạy tới khi mọi máy đã cập nhật), từ đó trở đi đọc
máy chủ mới. Các bước: xem phần đổi nơi phát hành trong [HUONG_DAN_MAY_CHU_CAP_NHAT.md](HUONG_DAN_MAY_CHU_CAP_NHAT.md).

**Có cần gửi khóa công khai cho người dùng không?** Không. `publish.py` ghi khóa công khai vào
`data\update_information.json` bên trong mỗi gói.

**Xóa bớt gói cũ trong `packages\` được không?** Được, trừ gói của bản đang ghi trong `latest.json`. Nên giữ
vài bản gần nhất để có thể phát hành lại khi cần.

---

## 7. Phụ lục: dành cho tự động hóa (máy build, CI)

Các bước ở trên không cần tới mục này. Chỉ đọc khi muốn phát hành mà không có người trông.

**Chạy `run_publish.py` không người trông:**

1. Trong `run_publish.py`: đặt `CONFIRM = False` (không hỏi gì), điền sẵn `NOTES` nếu cần ghi chú.
2. Khóa ký có mật khẩu: đặt biến môi trường `UPDATE_KEY_PASSPHRASE` cho phiên chạy; đừng ghi mật khẩu vào tệp.
3. Chạy kèm `--no-pause` để tệp không dừng chờ Enter khi xong:

```powershell
$env:UPDATE_KEY_PASSPHRASE = "<mật khẩu khóa>"
python update_app\run_publish.py --no-pause
```

Mã thoát `0` là đã phát hành; khác `0` là đã dừng, lý do được in ra. `--no-pause` dùng được với cả `run_keygen.py`,
`run_audit.py` và `build_exe.py`.

**Gọi thẳng bộ máy.** `tools\publish.py`, `tools\keygen.py` và `tools\audit.py` vẫn nhận tham số dòng lệnh, vì các
tệp `run_*.py` gọi chúng bằng Python của `.venv_update`. Xem danh sách tham số:

```powershell
cd update_app
.venv_update\Scripts\python tools\publish.py --help
```

Mỗi thông số của `run_publish.py` ứng với một tham số của `tools\publish.py`:

| Thông số | Tham số |
|---|---|
| `VERSION`, `BUILD_DIR`, `RELEASE_ROOT`, `NOTES` | `--version`, `--build-dir`, `--release-root`, `--notes` |
| `FORCE_RESTART = True` | `--force-restart` |
| `CONFIRM = True` / `CONFIRM = False` | `--confirm` / `-y` |
| `SELF_TEST = False`, `INCLUDE_UPDATER = False`, `COPY_SETUP = False` | `--no-self-test`, `--no-updater`, `--no-setup` |
| `CONFIG_FILE`, `KEY_FILE`, `UPDATER_EXE`, `SETUP_EXE` | `--config`, `--key`, `--updater`, `--setup` |

Tham số gõ thêm sau `run_publish.py` được chuyển nguyên văn cho `tools\publish.py` và thắng thông số ở đầu tệp, ví dụ
`python update_app\run_publish.py --notes "Bản đêm" --no-pause`. Khi gọi thẳng `tools\publish.py`, đường dẫn tương
đối được tính từ thư mục đang đứng, không phải từ `update_app`.
