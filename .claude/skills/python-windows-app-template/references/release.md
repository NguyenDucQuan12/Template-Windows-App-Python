# Đóng gói, phát hành và cập nhật tự động

Đọc tệp này khi việc liên quan tới: đóng gói exe, phát hành phiên bản, `Updater.exe`, `update_app/`,
`data/update_information.json`, `services/update_service.py`, hoặc lỗi "không tự cập nhật".
Hướng dẫn cho người: `docs/HUONG_DAN_CAP_NHAT_PHAN_MEM.md` (cơ chế, thu hồi, sự cố) và
`docs/HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md` (phát hành + cài lần đầu, chi tiết) — không cần đọc lại nếu tệp này đủ.

## 1. Kiến trúc (đừng thiết kế lại)

- Phần mềm chính **không** tự tải/thay tệp. Nó chỉ gọi `Updater.exe`:
  - `stage` ở luồng nền: lần đầu sau `UPDATE_FIRST_CHECK_MS` + ngẫu nhiên `UPDATE_CHECK_JITTER_MS`, rồi
    mỗi `UPDATE_CHECK_INTERVAL_MS` (hằng số trong `utils/constants.py`).
  - `apply --wait-pid <pid>` khi phần mềm thoát mà có gói chờ (`_install_update_on_exit` trong `destroy()`).
  - `apply --relaunch -- <args>` lúc khởi động nếu còn gói chờ (`apply_on_startup` trong `run_app()`), rồi thoát.
  - Bản `force_restart`: báo bong bóng khay, chờ `UPDATE_FORCE_RESTART_DELAY_MS` rồi `restart_for_update()`.
- `Updater.exe` (mã ở `update_app/updater/`): kiểm chữ ký Ed25519 của `latest.json`, SHA-256 của gói,
  thay tệp bằng **đổi tên** + nhật ký `journal.json`, chạy thử `<exe> --update-self-test`, khôi phục khi lỗi,
  theo dõi 20 giây khi tự mở lại, đánh dấu bản lỗi (`bad_versions.json`), bỏ sau 3 lần cài lỗi.
- Hai cờ dùng chung giữa hai phía (đổi thì đổi cả hai + test `test_self_test_flag_matches_updater`):
  `--skip-update` (Updater mở lại phần mềm sau khi cài lỗi) và `--update-self-test`.
- Chỉ bật khi: chạy bản đóng gói (`is_frozen()`), có `Updater.exe` cạnh exe, `update_information.json` có
  `server` + `exe_name`, và `app_name` == `APP_NAME_SYSTEM`. Chạy mã nguồn thì mọi thứ tắt — đúng thiết kế.
- Nơi phát hành là **tệp tĩnh** `<server>/<app_name>/latest.json(.sig)` + `packages/*.zip` (thư mục chia sẻ
  hoặc web tĩnh). Không có API; không thêm API.

## 2. Quy ước khi viết code mới

- Trang/tác vụ **không** gọi `Updater.exe` hay `update_service` trực tiếp. Cần "kiểm tra cập nhật ngay" thì
  gọi `app.get_information_from_server()` (tác vụ `check_for_update` trong `builtin_tasks.py` đã làm vậy).
- Tài nguyên mới (ảnh, tệp mẫu) phải: (1) khai báo trong `IMAGE`/`FILE_PATH` ở `constants.py`, (2) thêm `datas`
  trong `assets/pyinstaller/exe_config.json`. Self-test tự kiểm tra mọi đường dẫn trong `IMAGE` và gọi thử
  mọi `frame_loader` của `build_nav_items()` → quên đóng gói sẽ bị chặn lúc phát hành.
- Trong `data/` chỉ đóng gói `update_information.json`. KHÔNG đổi `datas` thành cả thư mục `data/`
  (có `db_provision.json`, `backup/scheduler.json` chứa mật khẩu). `tools/audit.py` chặn nếu lỡ đóng gói.
- Trong `src/main.py`, nhánh `if SELF_TEST_FLAG in sys.argv[1:]` phải đứng **trước** mọi thứ mở giao diện,
  `single_instance`, CSDL. Không thêm việc nặng/có tác dụng phụ vào self-test.
- Không bao giờ: đưa `update_app/keys/` hay `*.pem` vào git; tạo khóa mới đè khóa cũ (`keygen.py --force`)
  khi đã có máy cài; dùng `allow_unsigned` ngoài môi trường thử.
- App mới tạo bằng `new_app.py`: `public_key` bị xóa trống có chủ đích. Nhắc người dùng chạy
  `update_app/tools/keygen.py --passphrase` và sửa `server` trước lần phát hành đầu.

## 3. Lệnh

```powershell
# Một lần: môi trường ảo riêng + khóa + Updater.exe
cd update_app
py -3.12 -m venv .venv_update; .venv_update\Scripts\python -m pip install -r requirements.txt
.venv_update\Scripts\python tools\keygen.py --passphrase
.\build_updater.ps1                                  # -> dist\Updater.exe (làm lại khi sửa updater/)
#   hoặc auto-py-to-exe: nạp ..\assets\pyinstaller\exe_config_updater.json, Output Directory = update_app\dist

# Mỗi phiên bản: build phần mềm chính (auto-py-to-exe + exe_config.json) -> ..\output\<exe_name>
..\output\DucQuan.exe --update-self-test; echo $LASTEXITCODE     # 0 = đạt
.venv_update\Scripts\python tools\publish.py --version 0.0.21 --build-dir ..\output --release-root \\server\releases --notes "..."
#   --force-restart (bản vá khẩn)  --no-self-test (bản build cũ)  --no-updater  --config <tệp>  -y (không hỏi)
#   Không tham số: publish_settings.json (build_dir, release_root, notes) + publish.cmd; thiếu --version
#   = tăng số cuối của latest.json (chưa có thì từ current_version). Tham số dòng lệnh thắng tệp cài đặt.
# Cài lần đầu: publish.py chép install.ps1 (thay dòng `$DefaultSource = ""` bằng <server>/<app_name>)
#   + install.cmd ra <release-root>\<app_name>\ -> người dùng nhấp đúp install.cmd.
#   Đừng đổi dòng `$DefaultSource = ""` trong tools/install.ps1 (publish.py tìm đúng chuỗi đó).

# Kiểm thử
.venv_update\Scripts\python -m pytest -q tests       # phía Updater
python -m unittest tests.test_update_service         # phía phần mềm (ở gốc dự án, .venv_source)
```

Số phiên bản: PEP 440, luôn tăng. Thu hồi bản lỗi = phát hành lại mã cũ với số **cao hơn** (Updater không hạ
phiên bản). Một máy: `Updater.exe rollback --relaunch` (phần mềm đang tắt).

### Phát hành không gõ tham số & cài lần đầu

- Giá trị mặc định của `publish.py` nằm ở `update_app/publish_settings.json` (`build_dir`, `release_root`, `notes`;
  đường dẫn tương đối tính từ thư mục chứa tệp). Không chứa bí mật, được đưa lên git. `release_root` để trống
  trong mẫu → `publish.py` dừng và nêu tên khóa thiếu. Tham số dòng lệnh luôn thắng tệp (`--settings` đổi tệp).
- `next_version()`: thiếu `--version` → tăng số cuối của `latest.json`; chưa phát hành thì tăng từ
  `current_version` trong `--config`. Bản có pre/dev/post/local (`1.1.0b1`) → dừng, đòi `--version`.
- Hỏi ghi chú + xác nhận chỉ khi stdin là terminal, không có `-y`, và có giá trị lấy từ mặc định. Dùng `_ask()`
  (EOF → chuỗi rỗng: trên Windows `< NUL` vẫn là tty) → xác nhận rỗng = hủy, mã thoát 1. Tự động: thêm `-y`
  và `UPDATE_KEY_PASSPHRASE`.
- `publish.cmd` gọi `.venv_update\Scripts\python.exe tools\publish.py %*`, đặt `PYTHONIOENCODING=utf-8`
  (thiếu thì in tiếng Việt ra pipe lỗi cp1252), luôn `pause`.
- `write_installer()`: chép `tools/install.ps1` ra `<release_root>/<app_name>/`, thay **đúng chuỗi**
  `INSTALL_SOURCE_LINE = '$DefaultSource = ""'` bằng `$DefaultSource = '<server>/<app_name>'` (`source.join`,
  nháy đơn PowerShell: `'` → `''`), ghi UTF-8 **có BOM** + CRLF (PowerShell 5.1 đọc sai tiếng Việt nếu thiếu BOM);
  tạo `install.cmd` (ASCII, CRLF): `powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*`.
- `install.ps1` chọn nguồn: `-Source` → thư mục chứa script nếu có `latest.json` → `$DefaultSource` → lỗi.
  In `Nguồn: ...` đầu tiên. Chỉ kiểm SHA-256 (không có Ed25519 trong PowerShell); cài vào
  `%LOCALAPPDATA%\Programs\<app_name>` (đừng đổi sang Program Files: cập nhật cần quyền ghi không admin).
- Test: `update_app/tests/test_publish_cli.py` (tự tăng, tệp cài đặt, tham số thắng, `install.ps1` có BOM/nguồn,
  bản gốc giữ đúng một dòng placeholder). Đổi placeholder → đổi cả `INSTALL_SOURCE_LINE` + test.

### Đóng gói Updater.exe

Hai cách, kết quả như nhau (onefile, không console, tên `Updater`, icon `assets/images/ico/ico.ico`):

| Cách | Môi trường | Ghi chú |
|---|---|---|
| `update_app\build_updater.ps1` | `.venv_update` | Xuất thẳng `update_app\dist\Updater.exe` |
| auto-py-to-exe + `assets\pyinstaller\exe_config_updater.json` | `.venv_source` (đã có `pycryptodome`, `packaging`) | Tệp JSON không lưu thư mục xuất: chọn *Output Directory* = `update_app\dist` |

- Điểm vào `update_app/updater_entry.py`; `pathex` = `update_app` (để tìm package `updater`).
- **Bắt buộc** hidden import `Crypto.Signature.eddsa` (thiếu thì không kiểm được chữ ký). Thêm thư viện mới
  vào `updater/` → thêm vào cả `requirements.txt` của `update_app`, `build_updater.ps1` và tệp JSON nếu
  PyInstaller không tự thấy.
- **Không** đưa `data`/ảnh vào Updater.exe: Updater đọc `data\update_information.json` cạnh exe.
- `publish.py` mặc định lấy `update_app\dist\Updater.exe`; xuất chỗ khác thì truyền `--updater <đường dẫn>`.
- Đường dẫn trong JSON là tuyệt đối (`D:/Project/Window_App_Template/...`): đổi thư mục dự án thì sửa
  `filenames`, `icon_file`, `pathex`.
- Kiểm nhanh bản build: `Updater.exe status` ở thư mục không có cấu hình → log "Không thấy tệp cấu hình",
  mã thoát 2 = exe chạy được (không thiếu module).

## 4. Sửa mã Updater

- Mã thoát (`updater/errors.py`): 0 không có gì · 10 có gói/đã cài · 2 cấu hình · 3 bận · 4 lỗi · 5 đã quay về.
  `update_service.run_stage` coi 0/3/10 là bình thường.
- Mọi thay đổi thư mục cài đặt đi qua `_swap`/`_undo` (đổi tên, có nhật ký). Không ghi đè tệp trực tiếp,
  không xóa tệp cũ trước khi tệp mới vào chỗ.
- Thêm trường vào `latest.json`: `Manifest` + `parse_manifest` + `to_dict` (`manifest.py`) và `publish.py`;
  trường mới phải có giá trị mặc định để Updater cũ/gói cũ vẫn đọc được.
- Test đặt ở `update_app/tests/` (pytest, fixture `env` dựng máy cài + nơi phát hành giả trong thư mục tạm;
  `env.publish(version, files, ...)` phát hành, `staging.stage(ctx)`, `applying.apply_staged(ctx)`).
  Giả lập lỗi bằng `monkeypatch` (`applying.run_self_test`, `applying.launch_app`, `os.replace`...).
- `run_checks.py` tự chạy `pytest update_app/tests` nếu có `update_app/.venv_update`.

## 5. Chẩn đoán nhanh

| Hiện tượng | Xem |
|---|---|
| Log phần mềm không có "Cập nhật tự động: bật" | điều kiện ở mục 1 (`UpdateService.enabled`) |
| Có log bật nhưng không tải | `<cài đặt>\.updates\logs\updater.log` trên máy người dùng |
| `install.cmd` báo "Không biết tải từ đâu" | đang chạy `tools/install.ps1` gốc (chưa qua `publish.py`) — dùng bản ở nơi phát hành hoặc `-Source` |
| `publish.cmd` báo thiếu `release_root` | điền `update_app/publish_settings.json` |
| Phát hành bị dừng | thông báo của `publish.py`: bí mật trong build (audit) hoặc self-test lỗi (thiếu `datas`/`hiddenimports`) |
| Bản mới bị trả lại | `updater.log`: "Chạy thử bản mới thất bại" / "thoát với mã lỗi"; `bad_versions.json` |
