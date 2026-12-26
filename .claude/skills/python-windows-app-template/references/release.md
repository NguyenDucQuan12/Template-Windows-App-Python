# Đóng gói, phát hành và cập nhật tự động

Đọc tệp này khi việc liên quan tới: đóng gói exe, phát hành phiên bản, `Updater.exe`, `update_app/`,
`data/update_information.json`, `services/update_service.py`, hoặc lỗi "không tự cập nhật".
Hướng dẫn cho người: `docs/HUONG_DAN_CAP_NHAT_PHAN_MEM.md` (cơ chế, thu hồi, sự cố) và
`docs/HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md` (phát hành + cài lần đầu, chi tiết), `docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md`
(làm lần đầu từng bước: khóa ký, thư mục chung, máy chủ nhỏ) — không cần đọc lại nếu tệp này đủ.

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
  hoặc web tĩnh, ví dụ `update_server/server.py`). Không có API; không thêm API.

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
- Không bao giờ: đưa `update_app/keys/` hay `*.pem` vào git; tạo khóa mới đè khóa cũ
  (`OVERWRITE_EXISTING_KEY = True` trong `run_keygen.py`) khi đã có máy cài; dùng `allow_unsigned` ngoài môi trường thử.
- App mới tạo bằng `new_app.py`: `public_key` bị xóa trống và `RELEASE_ROOT` trong `run_publish.py` để trống có chủ
  đích. Nhắc người dùng chạy `update_app/run_keygen.py` (một lần), sửa `server` trong `data/update_information.json`
  và điền `RELEASE_ROOT` trước lần phát hành đầu.
- **Người dùng không gõ tham số dòng lệnh.** Mỗi việc là một tệp có khối `THÔNG SỐ` ở đầu (hằng số IN HOA, có chú
  thích tiếng Việt): sửa rồi chạy tệp. Cần thêm một lựa chọn cho người dùng = thêm một hằng vào khối đó, không thêm
  `argparse`. Mật khẩu (khóa ký, CSDL) không ghi vào tệp: hỏi lúc chạy.

## 3. Lệnh

```powershell
# Mỗi việc = một tệp: sửa khối THÔNG SỐ ở đầu tệp rồi chạy (nhấp đúp / nút Run / python <tệp>). Các tệp run_*.py và
# build_exe.py chạy bằng Python nào cũng được: chúng tự gọi công cụ thật bằng update_app\.venv_update.

# Một lần: môi trường ảo riêng + khóa ký + Updater.exe + Setup.exe
cd update_app
py -3 -m venv .venv_update; .venv_update\Scripts\python -m pip install -r requirements.txt
python run_keygen.py     # USE_PASSPHRASE, OVERWRITE_EXISTING_KEY, KEY_FILE -> keys\private_key.pem + public_key.txt
python build_exe.py      # TARGET = "all" | "updater" | "setup" -> dist\Updater.exe + dist\<app_name>-Setup.exe
#   "setup": làm lại khi sửa updater/ hoặc đổi server, app_name, exe_name, khóa (cần keys\public_key.txt)
#   Updater.exe cũng đóng gói được bằng auto-py-to-exe: nạp ..\assets\pyinstaller\exe_config_updater.json, Output Directory = update_app\dist

# Mỗi phiên bản: build phần mềm chính (auto-py-to-exe + exe_config.json) -> ..\output\<exe_name>
..\output\DucQuan.exe --update-self-test; echo $LASTEXITCODE     # 0 = đạt
python run_audit.py      # (tùy chọn) BUILD_DIR: chỉ soi bản build có lẫn tệp bí mật không, không phát hành
python run_publish.py    # VERSION ("" = tự tăng số cuối), BUILD_DIR, RELEASE_ROOT, NOTES, FORCE_RESTART, CONFIRM
#   ít khi sửa: SELF_TEST, INCLUDE_UPDATER, COPY_SETUP, CONFIG_FILE, KEY_FILE, UPDATER_EXE, SETUP_EXE
# Cài lần đầu: run_publish.py chép dist\<app_name>-Setup.exe ra <RELEASE_ROOT>\<app_name>\ -> người dùng nhấp đúp.
# Máy chủ nhỏ: python ..\update_server\server.py    (HOST, PORT = 3838, RELEASE_ROOT, LOG_DIR ở đầu tệp)

# Kiểm thử
.venv_update\Scripts\python -m pytest -q tests       # phía Updater
python -m unittest tests.test_update_service tests.test_update_server   # ở gốc dự án, .venv_source
```

Số phiên bản: PEP 440, luôn tăng. Thu hồi bản lỗi = phát hành lại mã cũ với số **cao hơn** (Updater không hạ
phiên bản). Một máy: `Updater.exe rollback --relaunch` (phần mềm đang tắt).

### Thông số trong tệp & cài lần đầu

- Thông số phát hành là các hằng trong khối `THÔNG SỐ` đầu `update_app/run_publish.py` (không còn
  `publish_settings.json`; `update_server/server_settings.json` cũng đã bỏ). Đường dẫn tương đối tính từ thư mục
  `update_app`. Không chứa bí mật, được đưa lên git. `BUILD_DIR`/`RELEASE_ROOT` trống → dừng và nêu tên hằng.
- `run_publish.build_arguments()` đổi các hằng thành tham số cho `tools/publish.py`; `launcher.call_venv()` chạy nó
  bằng `.venv_update`. `tools/publish.py`, `keygen.py`, `audit.py` vẫn nhận tham số (các tệp `run_*.py` và test gọi
  như vậy), nhưng **đừng hướng dẫn người dùng gõ chúng**. Thêm một thông số: thêm hằng + chú thích vào khối
  `THÔNG SỐ`, ánh xạ trong `build_arguments()`, và một ca trong `update_app/tests/test_run_scripts.py`.
- `next_version()`: `VERSION = ""` → tăng số cuối của `latest.json`; chưa phát hành thì tăng từ `current_version`
  trong tệp cấu hình. Bản có pre/dev/post/local (`1.1.0b1`) → dừng, đòi ghi rõ `VERSION`.
- `CONFIRM = True` → in bảng tóm tắt rồi hỏi "Phát hành? [y/N]" (và hỏi ghi chú nếu `NOTES = ""`); `False` → không
  hỏi gì (chạy tự động; mật khẩu khóa ký lấy từ biến môi trường `UPDATE_KEY_PASSPHRASE`). Câu hỏi dùng `_ask()`
  (EOF → chuỗi rỗng: trên Windows `< NUL` vẫn là tty) → xác nhận rỗng = hủy, mã thoát 1.
- `build_exe.py` và các tệp `run_*.py` chỉ dùng thư viện chuẩn; `launcher.call_venv()` gọi
  `.venv_update\Scripts\python.exe` với `PYTHONIOENCODING=utf-8` (thiếu thì in tiếng Việt ra pipe lỗi cp1252).
  `launcher.run(main)` chờ Enter trước khi đóng cửa sổ trừ khi có `--no-pause` hoặc không có bàn phím; `input()` phải
  bắt `EOFError` (trên Windows stdin là NUL vẫn `isatty()`).
- Công cụ ở gốc dự án (`tools/embed_db_config.py`, `tools/embed_secrets.py`) theo cùng khuôn với `tools/_runner.py`
  (`run(main, __file__)`: tự chạy lại bằng `.venv_source`, in UTF-8, chờ Enter). Tệp sinh ra
  (`src/core/_embedded_db.py`, `_embedded_secrets.py`) bị .gitignore; `tools/audit.py` in cảnh báo khi bản build mang chúng.
- `<app_name>-Setup.exe` = `updater/install.py` (máy người dùng không có Python nên phải là exe). Cấu hình đóng sẵn ở
  `data/update_information.json` trong exe (`server`, `app_name`, `exe_name`, `public_key` lấy từ `keys/public_key.txt`).
  Nguồn tải: `--source` → thư mục chứa exe nếu có `latest.json` → `<server>/<app_name>` đóng sẵn.
- `install()` dùng lại `stage` + `apply_staged` với `current_version = "0.dev0"` (cài đè được cả bản đang có), có kiểm chữ ký,
  self-test và khôi phục. Xóa `.updates/previous` sau khi cài: nếu không, `rollback` sẽ xóa sạch lần cài đầu.
- `publish.copy_setup()` so `SETUP_FIELDS` đóng trong exe với cấu hình đang phát hành, lệch thì dừng TRƯỚC khi ghi gói.
- `_write_atomic()` có `retry`: Windows không cho thay `latest.json` đúng lúc máy khách đang đọc.
- `update_server/server.py`: chỉ GET/HEAD, chỉ trả `.json .sig .zip .exe` nằm trong thư mục của từng app (khóa `.pem` lỡ để đó
  cũng không tải được). Windows phải dùng `SO_EXCLUSIVEADDRUSE`, `SO_REUSEADDR` cho hai máy chủ cùng nghe một cổng.
- Test: `update_app/tests/test_publish_cli.py`, `test_install.py` (cài qua HTTP thật từ `update_server`), `tests/test_update_server.py`.

### Đóng gói Updater.exe

`Updater.exe`: hai cách, kết quả như nhau (onefile, không console, tên `Updater`, icon `assets/images/ico/ico.ico`):

| Cách | Môi trường | Ghi chú |
|---|---|---|
| `update_app\build_exe.py` với `TARGET = "updater"` (hoặc `"all"`) | `.venv_update` (tự dùng) | Xuất thẳng `update_app\dist\Updater.exe` |
| auto-py-to-exe + `assets\pyinstaller\exe_config_updater.json` | `.venv_source` (đã có `pycryptodome`, `packaging`) | Tệp JSON không lưu thư mục xuất: chọn *Output Directory* = `update_app\dist` |

- Điểm vào `update_app/updater_entry.py`; `pathex` = `update_app` (để tìm package `updater`).
- **Bắt buộc** hidden import `Crypto.Signature.eddsa` (thiếu thì không kiểm được chữ ký). Thêm thư viện mới
  vào `updater/` → thêm vào cả `requirements.txt` của `update_app`, `build_exe.py` và tệp JSON nếu
  PyInstaller không tự thấy.
- **Không** đưa `data`/ảnh vào Updater.exe: Updater đọc `data\update_information.json` cạnh exe.
- `run_publish.py` mặc định lấy `update_app\dist\Updater.exe`; xuất chỗ khác thì điền `UPDATER_EXE`.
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
| `publish.py` báo Setup.exe "đóng gói với cấu hình cũ" | đã đổi `server`/khóa: chạy `build_exe.py` với `TARGET = "setup"` |
| `run_publish.py` báo "Chưa điền RELEASE_ROOT ở đầu tệp" | điền `RELEASE_ROOT` trong khối THÔNG SỐ của `run_publish.py` |
| App cũ còn `publish_settings.json` / `server_settings.json` | mẫu đã chuyển sang hằng trong tệp: chép giá trị vào `run_publish.py` / `server.py` rồi xóa hai tệp JSON |
| Phát hành bị dừng vì `certifi\cacert.pem` | app còn `tools/audit.py` bản cũ, báo nhầm chứng chỉ công khai do `requests` kéo theo. Chép `audit.py` + `tests/test_audit.py` của mẫu sang: tệp `.pem` được xét theo NỘI DUNG (`_only_public_certificates`), đừng bỏ luật `*.pem` và đừng cho phép theo đường dẫn |
| Phát hành bị dừng | thông báo của `publish.py`: bí mật trong build (audit) hoặc self-test lỗi (thiếu `datas`/`hiddenimports`) |
| Bản mới bị trả lại | `updater.log`: "Chạy thử bản mới thất bại" / "thoát với mã lỗi"; `bad_versions.json` |
