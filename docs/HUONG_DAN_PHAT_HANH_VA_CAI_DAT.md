# Hướng dẫn chi tiết: phát hành phiên bản và cài đặt lần đầu cho máy người dùng

Tài liệu này giải thích **từng bước** hai việc:

1. **Phát hành** — đưa một phiên bản mới của `DucQuan.exe` lên nơi phát hành (`update_app\tools\publish.py`).
2. **Cài đặt lần đầu** — đưa phần mềm vào một máy chưa có (`DucQuan-Setup.exe`).

> Mới làm lần đầu? Bắt đầu từ [HUONG_DAN_MAY_CHU_CAP_NHAT.md](HUONG_DAN_MAY_CHU_CAP_NHAT.md): khóa ký, thư mục chung hoặc máy chủ nhỏ, từng bước một.
> Tài liệu này giải thích kỹ hơn từng lệnh.

Sau lần cài đầu, máy người dùng **tự cập nhật**, không ai phải thao tác. Cơ chế cập nhật tự động, thu hồi
bản lỗi và xử lý sự cố trên máy người dùng xem thêm [HUONG_DAN_CAP_NHAT_PHAN_MEM.md](HUONG_DAN_CAP_NHAT_PHAN_MEM.md).

---

## 0. Tóm tắt nhanh

| Việc | Làm một lần | Mỗi lần |
|---|---|---|
| Phát hành | Tạo khóa ký, chọn nơi phát hành, sửa `data\update_information.json`, đóng gói `Updater.exe` + `DucQuan-Setup.exe`, điền `update_app\publish_settings.json` | Build `DucQuan.exe` → **nhấp đúp `update_app\run_publish.py`** → nhập ghi chú → gõ `y` |
| Cài máy mới | — | Người dùng mở thư mục phát hành → **nhấp đúp `DucQuan-Setup.exe`** |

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
| `release_root` | Đường dẫn tới nơi phát hành **nhìn từ máy của bạn** — nơi `publish.py` **ghi** vào. |
| `server` | Đường dẫn/URL tới nơi phát hành **nhìn từ máy người dùng** — nơi Updater và `DucQuan-Setup.exe` **đọc**. Nằm trong `data\update_information.json`. |
| `latest.json` | "Bảng tin" cho biết bản mới nhất là gì, gói zip ở đâu, mã băm SHA-256 bao nhiêu. |
| `latest.json.sig` | Chữ ký số của `latest.json`, tạo bằng khóa bí mật của bạn. Máy người dùng chỉ tin bản có chữ ký đúng. |
| Gói (package) | Tệp zip chứa toàn bộ phần mềm của một phiên bản. |

`release_root` và `server` trỏ về **cùng một thư mục**, chỉ khác cách nhìn:

| Trường hợp | `release_root` (publish_settings.json) | `server` (update_information.json) |
|---|---|---|
| Thư mục chia sẻ | `//fileserver/releases` | `\\\\fileserver\\releases` |
| Web tĩnh phục vụ `D:\releases` ở gốc | `D:/releases` | `http://10.239.2.63:3838` |
| FastAPI gắn `D:\releases` ở `/releases` | `D:/releases` | `http://10.239.2.63:3838/releases` |

Máy người dùng luôn đọc `<server>/DucQuan/latest.json` (`DucQuan` = `app_name`). Mở thử địa chỉ đó trên
trình duyệt hoặc Explorer: thấy nội dung JSON là cấu hình đúng.

> Trong JSON, dấu `\` phải viết thành `\\`. Với `publish_settings.json` có thể dùng `/` cho gọn
> (`D:/releases`, `//fileserver/releases`).

---

## 2. Chuẩn bị một lần

### 2.1 Môi trường ảo cho `update_app`

```powershell
cd D:\Project\Window_App_Template\update_app
py -3 -m venv .venv_update          # Python 3.12 trở lên
.venv_update\Scripts\python -m pip install -r requirements.txt
```

`build_exe.py` và `run_publish.py` tự dùng môi trường này, không cần kích hoạt mỗi lần.

### 2.2 Tạo khóa ký

```powershell
.venv_update\Scripts\python tools\keygen.py --passphrase
```

Khóa dùng để làm gì, mỗi phần mềm một khóa hay dùng chung, mất/lộ khóa thì sao: [HUONG_DAN_MAY_CHU_CAP_NHAT.md](HUONG_DAN_MAY_CHU_CAP_NHAT.md) mục 1.

- `update_app\keys\private_key.pem` là **bí mật**: sao lưu ra nơi an toàn, không đưa lên git (đã có trong
  `.gitignore`), không gửi cho ai.
- **Mất khóa = các máy đã cài không nhận bản mới nữa** (phải cài lại từng máy). Đừng chạy
  `keygen.py --force` khi đã có máy cài.
- Khóa công khai **không** cần chép tay: `publish.py` tự ghi vào gói.

### 2.3 Chọn nơi phát hành và sửa `data\update_information.json`

```json
{
    "Update_app": {
        "server": "http://10.239.2.63:3838",
        "app_name": "DucQuan",
        "current_version": "0.0.20",
        "exe_name": "DucQuan.exe",
        "public_key": ""
    }
}
```

| Trường | Ghi chú |
|---|---|
| `server` | Xem bảng ở mục 1. Đây cũng là nguồn mà `DucQuan-Setup.exe` dùng khi bị chép đi nơi khác. |
| `app_name` | Phải trùng `APP_NAME_SYSTEM` trong `src/utils/constants.py`, nếu khác thì cập nhật tự động **tắt**. |
| `current_version` | Bản đang chạy. `publish.py` tự ghi số mới vào gói. Chưa phát hành lần nào thì đây là gốc để tự tăng. |
| `exe_name` | `name` trong `assets\pyinstaller\exe_config.json` + `.exe`. |
| `public_key` | Để trống; `publish.py` tự điền vào gói. |

### 2.4 Đóng gói `Updater.exe` và `DucQuan-Setup.exe`

Nhấp đúp `update_app\build_exe.py`, hoặc:

```powershell
cd update_app
python build_exe.py              # cả hai tệp -> update_app\dist
python build_exe.py updater      # chỉ Updater.exe: khi sửa mã trong updater\
python build_exe.py setup        # chỉ DucQuan-Setup.exe: khi sửa mã trong updater\, đổi server, app_name, exe_name hoặc khóa
```

Riêng `Updater.exe` có thể đóng gói bằng auto-py-to-exe với `assets\pyinstaller\exe_config_updater.json`
(*Output Directory* = `update_app\dist`).

### 2.5 Điền `update_app\publish_settings.json`

```json
{
    "build_dir": "../output",
    "release_root": "D:/releases",
    "notes": ""
}
```

| Khóa | Ý nghĩa | Mặc định của mẫu |
|---|---|---|
| `build_dir` | Thư mục chứa `DucQuan.exe` sau khi build. Tương đối thì tính từ thư mục `update_app`. | `../output` (= `D:\Project\Window_App_Template\output`) |
| `release_root` | Nơi phát hành nhìn từ máy bạn (mục 1). | trống — **bắt buộc điền** |
| `notes` | Ghi chú dùng khi bạn không nhập gì. | trống |

Tệp này không chứa bí mật, có thể đưa lên git.

---

## 3. Phát hành một phiên bản mới

### 3.1 Bước 1 — Build `DucQuan.exe`

Mở auto-py-to-exe trong `.venv_source`, nạp `assets\pyinstaller\exe_config.json`, xuất vào thư mục `output`
của dự án. Tự kiểm tra nhanh (không mở giao diện, mã thoát 0 là đạt):

```powershell
.\output\DucQuan.exe --update-self-test; echo $LASTEXITCODE
```

### 3.2 Bước 2 — Phát hành

**Cách A — không gõ tham số (khuyên dùng):** nhấp đúp `update_app\run_publish.py`. Cửa sổ hiện ra:

```
Ghi chú phát hành (Enter để bỏ trống): Sửa lỗi đăng nhập
  Phiên bản   : 0.0.21
  Bản build   : D:\Project\Window_App_Template\output
  Nơi phát hành: D:\releases
  Ghi chú     : Sửa lỗi đăng nhập
  Khởi động lại ngay: không
Phát hành? [y/N] y
Mật khẩu khóa ký:
...
Đã phát hành DucQuan 0.0.21

Nhấn Enter để đóng...
```

**Cách B — gõ đủ tham số** (trong `update_app`, đã kích hoạt `.venv_update`):

```powershell
python tools\publish.py --version 0.0.21 --build-dir ..\output --release-root D:\releases --notes "Sửa lỗi đăng nhập"
```

Hai cách cho kết quả như nhau. Có thể trộn: `python run_publish.py --force-restart` vẫn lấy đường dẫn từ tệp cài đặt.
**Tham số gõ trên dòng lệnh luôn thắng tệp cài đặt.**

### 3.3 Số phiên bản được chọn thế nào

| Tình huống | Kết quả |
|---|---|
| Không ghi `--version`, nơi phát hành đã có `latest.json` bản `0.0.21` | `0.0.22` (tăng số **cuối**) |
| Không ghi `--version`, chưa phát hành lần nào, `current_version` = `0.0.20` | `0.0.21` |
| Bản đang phát hành là bản thử `1.1.0b1` | Dừng, yêu cầu ghi rõ `--version` |
| Muốn nhảy số lớn (`0.0.22` → `1.0.0`) hoặc phát hành bản thử | Ghi rõ: `python run_publish.py --version 1.0.0` |
| Ghi `--version` nhỏ hơn hoặc bằng bản đang phát hành | Dừng: "Phiên bản ... phải lớn hơn bản đang phát hành" |

Số phiên bản theo chuẩn PEP 440 và luôn **tăng**. Updater không bao giờ hạ phiên bản, nên muốn thu hồi
bản lỗi thì phát hành lại mã cũ với số **cao hơn**.

### 3.4 `publish.py` làm gì, theo đúng thứ tự

| # | Việc | Dừng phát hành khi |
|---|---|---|
| 1 | Đọc tham số và `publish_settings.json`; tính số phiên bản; hỏi ghi chú và xác nhận | thiếu `build_dir`/`release_root`; bạn trả lời khác `y` |
| 2 | Đọc `data\update_information.json` lấy `app_name`, `exe_name`, `server` | thiếu `exe_name`; không thấy `<build_dir>\DucQuan.exe`; không thấy `dist\Updater.exe` hoặc `dist\DucQuan-Setup.exe` |
| 3 | **Soi bí mật** trong bản build (`tools\audit.py`): `.env`, `db_provision.json`, khóa bí mật (`*.pem`, `*.key`...), mật khẩu... Tệp `.pem` chỉ gồm chứng chỉ công khai, như `certifi\cacert.pem` của thư viện `requests`, được cho qua | tìm thấy thông tin nhạy cảm |
| 4 | **Chạy thử** `DucQuan.exe --update-self-test` (nạp mọi trang, kiểm tra ảnh, không mở giao diện) | mã thoát khác 0 — thường do thiếu `datas`/`hiddenimports` |
| 5 | Đọc khóa bí mật; khóa có mật khẩu thì hỏi (hoặc lấy biến môi trường `UPDATE_KEY_PASSPHRASE`). Khóa khác `public_key` trong cấu hình thì cảnh báo | không thấy khóa; sai mật khẩu |
| 6 | So số phiên bản với `latest.json` hiện có | số mới không lớn hơn |
| 7 | Chép `DucQuan-Setup.exe` ra nơi phát hành (không đổi thì bỏ qua) | nó được đóng gói với `server` hoặc khóa đã cũ |
| 8 | Nén gói: mọi tệp trong `build_dir` + `Updater.exe` + **bản mới** của `data\update_information.json` (đã ghi `current_version` mới và `public_key`) | đã có gói cùng tên |
| 9 | Tính SHA-256, viết `latest.json`, **ký** thành `latest.json.sig`, lưu bản sao vào `history\` | — |

Ghi tệp an toàn: mỗi tệp được ghi ra `.tmp` rồi đổi tên; chữ ký được ghi **trước** `latest.json`. Máy
người dùng đọc đúng lúc đang phát hành chỉ thấy chữ ký không khớp và thử lại lần sau, không bao giờ cài
nhầm gói ghi dở.

### 3.5 Kết quả ở nơi phát hành

```
D:\releases\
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

### 3.6 Các tùy chọn

| Tùy chọn | Dùng khi |
|---|---|
| `--version X` | Muốn tự chọn số (nhảy số lớn, bản thử `1.1.0b1`). |
| `--notes "..."` | Ghi chú; có tham số này thì không được hỏi ghi chú. |
| `--force-restart` | Bản vá khẩn: phần mềm đang mở báo trước 2 phút rồi tự khởi động lại để cài. |
| `-y` | Không hỏi xác nhận (chạy tự động). |
| `--build-dir`, `--release-root` | Ghi đè giá trị trong `publish_settings.json`. |
| `--settings <tệp>` | Dùng tệp cài đặt khác (ví dụ một tệp cho nơi phát hành thử nghiệm). |
| `--config <tệp>` | Dùng cấu hình cập nhật khác thay cho `data\update_information.json`. |
| `--no-updater` | Không kèm `Updater.exe` (máy người dùng giữ Updater cũ). |
| `--no-setup` | Không chép `DucQuan-Setup.exe` ra nơi phát hành. |
| `--no-self-test` | Bản build cũ chưa hỗ trợ `--update-self-test`. Hạn chế dùng. |

### 3.7 Ví dụ theo tình huống

```powershell
# Bản thường: nhấp đúp update_app\run_publish.py

# Bản vá khẩn, số tự tăng
python update_app\run_publish.py --force-restart

# Ra bản lớn
python update_app\run_publish.py --version 1.0.0 --notes "Giao diện mới"

# Phát hành thử vào thư mục riêng, không đụng nơi phát hành thật
python update_app\run_publish.py --release-root D:\releases_test

# Chạy tự động (máy build), không hỏi gì
$env:UPDATE_KEY_PASSPHRASE = "<mật khẩu khóa>"     # chỉ đặt trong phiên, đừng ghi vào tệp
update_app\.venv_update\Scripts\python update_app\tools\publish.py -y --notes "Bản đêm"
```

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

`DucQuan-Setup.exe` viết bằng Python (`update_app\updater\install.py`), đóng gói thành exe bằng
`python build_exe.py setup` vì máy người dùng không có Python. `publish.py` chép nó ra nơi phát hành.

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

Đổi `server` hoặc khóa ký thì phải đóng gói lại; quên thì `publish.py` dừng và nhắc.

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
| `Thiếu --release-root: truyền tham số này hoặc điền 'release_root'...` | Chưa điền `publish_settings.json` (mục 2.5). |
| `Không thấy DucQuan.exe trong ...` | Chưa build, hoặc `build_dir` sai. |
| `Không thấy ...\Updater.exe` / `...-Setup.exe. Đóng gói trước...` | Chạy `python build_exe.py` (mục 2.4). |
| `...-Setup.exe được đóng gói với cấu hình cũ` | Đã đổi `server`/khóa: chạy `python build_exe.py setup` rồi phát hành lại. |
| `Không thấy khóa ký ...` | Chép thư mục `keys` từ máy phát hành cũ, hoặc tạo khóa (mục 2.2). |
| `DỪNG PHÁT HÀNH - bản build chứa thông tin nhạy cảm` | `exe_config.json` đóng gói nhầm tệp có mật khẩu; sửa `datas` rồi build lại. |
| `DỪNG PHÁT HÀNH - DucQuan.exe --update-self-test trả mã ...` | Thiếu module/ảnh trong bản build; xem phần lỗi in ra, thêm `hiddenimports`/`datas`. |
| `Phiên bản X phải lớn hơn bản đang phát hành Y` | Tăng số phiên bản, hoặc bỏ `--version` để tự tăng. |
| `Bản hiện tại 1.1.0b1 không phải dạng số thuần; hãy ghi rõ --version` | Sau bản thử phải tự chọn số. |
| `Đã hủy (chạy không người trông thì thêm -y).` | Bạn không gõ `y`, hoặc chạy không có bàn phím; thêm `-y`. |
| `Chưa có môi trường ảo .venv_update` | Làm mục 2.1. |
| `DucQuan.exe đang chạy...` (Setup) | Đóng hẳn phần mềm ở khay hệ thống rồi chạy lại. |
| `Chữ ký bản kê khai KHÔNG hợp lệ` (Setup) | Setup.exe cũ (trước khi đổi khóa) hoặc `latest.json` bị sửa; tải lại Setup.exe từ nơi phát hành, vẫn lỗi thì phát hành lại. |
| `SHA-256 của gói tải về không khớp` (Setup) | Gói bị hỏng/bị sửa; chạy lại, vẫn lỗi thì phát hành lại. |
| Cài xong nhưng không tự cập nhật | `server` không truy cập được từ máy đó, hoặc `app_name` khác `APP_NAME_SYSTEM`; xem `.updates\logs\updater.log` ([HUONG_DAN_CAP_NHAT_PHAN_MEM.md](HUONG_DAN_CAP_NHAT_PHAN_MEM.md) mục 6). |

---

## 6. Câu hỏi thường gặp

**Phát hành có làm phần mềm đang mở của người dùng bị tắt không?** Không. Gói chỉ được tải ngầm và cài khi
người dùng tự tắt. Chỉ `--force-restart` mới báo trước 2 phút rồi tự khởi động lại.

**Sửa trình cài đặt thì làm sao đưa ra nơi phát hành?** Sửa `update_app\updater\install.py`, chạy
`python build_exe.py setup`, lần phát hành sau `publish.py` tự chép bản mới.

**Đổi máy chủ (`server`) thì sao?** Sửa `server` trong `data\update_information.json`, đóng gói lại
`DucQuan-Setup.exe` (mục 2.4) rồi phát hành một bản.
Các máy tải bản đó từ máy chủ **cũ** (nên giữ máy chủ cũ chạy tới khi mọi máy đã cập nhật), từ đó trở đi đọc
máy chủ mới. Các bước: [HUONG_DAN_MAY_CHU_CAP_NHAT.md](HUONG_DAN_MAY_CHU_CAP_NHAT.md) mục 7.

**Có cần gửi khóa công khai cho người dùng không?** Không. `publish.py` ghi khóa công khai vào
`data\update_information.json` bên trong mỗi gói.

**Xóa bớt gói cũ trong `packages\` được không?** Được, trừ gói của bản đang ghi trong `latest.json`. Nên giữ
vài bản gần nhất để có thể phát hành lại khi cần.
