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
 │ 2. tools/publish.py       │──────▶  DucQuan/latest.json  (+ .sig)  ◀────│ DucQuan.exe (phần mềm)       │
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
| Bản vá khẩn (`--force-restart`) | tải xong → báo trước 2 phút → tự khởi động lại | cài → tự mở lại phần mềm |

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
├── tools/
│   ├── keygen.py         Tạo cặp khóa ký (1 lần)
│   ├── audit.py          Soi mật khẩu/khóa lọt vào bản build
│   └── publish.py        Đóng gói + ký + phát hành
├── publish_settings.json Giá trị mặc định cho publish.py (build_dir, release_root, notes)
├── run_publish.py        Nhấp đúp để phát hành không cần gõ tham số
├── build_exe.py          Nhấp đúp để đóng gói dist/Updater.exe và dist/<app_name>-Setup.exe
├── launcher.py           Dùng chung cho hai tệp trên: tìm .venv_update, giữ cửa sổ
├── tests/                Kiểm thử (pytest)
├── updater_entry.py, setup_entry.py   Điểm vào cho PyInstaller
└── requirements.txt
```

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

**4.1. Tạo khóa ký**

```powershell
python tools\keygen.py --passphrase
```

- `keys\private_key.pem` — **BÍ MẬT**, sao lưu cẩn thận, không đưa lên git (đã có trong `.gitignore`).
  Mất khóa này thì các máy đã cài sẽ không nhận bản mới nữa.
- Không cần chép khóa công khai bằng tay: `publish.py` tự ghi nó vào gói.
- Mỗi phần mềm một khóa riêng; lý do và cách xử lý khi mất khóa:
  [docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md](../docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md) mục 1.

**4.2. Chọn nơi phát hành** — một trong hai:

- Thư mục chia sẻ trong mạng nội bộ, ví dụ `\\fileserver\releases` (người dùng chỉ cần quyền **đọc**).
- Máy chủ web tĩnh (IIS/nginx) trỏ vào thư mục phát hành, ví dụ `https://update.congty.vn/releases`.
  Có sẵn máy chủ nhỏ trong dự án: `python ..\update_server\server.py`.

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

**4.4. Đóng gói Updater.exe và trình cài đặt** (sau khi có khóa và đã điền `server`)

```powershell
python build_exe.py          # -> dist\Updater.exe và dist\DucQuan-Setup.exe
```

Riêng Updater.exe dùng auto-py-to-exe cũng được: nạp `assets\pyinstaller\exe_config_updater.json`, đặt *Output Directory*
là `update_app\dist` (xem mục 2.5 của [hướng dẫn](../docs/HUONG_DAN_CAP_NHAT_PHAN_MEM.md)).

## 5. Quy trình mỗi lần ra phiên bản mới

```powershell
# 1. Build phần mềm chính như trước (auto-py-to-exe / PyInstaller) -> ví dụ D:\Project\Window_App_Template\output\DucQuan.exe
# 2. Phát hành (trong update_app, đã kích hoạt .venv_update)
python tools\publish.py --version 1.0.1 --build-dir ..\output --release-root \\fileserver\releases --notes "Sửa lỗi đăng nhập"
```

Xong. Trong vòng tối đa 4 giờ, máy nào đang mở phần mềm sẽ tải ngầm bản mới và cài khi người dùng
tắt phần mềm. Máy đang tắt sẽ nhận bản mới vào lần mở thứ hai sau khi phát hành.

- Bản vá khẩn cần áp dụng ngay: thêm `--force-restart`.
- `publish.py` dừng lại nếu bản build chứa mật khẩu/khóa (`tools/audit.py`) hoặc `DucQuan.exe --update-self-test`
  không trả mã 0. Bản build cũ chưa hỗ trợ cờ này: thêm `--no-self-test`.
- Phiên bản phải lớn hơn bản đang phát hành (theo chuẩn PEP 440: `1.0.1`, `1.1.0`, `2.0.0b1`...).
- Không muốn gõ tham số: điền `build_dir`, `release_root` trong `publish_settings.json` rồi nhấp đúp
  `run_publish.py`. Bỏ `--version` thì tự tăng số cuối (`1.0.1` → `1.0.2`); có hỏi ghi chú và xác nhận (`-y` để bỏ hỏi).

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
