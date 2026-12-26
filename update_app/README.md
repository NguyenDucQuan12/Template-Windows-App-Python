# Update App — Cập nhật phần mềm tự động, người dùng không phải thao tác gì

Dự án này tạo ra **Updater.exe** đi kèm phần mềm chính (`src/main.py`, đóng gói thành `DucQuan.exe`)
và các công cụ để **phát hành** phiên bản mới.

> Làm lần đầu, từng bước một (khóa ký, thư mục chung, máy chủ nhỏ):
> [docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md](../docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md).
> Hướng dẫn đầy đủ (thiết lập, phát hành, thu hồi bản lỗi, xử lý sự cố):
> [docs/HUONG_DAN_CAP_NHAT_PHAN_MEM.md](../docs/HUONG_DAN_CAP_NHAT_PHAN_MEM.md); riêng phát hành và cài lần đầu:
> [docs/HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md](../docs/HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md). Tệp này tóm tắt cho người sửa mã Updater.

## 1. Kế hoạch / cách hoạt động

```
 MÁY PHÁT HÀNH (lập trình viên)              NƠI PHÁT HÀNH                     MÁY NGƯỜI DÙNG
 ┌───────────────────────────┐        (thư mục chia sẻ \\server\releases     %LOCALAPPDATA%\Programs\DucQuan
 │ 1. build DucQuan.exe      │         hoặc web tĩnh http(s)://...)         ┌──────────────────────────────┐
 │ 2. run_publish.py         │──────▶  DucQuan/latest.json  (+ .sig)  ◀────│ DucQuan.exe (phần mềm)       │
 │    - đóng gói zip         │         DucQuan/packages/DucQuan-x.y.z.zip   │ Updater.exe (trình cập nhật) │
 │    - ký bằng khóa bí mật  │         DucQuan/DucQuan-Setup.exe            │ data/update_information.json │
 └───────────────────────────┘                                              │ .updates/ (ẩn)               │
                                                                            └──────────────────────────────┘
```

Trên máy người dùng, mọi thứ diễn ra **im lặng**:

| Thời điểm | Phần mềm chính làm gì | Updater.exe làm gì |
|---|---|---|
| 1–5 phút sau khi mở (ngẫu nhiên), rồi 4 giờ/lần | chạy `Updater.exe stage` ở luồng nền | tải `latest.json`, **kiểm chữ ký**, tải gói zip, **kiểm SHA-256**, lưu vào `.updates/` |
| Người dùng tắt phần mềm | thấy có gói chờ → chạy `Updater.exe apply --wait-pid <pid>` | chờ phần mềm tắt hẳn → thay tệp → chạy thử → lần mở sau là bản mới |
| Người dùng mở phần mềm mà còn gói chờ (VD lần trước tắt máy ngang) | chạy `Updater.exe apply --relaunch` rồi thoát ngay | cài → **tự mở lại phần mềm** (chậm hơn bình thường 2–3 giây) |
| Bản vá khẩn (phát hành với `FORCE_RESTART = True`) | tải xong → báo trước 2 phút → tự khởi động lại | cài → tự mở lại phần mềm |

Các cơ chế an toàn:

- **Chữ ký số Ed25519**: chỉ gói do bạn ký (khóa bí mật nằm ở máy phát hành) mới được cài. Ai đó
  giả mạo máy chủ/thư mục chia sẻ cũng không đẩy được mã lạ xuống máy người dùng.
- **Không bao giờ hỏng giữa chừng**: tệp cũ được *đổi tên* sang `.updates/backup` rồi tệp mới được
  đổi tên vào chỗ (cùng ổ đĩa → tức thời). Nhật ký `journal.json` được ghi trước khi thay tệp; nếu
  mất điện giữa chừng, lần chạy sau Updater tự khôi phục.
- **Chạy thử trước khi chốt**: sau khi thay tệp, Updater chạy `<exe> --update-self-test` (nạp mọi
  module/trang, kiểm tra ảnh, không mở giao diện). Lỗi → khôi phục bản cũ ngay, đánh dấu bản lỗi.
  `publish.py` cũng chạy đúng bước này trên máy phát hành trước khi công bố.
- **Tự quay về bản cũ**: sau khi mở lại, nếu bản mới thoát với mã lỗi trong 20 giây đầu, Updater
  khôi phục bản cũ và không tải lại bản lỗi đó nữa.
- **Không lặp vô hạn**: cài lỗi 3 lần thì bỏ phiên bản đó; khi cài lỗi, Updater mở lại phần mềm kèm
  `--skip-update` để phần mềm không cố cài tiếp.
- **Updater tự cập nhật chính nó**: Windows cho phép đổi tên tệp exe đang chạy (đã kiểm chứng), nên
  gói mới có thể mang theo Updater.exe mới.
- **Không cần quyền admin, không hiện UAC**: phần mềm cài vào `%LOCALAPPDATA%\Programs\<tên>` — thư
  mục người dùng tự ghi được. *(Nếu cài vào `C:\Program Files` thì việc cập nhật sẽ cần quyền admin
  và không còn "không thao tác" được nữa.)*

## 2. Cấu trúc thư mục

```
update_app/
├── updater/              Mã nguồn Updater.exe
│   ├── cli.py            Các lệnh: stage | apply | update | rollback | check | status
│   ├── stage.py          Kiểm tra + tải ngầm
│   ├── apply.py          Thay tệp có nhật ký, khôi phục, mở lại + theo dõi
│   ├── manifest.py       Đọc/kiểm tra latest.json
│   ├── signing.py        Chữ ký Ed25519
│   ├── source.py         Đọc từ http(s) hoặc thư mục chia sẻ
│   ├── winapi.py         Mutex, chờ tiến trình, chạy tách rời
│   ├── install.py        Cài lần đầu: mã nguồn của <app_name>-Setup.exe (dùng lại stage + apply)
│   └── config.py, fsutil.py, errors.py
├── tools/                Bộ máy của công cụ phát hành (nhận tham số dòng lệnh; các tệp run_*.py gọi chúng)
│   ├── keygen.py         Tạo cặp khóa ký
│   ├── audit.py          Soi mật khẩu/khóa lọt vào bản build
│   └── publish.py        Đóng gói + ký + phát hành
├── run_keygen.py         Tạo cặp khóa ký (1 lần): USE_PASSPHRASE, OVERWRITE_EXISTING_KEY, KEY_FILE
├── build_exe.py          Đóng gói dist/Updater.exe và dist/<app_name>-Setup.exe: TARGET
├── run_audit.py          Rà bản build tìm bí mật lọt vào: BUILD_DIR
├── run_publish.py        Phát hành một phiên bản: VERSION, BUILD_DIR, RELEASE_ROOT, NOTES, FORCE_RESTART, CONFIRM...
├── launcher.py           Dùng chung cho bốn tệp trên: tìm Python của .venv_update, in lỗi, giữ cửa sổ chờ Enter
├── tests/                Kiểm thử (pytest)
├── updater_entry.py, setup_entry.py   Điểm vào cho PyInstaller
└── requirements.txt
```

Bốn tệp `run_keygen.py`, `build_exe.py`, `run_audit.py`, `run_publish.py` dùng chung một cách: **sửa khối
`THÔNG SỐ` ở đầu tệp rồi chạy tệp** (nhấp đúp, nút Run của VS Code, hoặc `python <tên tệp>`). Không gõ tham số dòng
lệnh, không có tệp cài đặt JSON. Chúng tự dùng `.venv_update` nên chạy bằng Python nào cũng được; đường dẫn tương
đối trong khối thông số tính từ thư mục `update_app`. Khi chạy còn sinh ra `keys/` (khóa ký), `build/` và `dist/`
(kết quả đóng gói); cả ba đã nằm trong `.gitignore`.

Phía phần mềm chính: [src/services/update_service.py](../src/services/update_service.py) và các
hàm `_periodic_update_check`, `restart_for_update`, `_install_update_on_exit` trong
[src/main.py](../src/main.py).

## 3. Cài đặt môi trường ảo (riêng cho dự án này)

```powershell
cd update_app
py -3 -m venv .venv_update         # Python 3.12 trở lên
.venv_update\Scripts\activate
python -m pip install -r requirements.txt
```

Chạy kiểm thử:

```powershell
python -m pytest -q tests
```

## 4. Thiết lập một lần

**4.1. Tạo khóa ký** — mở `run_keygen.py`, xem lại khối thông số (thường để nguyên) rồi chạy tệp:

```python
USE_PASSPHRASE = True             # True = hỏi một mật khẩu để bảo vệ tệp khóa bí mật (khuyên dùng)
OVERWRITE_EXISTING_KEY = False    # True = GHI ĐÈ khóa đang có (NGUY HIỂM: máy đã cài không nhận bản mới nữa)
KEY_FILE = ""                     # "" = keys/private_key.pem
```

- Mật khẩu bảo vệ khóa được hỏi hai lần; để trống thì công cụ từ chối tạo khóa (muốn khóa không có mật khẩu thì đặt
  `USE_PASSPHRASE = False`). Đã có khóa thì công cụ từ chối ghi đè, trừ khi `OVERWRITE_EXISTING_KEY = True`.
- `keys\private_key.pem` — **BÍ MẬT**, sao lưu cẩn thận, không đưa lên git (đã có trong `.gitignore`).
  Mất khóa này thì các máy đã cài sẽ không nhận bản mới nữa.
- Không cần chép khóa công khai bằng tay: `publish.py` tự ghi nó vào gói.
- Mỗi phần mềm một khóa riêng; lý do và cách xử lý khi mất khóa: phần khóa ký trong
  [docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md](../docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md).

**4.2. Chọn nơi phát hành** — một trong hai:

- Thư mục chia sẻ trong mạng nội bộ, ví dụ `\\fileserver\releases` (người dùng chỉ cần quyền **đọc**).
- Máy chủ web tĩnh (IIS/nginx) trỏ vào thư mục phát hành, ví dụ `https://update.congty.vn/releases`.
  Có sẵn máy chủ nhỏ trong dự án: `..\update_server\server.py` (sửa `HOST`, `PORT`, `RELEASE_ROOT` ở đầu tệp rồi
  chạy tệp; xem [update_server/README.md](../update_server/README.md)).

**4.3. Sửa `data/update_information.json` của phần mềm chính**

```json
{
    "Update_app": {
        "server": "\\\\fileserver\\releases",
        "app_name": "DucQuan",
        "current_version": "1.0.0",
        "exe_name": "DucQuan.exe",
        "public_key": ""
    }
}
```

- `app_name` phải **trùng** `APP_NAME_SYSTEM` trong `src/utils/constants.py` (hiện là `DucQuan`),
  nếu khác thì cập nhật tự động **tắt**.
- `exe_name` = tên exe khi đóng gói (`exe_config.json` đặt là `DucQuan`).
- `current_version` và `public_key` sẽ được `publish.py` tự điền vào gói, không cần sửa tay.

**4.4. Đóng gói Updater.exe và trình cài đặt** (sau khi có khóa và đã điền `server`) — mở `build_exe.py`, chọn
`TARGET` rồi chạy tệp:

```python
TARGET = "all"        # "all" = cả hai tệp | "updater" = chỉ Updater.exe | "setup" = chỉ DucQuan-Setup.exe
```

Kết quả: `dist\Updater.exe` và `dist\DucQuan-Setup.exe`. Sửa mã trong `updater\` thì đóng gói lại cả hai; đổi
`server` / `app_name` / `exe_name` / khóa ký thì đóng gói lại `DucQuan-Setup.exe` (`TARGET = "setup"`).

Riêng Updater.exe dùng auto-py-to-exe cũng được: nạp `assets\pyinstaller\exe_config_updater.json`, đặt *Output Directory*
là `update_app\dist` (xem mục 2.5 của [hướng dẫn](../docs/HUONG_DAN_CAP_NHAT_PHAN_MEM.md)).

## 5. Quy trình mỗi lần ra phiên bản mới

1. Build phần mềm chính như trước (auto-py-to-exe / PyInstaller), ví dụ ra
   `D:\Project\Window_App_Template\output\DucQuan.exe`.
2. Mở `run_publish.py`, xem lại khối thông số ở đầu tệp rồi chạy tệp:

```python
VERSION = ""                              # "" = tự tăng số cuối của bản đang phát hành (1.0.1 -> 1.0.2)
BUILD_DIR = "../output"                   # thư mục chứa DucQuan.exe vừa build (tính từ thư mục update_app)
RELEASE_ROOT = "//fileserver/releases"    # nơi phát hành nhìn từ máy này, tức nơi công cụ GHI tệp vào
NOTES = ""                                # "" = được hỏi khi chạy
FORCE_RESTART = False                     # True = bản vá khẩn
CONFIRM = True                            # True = in bảng tóm tắt rồi hỏi "Phát hành? [y/N]"
```

Công cụ hỏi ghi chú, in bảng tóm tắt, hỏi `Phát hành? [y/N]` rồi hỏi mật khẩu khóa ký. Xong. Trong vòng tối đa
4 giờ, máy nào đang mở phần mềm sẽ tải ngầm bản mới và cài khi người dùng tắt phần mềm. Máy đang tắt sẽ nhận bản
mới vào lần mở thứ hai sau khi phát hành.

- Bản vá khẩn cần áp dụng ngay: đặt `FORCE_RESTART = True`; phát hành xong trả về `False`.
- `publish.py` dừng lại nếu bản build chứa mật khẩu/khóa (`tools/audit.py`) hoặc `DucQuan.exe --update-self-test`
  không trả mã 0. Bản build cũ chưa hỗ trợ cờ này: đặt `SELF_TEST = False`. Muốn rà riêng bản build trước khi phát
  hành: chạy `run_audit.py`.
- Phiên bản phải lớn hơn bản đang phát hành (theo chuẩn PEP 440: `1.0.1`, `1.1.0`, `2.0.0b1`...). Muốn tự chọn số
  thì ghi rõ, ví dụ `VERSION = "1.1.0"`; phát hành xong trả về `""`.
- `CONFIRM = True` mà nơi chạy không nhận được bàn phím (ví dụ khung *Output* của trình soạn thảo) thì công cụ dừng
  kèm lời giải thích, không phát hành: chạy trong cửa sổ lệnh (Terminal) hoặc nhấp đúp tệp.
- Bảng đầy đủ các thông số, ví dụ theo tình huống và cách chạy tự động (`CONFIRM = False`, `--no-pause`, gọi thẳng
  `tools\publish.py`): [docs/HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md](../docs/HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md) mục 3.6,
  3.7 và 7.

## 6. Cài đặt lần đầu cho máy người dùng

Nhấp đúp `\\fileserver\releases\DucQuan\DucQuan-Setup.exe` (do `build_exe.py` tạo, `publish.py` chép ra). Nơi tải và khóa
công khai đóng sẵn trong exe, nên tệp bị chép đi nơi khác vẫn dùng được và lần cài đầu cũng kiểm chữ ký. Cài vào
`%LOCALAPPDATA%\Programs\DucQuan`, tạo shortcut ở Start Menu và Desktop, rồi mở phần mềm.
Triển khai hàng loạt: `DucQuan-Setup.exe --no-start --quiet` trong GPO logon script; `--help` để xem các tùy chọn.

## 7. Xử lý sự cố (trên máy người dùng)

```powershell
cd $env:LOCALAPPDATA\Programs\DucQuan
Get-Content .updates\logs\updater.log -Tail 50
.\Updater.exe rollback --relaunch             # quay về phiên bản liền trước (phần mềm phải đang tắt)
```

Updater.exe được đóng gói không có cửa sổ console nên lệnh `status`/`check` không in ra màn hình;
hãy xem `updater.log`, hoặc chạy từ mã nguồn:
`python -m updater --install-dir "$env:LOCALAPPDATA\Programs\DucQuan" status`.

Mã thoát: `0` không có gì mới · `10` có bản mới/đã cài · `2` lỗi cấu hình · `3` đang bận ·
`4` lỗi · `5` bản mới lỗi, đã quay về bản cũ.

## 8. Lưu ý chuyển đổi từ cơ chế cũ

- Cơ chế cũ (hỏi "Cập nhật ngay?" và gọi API `/update/<app>/latest-version`) đã được thay bằng cơ
  chế trên. Trường `update_for` (cập nhật theo quyền) không còn dùng.
- Các máy đang chạy bản cũ cần được cài lại một lần bằng `DucQuan-Setup.exe` (hoặc chép tay thư mục
  cài đặt). Từ đó trở đi mọi bản mới đều tự động.
- Updater.exe chạy **không tham số** = `update` (tải + cài + mở lại), tương thích với bản cũ vốn
  chỉ mở Updater.exe rồi thoát.
