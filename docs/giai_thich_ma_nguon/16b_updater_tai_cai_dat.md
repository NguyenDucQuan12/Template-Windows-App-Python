# Updater.exe: tải gói, cài đặt và khôi phục

Nhóm tệp này là phần "thân" của trình cập nhật tự động: tải ngầm gói mới và kiểm tra nó (`stage.py`), rồi thay tệp
có nhật ký để khôi phục được khi lỗi hay mất điện (`apply.py`). Lớp ngoài gọi tới hai bước này - dòng lệnh và mã
thoát của `Updater.exe` (`cli.py`), trình cài lần đầu `<app_name>-Setup.exe` (`install.py`), công cụ soi mật
khẩu/khóa trước khi phát hành (`tools/audit.py`) - được giải thích ở tài liệu
[16c_updater_cli_cai_dat_kiem_tra.md](16c_updater_cli_cai_dat_kiem_tra.md). Phần "móng" mà chúng dựa vào (cấu hình,
bản kê khai, chữ ký, nguồn tải, tiện ích tệp, hàm Windows) nằm ở tài liệu [16a_updater_loi.md](16a_updater_loi.md).

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`update_app/updater/stage.py`](../../update_app/updater/stage.py) | 204 | Bước 1: hỏi máy chủ, tải gói, kiểm chữ ký và SHA-256, ghi `staged.json`, đếm lần cài lỗi |
| [`update_app/updater/apply.py`](../../update_app/updater/apply.py) | 329 | Bước 2: giải nén, đổi chỗ tệp có nhật ký, chạy thử, khôi phục, quay về bản cũ |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

**Vòng đời một lần cập nhật (nên đọc trước khi vào từng tệp)**

1. **Tải ngầm** - phần mềm chính chạy `Updater.exe stage` (`UpdateService.run_stage()` trong
   `src/services/update_service.py`). `stage.stage()` tải `latest.json` + chữ ký, kiểm chữ ký, tải gói zip vào
   `.updates/packages/`, kiểm kích thước + SHA-256, cuối cùng ghi `.updates/staged.json`. Chưa tệp nào của phần
   mềm bị đụng tới.
2. **Giao việc cài** - phần mềm chính thấy `staged.json` thì mở `Updater.exe apply --wait-pid <pid>` lúc thoát
   (`App._install_update_on_exit()` trong `src/main.py`), hoặc thêm `--relaunch` lúc khởi động
   (`apply_on_startup()`) và khi có bản vá khẩn (`App.restart_for_update()`).
3. **Cài** - `cli._cmd_apply()` giữ khóa, chờ phần mềm tắt hẳn, rồi gọi `apply.apply_staged()`: khôi phục lượt dở
   dang trước đó (nếu có) → kiểm lại chữ ký + mã băm → giải nén vào `.updates/new/` → ghi nhật ký
   `.updates/backup/journal.json` (`state = "swapping"`) → đổi chỗ từng tệp → `state = "done"` → chạy thử
   `<exe> --update-self-test` → chốt (`backup/` đổi tên thành `previous/`) → xóa `staged.json`.
4. **Mở lại và theo dõi** (chỉ khi có `--relaunch`) - mở phần mềm, theo dõi 20 giây; nó thoát với mã lỗi thì quay
   về bản cũ.

Các nhánh lỗi và nơi xử lý:

| Tình huống | Xử lý | Hậu quả với phiên bản đó |
|---|---|---|
| Gói đang chờ bị hỏng/bị sửa | `apply_staged()` xóa gói | Lượt `stage` sau tải lại |
| Lỗi khi giải nén hoặc đổi chỗ tệp | `_undo()` trả tệp cũ, `record_attempt()` đếm 1 lần | Đủ 3 lần thì đánh dấu lỗi, không cài nữa |
| Chạy thử thất bại | `_discard_broken_version()`: trả tệp cũ | Đánh dấu lỗi ngay |
| Bản mới mở lên rồi chết | `rollback()` về bản trước | Đánh dấu lỗi ngay |
| Mất điện / bị tắt ngang giữa lúc đổi chỗ | Lần chạy sau: `recover_interrupted()` đọc nhật ký | Nhật ký còn `swapping`: trả tệp cũ, lượt `apply` cài lại từ đầu. Nhật ký đã `done`: giữ bản mới, chốt nốt |

---

## `update_app/updater/stage.py`

**Vai trò.** Bước 1 của việc cập nhật: hỏi nơi phát hành có bản mới không, tải gói về và kiểm tra, để lại "gói
chờ cài" trong `.updates`. `cli._cmd_stage()` gọi `stage()` cho lệnh `Updater.exe stage`; `cli._cmd_apply()` gọi
nó cho lệnh `update`; `install.install()` gọi nó khi cài lần đầu; `cli._cmd_check()` gọi `check()`. `apply.py`
dùng các hàm quản lý gói chờ (`read_staged`, `load_verified_staged`, `clear_staged`, `record_attempt`, `mark_bad`,
`installed_version`). Tệp dựa vào `source.py` (đọc từ máy chủ), `manifest.py` (kiểm chữ ký), `fsutil.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, hằng số | 1–22 | `logger`, `MAX_APPLY_ATTEMPTS` |
| `remote_root()` | 25–27 | Thư mục/URL của phần mềm trên nơi phát hành |
| `installed_version()` | 30–32 | Phiên bản đang cài, dạng so sánh được |
| `bad_versions()`, `mark_bad()` | 35–46 | Danh sách phiên bản lỗi trên máy này |
| `fetch_manifest()` | 49–56 | Tải và kiểm chữ ký `latest.json` |
| `check()` | 59–68 | Chỉ hỏi "có bản mới không" |
| `read_staged()`, `clear_staged()` | 71–84 | Đọc / xóa gói chờ cài |
| `_staged_is_current()` | 87–93 | Gói đã tải có còn dùng được không (khỏi tải lại) |
| `_download()` | 96–122 | Tải gói về tệp `.part`, kiểm kích thước và SHA-256 |
| `_remove_other_packages()` | 125–132 | Dọn các gói cũ |
| `stage()` | 135–168 | Toàn bộ bước tải ngầm |
| `load_verified_staged()` | 171–189 | Kiểm lại gói chờ ngay trước khi cài |
| `record_attempt()` | 192–204 | Đếm lần cài thất bại, quá 3 lần thì bỏ |

### Dòng 1–22 — Docstring, import và hằng số

```python
# ◄ docstring đầu tệp: bước này chỉ TẢI và KIỂM, không thay tệp nào của phần mềm đang chạy
"""
Bước 1 - kiểm tra và TẢI NGẦM bản mới (`Updater.exe stage`). Không đụng vào tệp đang chạy.

Kết quả là `.updates/staged.json` + gói zip + bản sao latest.json và chữ ký (để bước cài
kiểm tra lại lần nữa ngay trước khi thay tệp).
"""
from __future__ import annotations

import hashlib                          # ◄ tính SHA-256 ngay trong lúc tải
import logging
from typing import Any, Dict, Optional

from updater import source              # ◄ đọc tệp từ URL hoặc thư mục chia sẻ
from updater.config import Context      # ◄ thư mục cài đặt + cấu hình + các đường dẫn trong .updates
from updater.errors import UpdateError, VerificationError
from updater.fsutil import (ensure_work_dir, file_sha256, read_json, write_bytes_atomic,
                            write_json_atomic)
from updater.manifest import Manifest, parse_version, verify_manifest

logger = logging.getLogger(__name__)    # ◄ logger tên "updater.stage"; nơi ghi (updater.log) do cli._setup_logging() cấu hình

MAX_APPLY_ATTEMPTS = 3                  # ◄ cài thất bại đủ ngần này lần thì bỏ phiên bản đó trên máy này
```

`MAX_APPLY_ATTEMPTS` có một bản sao cùng giá trị trong `src/services/update_service.py` (phần mềm chính dùng nó
để bỏ qua gói đã thử quá số lần). Hai chương trình không dùng chung mã, nên đổi một nơi phải đổi cả nơi kia.

### Dòng 25–46 — Nơi phát hành, phiên bản đang cài và danh sách phiên bản lỗi

```python
def remote_root(ctx: Context) -> str:
    """Thư mục của phần mềm này trên nơi phát hành: <server>/<app_name>."""
    # ◄ release_dir chỉ khác rỗng khi chạy từ trình cài lần đầu (install.py); bình thường ghép server + app_name
    return ctx.release_dir or source.join(ctx.config.server, ctx.config.app_name)


def installed_version(ctx: Context):
    """Phiên bản đang cài (đọc từ data/update_information.json của thư mục cài đặt)."""
    return parse_version(ctx.config.current_version)     # ◄ chuỗi "1.0.0" -> đối tượng Version so sánh được


def bad_versions(ctx: Context) -> set[str]:
    """Các phiên bản đã bị đánh dấu lỗi trên máy này (không tải/cài lại)."""
    value = read_json(ctx.bad_versions_file, [])         # ◄ chưa có tệp hoặc tệp hỏng -> danh sách rỗng
    return {str(v) for v in value} if isinstance(value, list) else set()     # ◄ tập hợp chuỗi; nội dung lạ thì coi như rỗng


def mark_bad(ctx: Context, version: str) -> None:
    """Thêm `version` vào danh sách bản lỗi."""
    versions = bad_versions(ctx) | {version}             # ◄ phép hợp hai tập: thêm mà không trùng
    ensure_work_dir(ctx.work_dir)                        # ◄ bảo đảm .updates tồn tại trước khi ghi
    write_json_atomic(ctx.bad_versions_file, sorted(versions))   # ◄ ghi nguyên tử một danh sách đã sắp xếp
    logger.warning("Đánh dấu phiên bản %s là lỗi; sẽ không cài lại", version)
```

`bad_versions.json` chỉ là một mảng chuỗi, ví dụ `["1.0.1"]`. Một phiên bản bị đưa vào đây khi: cài thất bại đủ
3 lần (`record_attempt()`), chạy thử thất bại (`apply._discard_broken_version()`), mở lên rồi chết
(`apply.apply_staged()`), hoặc vừa bị gỡ bằng lệnh `rollback` (`cli._cmd_rollback()`). Phiên bản nằm trong danh
sách sẽ không bao giờ được tải lại trên máy đó; cách thoát ra là phát hành một phiên bản cao hơn, xóa tay tệp
này, hoặc chạy lại `Setup.exe` (nó xóa tệp này trước khi cài).

So khớp là so CHUỖI phiên bản đúng như trong `latest.json`, không phải so đối tượng `Version`.

### Dòng 49–68 — `fetch_manifest()` và `check()`: hỏi máy chủ

```python
def fetch_manifest(ctx: Context) -> tuple[Manifest, bytes, Optional[bytes]]:
    """Tải + kiểm chữ ký latest.json. Trả (manifest, bytes gốc, chữ ký)."""
    root = remote_root(ctx)
    data = source.read_small(source.join(root, "latest.json"))   # ◄ nội dung thô của bản kê khai (tối đa 1 MB)
    signature = None
    if ctx.config.public_key:                            # ◄ máy có khóa công khai mới cần tải tệp chữ ký
        signature = source.read_small(source.join(root, "latest.json.sig"))
    # ◄ verify_manifest ném VerificationError nếu chữ ký sai; trả thêm bytes gốc + chữ ký để lưu lại cho bước cài kiểm lần nữa
    return verify_manifest(data, signature, ctx.config), data, signature


def check(ctx: Context) -> Optional[Manifest]:
    """Trả bản kê khai nếu có phiên bản MỚI HƠN bản đang cài và chưa bị đánh dấu lỗi."""
    manifest, _data, _sig = fetch_manifest(ctx)          # ◄ tên bắt đầu bằng _ : giá trị nhận về nhưng không dùng
    if manifest.parsed_version <= installed_version(ctx):    # ◄ bằng hoặc cũ hơn bản đang cài thì không tính là "mới"
        logger.info("Đang dùng bản mới nhất (%s)", ctx.config.current_version)
        return None
    if manifest.version in bad_versions(ctx):
        logger.info("Bỏ qua phiên bản %s (đã từng lỗi)", manifest.version)
        return None
    return manifest
```

`fetch_manifest()` là cửa duy nhất đưa dữ liệu từ máy chủ vào: mọi thứ đi tiếp đều đã qua `verify_manifest()`.
Phép so `<=` ở dòng 62 (và dòng 138 của `stage()`) là lớp chống "ép hạ cấp": một bản kê khai cũ dù còn chữ ký
đúng cũng không được cài, vì phiên bản của nó không lớn hơn bản đang có. `check()` chỉ phục vụ lệnh
`Updater.exe check` (xem bằng tay), không tải gói.

### Dòng 71–93 — Đọc, xóa và xét lại gói chờ cài

```python
def read_staged(ctx: Context) -> Optional[Dict[str, Any]]:
    """Nội dung staged.json (gói đang chờ cài), None nếu không có/hỏng."""
    staged = read_json(ctx.staged_file)
    return staged if isinstance(staged, dict) and staged.get("version") else None    # ◄ phải là object có "version" khác rỗng


def clear_staged(ctx: Context) -> None:
    """Xóa gói đã tải (sau khi cài xong hoặc khi gói không còn dùng được)."""
    staged = read_staged(ctx)
    for key in ("package_file", "manifest_file", "signature_file"):
        name = (staged or {}).get(key)                   # ◄ `staged or {}`: staged là None vẫn gọi .get được
        if name:
            (ctx.packages_dir / name).unlink(missing_ok=True)    # ◄ xóa tệp; không có sẵn thì thôi, không báo lỗi
    ctx.staged_file.unlink(missing_ok=True)              # ◄ xóa staged.json SAU CÙNG: nó là dấu hiệu "có gói chờ"


def _staged_is_current(ctx: Context, manifest: Manifest) -> bool:
    """Gói đã tải trước đó có đúng là bản `manifest` và còn nguyên vẹn không (để khỏi tải lại)."""
    staged = read_staged(ctx)
    # ◄ không có gói chờ, hoặc gói chờ là phiên bản khác / mã băm khác với bản máy chủ đang công bố -> phải tải lại
    if not staged or staged.get("version") != manifest.version or staged.get("sha256") != manifest.sha256:
        return False
    package = ctx.packages_dir / str(staged.get("package_file", ""))
    return package.is_file() and file_sha256(package) == manifest.sha256     # ◄ tệp zip còn đó VÀ băm lại vẫn đúng
```

Nhờ `_staged_is_current()`, lệnh `stage` chạy lại nhiều lần (4 giờ một lần) không tải lại gói đã có: nó chỉ đọc
tệp zip để băm lại rồi trả mã 10. Kiểm thử `test_stage_is_idempotent` kiểm đúng điều này.

### Dòng 96–122 — `_download()`: tải gói về tệp `.part` và kiểm tra

```python
def _download(ctx: Context, manifest: Manifest, target_name: str) -> None:
    """Tải gói về .part, băm trong lúc tải, đúng kích thước + mã băm thì mới đổi tên."""
    location = source.join(remote_root(ctx), manifest.package)   # ◄ ví dụ <server>/DucQuan/packages/DucQuan-1.0.1.zip
    target = ctx.packages_dir / target_name              # ◄ tên cuối cùng: .updates/packages/DucQuan-1.0.1.zip
    part = target.with_name(target.name + ".part")       # ◄ tên tạm trong lúc tải: ...zip.part
    digest = hashlib.sha256()                            # ◄ bộ băm, được nạp dần từng khối
    received = 0                                         # ◄ số byte đã nhận

    def on_chunk(block: bytes) -> None:
        """Được gọi với từng khối tải về: đếm kích thước và cập nhật mã băm."""
        nonlocal received                                # ◄ cho phép hàm lồng GÁN lại biến `received` của hàm ngoài
        received += len(block)
        if received > manifest.size:                     # ◄ nhận nhiều hơn kích thước đã ký: dừng ngay, không tải tiếp
            raise VerificationError("Gói tải về lớn hơn kích thước công bố")
        digest.update(block)

    logger.info("Đang tải %s (%d byte)", location, manifest.size)
    try:
        # ◄ một lệnh `with` mở hai thứ: luồng đọc từ nơi phát hành và tệp .part để ghi; ra khỏi khối là cả hai được đóng
        with source.open_stream(location) as (stream, _size), open(part, "wb") as out:
            source.copy_to(stream, out, on_chunk)        # ◄ chép từng khối 256 KB, mỗi khối đi qua on_chunk trước khi ghi
        if received != manifest.size:                    # ◄ kết nối đứt sớm: thiếu byte
            raise VerificationError(f"Gói tải về thiếu dữ liệu ({received}/{manifest.size} byte)")
        if digest.hexdigest() != manifest.sha256:        # ◄ đủ byte nhưng nội dung khác bản đã ký
            raise VerificationError("SHA-256 của gói tải về không khớp bản kê khai")
        part.replace(target)                             # ◄ chỉ khi mọi thứ đúng mới đổi .part thành tên thật
    finally:
        part.unlink(missing_ok=True)                     # ◄ lỗi ở đâu cũng dọn tệp .part; đã đổi tên rồi thì không còn gì để xóa
```

Ba lớp kiểm tra, theo thứ tự rẻ tới đắt: (1) không nhận quá `size` - chặn ngay trong lúc tải, kẻ giả mạo không
thể bắt máy tải một tệp vô tận; (2) nhận đủ đúng `size`; (3) SHA-256 khớp. `size` và `sha256` lấy từ bản kê khai
ĐÃ KIỂM CHỮ KÝ, nên gói vượt qua được ba lớp này chính là gói người phát hành đã ký.

Tệp chỉ mang tên thật (`.zip`) khi đã hoàn chỉnh và đúng. Mọi tên `.zip` trong `packages/` vì thế đều là gói đã
tải trọn vẹn tại thời điểm đổi tên (bước cài vẫn băm lại lần nữa, phòng tệp bị hỏng sau đó).

Điều cần biết khi vận hành: không có tải tiếp. Lỗi giữa chừng là xóa `.part`, lần sau tải lại từ byte đầu. Phần
mềm chính lại chỉ chờ mỗi lượt `stage` tối đa 30 phút rồi hủy nó (`STAGE_TIMEOUT_SECONDS` ở
`src/services/update_service.py`). Gói quá lớn so với đường truyền vì thế có thể không bao giờ tải xong.

### Dòng 125–132 — `_remove_other_packages()`: dọn gói cũ

```python
def _remove_other_packages(ctx: Context, keep: set[str]) -> None:
    """Xóa các gói/tệp cũ trong packages_dir, chỉ giữ các tệp tên trong `keep`."""
    for item in ctx.packages_dir.iterdir():              # ◄ duyệt mọi thứ trong .updates/packages
        if item.name not in keep:
            try:
                item.unlink()                            # ◄ gói của phiên bản cũ, tệp .part / .tmp sót lại
            except OSError:
                pass                                     # ◄ không xóa được (đang bị khóa) thì để lần sau
```

### Dòng 135–168 — `stage()`: toàn bộ bước tải ngầm

```python
def stage(ctx: Context) -> Optional[Manifest]:
    """Tải bản mới nếu có. Trả bản kê khai của gói đang chờ cài (None nếu không có bản mới)."""
    manifest, manifest_bytes, signature = fetch_manifest(ctx)    # ◄ lỗi mạng / sai chữ ký thì ném lỗi, dừng tại đây
    if manifest.parsed_version <= installed_version(ctx) or manifest.version in bad_versions(ctx):
        if read_staged(ctx):
            clear_staged(ctx)     # Gói cũ không còn cần (đã cài, hoặc bị rút lại)
        logger.info("Không có bản mới (đang dùng %s, máy chủ có %s)",
                    ctx.config.current_version, manifest.version)
        return None                                      # ◄ None -> lệnh stage trả mã thoát 0

    ensure_work_dir(ctx.work_dir)                        # ◄ tạo .updates (ẩn) nếu chưa có
    ctx.packages_dir.mkdir(parents=True, exist_ok=True)
    if _staged_is_current(ctx, manifest):                # ◄ đã tải đúng bản này từ lượt trước và tệp còn nguyên
        logger.info("Bản %s đã tải sẵn, đang chờ cài", manifest.version)
        return manifest

    base = f"{ctx.config.app_name}-{manifest.version}"   # ◄ ví dụ "DucQuan-1.0.1": gốc tên của ba tệp sắp lưu
    names = {"package_file": base + ".zip", "manifest_file": base + ".json",
             "signature_file": base + ".json.sig" if signature else ""}      # ◄ không có chữ ký (chế độ thử nghiệm) thì để rỗng
    _download(ctx, manifest, names["package_file"])      # ◄ tải + kiểm kích thước + kiểm SHA-256
    write_bytes_atomic(ctx.packages_dir / names["manifest_file"], manifest_bytes)    # ◄ lưu ĐÚNG các byte đã kiểm chữ ký
    if signature:
        write_bytes_atomic(ctx.packages_dir / names["signature_file"], signature)
    # ◄ ghi staged.json SAU CÙNG: có tệp này nghĩa là gói, bản kê khai và chữ ký đều đã nằm sẵn trên đĩa
    write_json_atomic(ctx.staged_file, {
        "version": manifest.version,
        "sha256": manifest.sha256,
        "force_restart": manifest.force_restart,
        "notes": manifest.notes,
        "attempts": 0,                                   # ◄ số lần cài thất bại, bắt đầu từ 0
        **names,                                         # ◄ trải ba cặp tên tệp ở trên vào cùng dict này
    })
    _remove_other_packages(ctx, {n for n in names.values() if n})    # ◄ giữ đúng 2-3 tệp vừa lưu, xóa phần còn lại
    logger.info("Đã tải xong bản %s, sẽ cài khi phần mềm khởi động lại", manifest.version)
    return manifest                                      # ◄ khác None -> lệnh stage trả mã thoát 10
```

Ví dụ `staged.json` sau khi tải xong:

```json
{
  "version": "1.0.1",
  "sha256": "<64 ký tự hex của gói zip>",
  "force_restart": false,
  "notes": "Sửa lỗi đăng nhập",
  "attempts": 0,
  "package_file": "DucQuan-1.0.1.zip",
  "manifest_file": "DucQuan-1.0.1.json",
  "signature_file": "DucQuan-1.0.1.json.sig"
}
```

**Vì sao viết như vậy.**

- `staged.json` là "điểm chốt" của bước tải. Phần mềm chính chỉ đọc đúng tệp này (`UpdateService.staged_update()`
  lấy `version`, `force_restart`, `notes`, `attempts`) để biết có gói chờ. Ghi nó sau cùng, bằng cách ghi nguyên
  tử, nên không bao giờ có chuyện "thấy gói chờ nhưng tệp zip chưa tải xong".
- Bản kê khai và chữ ký được chép nguyên văn vào `packages/`. Bước cài sẽ kiểm chữ ký lần nữa trên chính các byte
  này mà không cần hỏi lại máy chủ (lúc cài có thể không có mạng).
- Khi máy chủ không còn bản mới hơn (đã cài xong, người phát hành rút bản đó, hoặc bản đó vừa bị đánh dấu lỗi) mà
  trên máy còn gói chờ, dòng 139–140 xóa gói chờ đi để không cài nhầm một bản đã bị rút.
- Khi có phiên bản mới hơn gói đang chờ: tải bản mới, ghi đè `staged.json` (đếm lại từ 0), rồi
  `_remove_other_packages()` xóa gói cũ. Trong lúc đang tải, `staged.json` cũ vẫn trỏ tới các tệp cũ còn nguyên.

### Dòng 171–189 — `load_verified_staged()`: kiểm lại ngay trước khi cài

```python
def load_verified_staged(ctx: Context) -> tuple[Dict[str, Any], Manifest]:
    """
    Đọc gói đang chờ và KIỂM TRA LẠI (chữ ký + mã băm) ngay trước khi cài, phòng tệp bị sửa
    trong lúc chờ. Ném UpdateError nếu không dùng được.
    """
    staged = read_staged(ctx)
    if not staged:
        raise UpdateError("Không có gói nào đang chờ cài")
    manifest_bytes = (ctx.packages_dir / str(staged.get("manifest_file", ""))).read_bytes()  # ◄ bản sao latest.json lúc tải
    signature = None
    if staged.get("signature_file"):
        signature = (ctx.packages_dir / staged["signature_file"]).read_bytes()
    manifest = verify_manifest(manifest_bytes, signature, ctx.config)    # ◄ kiểm chữ ký LẦN HAI, bằng khóa công khai hiện có
    if manifest.version != staged.get("version"):        # ◄ staged.json nói một phiên bản, bản kê khai đã ký nói phiên bản khác
        raise VerificationError("staged.json không khớp bản kê khai")
    package = ctx.packages_dir / str(staged.get("package_file", ""))
    if not package.is_file() or file_sha256(package) != manifest.sha256:     # ◄ băm lại toàn bộ tệp zip, so với mã băm đã ký
        raise VerificationError("Gói đang chờ cài bị thiếu hoặc đã bị thay đổi")
    return staged, manifest
```

Gói có thể nằm chờ nhiều giờ hoặc nhiều ngày trong `.updates/packages`. Hàm này bảo đảm quyết định cài luôn dựa
trên một chữ ký hợp lệ tại ĐÚNG lúc cài: `staged.json` chỉ là tệp chỉ đường (tên ba tệp), còn phiên bản, mã băm
và các cờ đều lấy lại từ bản kê khai đã kiểm chữ ký. Tệp zip hỏng đĩa, bị cắt cụt hay bị thay đều bị phát hiện ở
dòng 187. Nếu tệp bản kê khai/chữ ký bị mất, `read_bytes()` ném `OSError`; `apply.apply_staged()` bắt cả
`UpdateError` lẫn `OSError`, xóa gói chờ và để lượt `stage` sau tải lại.

### Dòng 192–204 — `record_attempt()`: đếm lần cài thất bại

```python
def record_attempt(ctx: Context) -> int:
    """Tăng số lần cài thất bại; quá MAX_APPLY_ATTEMPTS thì bỏ gói và đánh dấu phiên bản lỗi."""
    staged = read_staged(ctx)
    if not staged:
        return 0
    attempts = int(staged.get("attempts", 0) or 0) + 1   # ◄ `or 0`: giá trị null/rỗng cũng coi là 0
    if attempts >= MAX_APPLY_ATTEMPTS:                   # ◄ lần thất bại thứ 3: thôi không thử nữa
        mark_bad(ctx, str(staged["version"]))            # ◄ ghi vào bad_versions.json
        clear_staged(ctx)                                # ◄ xóa gói + staged.json
    else:
        staged["attempts"] = attempts
        write_json_atomic(ctx.staged_file, staged)       # ◄ ghi lại staged.json với số đếm mới
    return attempts
```

Chỉ `apply.apply_staged()` gọi hàm này, và chỉ khi lỗi xảy ra ở bước giải nén hoặc đổi chỗ tệp (lỗi "có thể do
hoàn cảnh", ví dụ một tệp đang bị khóa). Cơ chế đếm giúp không lặp vô hạn: mỗi lần mở phần mềm, có gói chờ là
phần mềm lại giao cho Updater cài; nếu lần nào cũng lỗi thì sau ba lần gói bị bỏ.

Mặt trái cần biết: bộ đếm không phân biệt lỗi tạm thời với lỗi thật. Ba lần liền gặp tệp bị khóa (do phần mềm
diệt virus chẳng hạn) cũng khiến phiên bản đó bị đánh dấu lỗi vĩnh viễn trên máy ấy, dù bản build hoàn toàn tốt.

**Tóm tắt luồng chạy**
- `cli._cmd_stage()` giữ khóa (không chờ) → `apply.recover_interrupted()` → `stage(ctx)`.
- `stage()` → `fetch_manifest()`: `source.read_small()` đọc `latest.json` và `.sig` → `manifest.verify_manifest()`.
- Không mới hơn bản đang cài, hoặc nằm trong `bad_versions.json` → dọn gói chờ thừa, trả `None` (mã thoát 0).
- Đã có sẵn gói đúng bản, còn nguyên → trả luôn (mã thoát 10), không tải lại.
- `_download()` tải về `.part`, kiểm kích thước + SHA-256, đổi tên → lưu bản sao bản kê khai + chữ ký → ghi
  `staged.json` → dọn gói cũ → mã thoát 10.
- Về sau, `apply.apply_staged()` gọi `load_verified_staged()` để kiểm lại, `record_attempt()` khi cài lỗi,
  `mark_bad()` khi bản mới hỏng, `clear_staged()` khi xong.

**Lưu ý khi sửa tệp này**
- Tên các khóa trong `staged.json` (`version`, `force_restart`, `notes`, `attempts`) được phần mềm chính đọc
  trong `src/services/update_service.py`. Đổi tên khóa ở đây mà không sửa bên kia là phần mềm không còn thấy gói chờ.
- Giữ thứ tự trong `stage()`: gói → bản kê khai → chữ ký → `staged.json` → dọn. Ghi `staged.json` sớm hơn là tạo ra
  khoảng thời gian "có gói chờ" mà tệp chưa đủ.
- `stage()` so với `ctx.config.current_version` được đọc lúc tiến trình khởi động. Nếu trong cùng tiến trình có
  bước làm đổi phiên bản trên đĩa trước khi gọi `stage()` (như `recover_interrupted()`), giá trị này có thể đã cũ.
- Đừng bỏ bước kiểm `received > manifest.size` trong `on_chunk`: đó là thứ ngăn một máy chủ giả đổ dữ liệu vô hạn.

---

## `update_app/updater/apply.py`

**Vai trò.** Bước 2 của việc cập nhật, cũng là phần trọng yếu nhất về an toàn: thay các tệp của phần mềm sao cho
dù lỗi, bị tắt ngang hay mất điện ở bất kỳ thời điểm nào thì vẫn đưa được máy về một trạng thái dùng được.
`cli._cmd_apply()` và `install.install()` gọi `apply_staged()`; `cli._cmd_stage()`, `cli._cmd_rollback()` và
`install.install()` gọi `recover_interrupted()`; `cli._cmd_rollback()` gọi `rollback()`; `cli._relaunch_old()` và
`install._run()` gọi `launch_app()`. `tools/publish.py` mượn hai hằng `SELF_TEST_FLAG`, `SELF_TEST_TIMEOUT` để chạy
thử bản build trước khi phát hành. Tệp dựa vào `stage.py` (đặt bí danh `staging`), `fsutil.py`, `winapi.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–16 | Bảy bước thay tệp an toàn |
| Import, hằng số | 17–44 | `JOURNAL`, `FILES`, `MAX_UNPACKED_BYTES`, `SELF_TEST_FLAG`, `SELF_TEST_TIMEOUT` |
| `extract_package()` | 51–72 | Giải nén gói vào `.updates/new`, kiểm từng tên tệp |
| `_install_path()` | 79–81 | Tên tệp trong gói → đường dẫn thật trong thư mục cài đặt |
| `_swap()` | 84–115 | Đổi chỗ tệp cũ/mới có nhật ký |
| `_undo()` | 118–150 | Trả thư mục cài đặt về như trước, theo nhật ký |
| `_finalize()` | 153–163 | Chốt: `backup` thành `previous`, dọn rác |
| `recover_interrupted()` | 166–178 | Xử lý lượt cập nhật bị ngắt ở lần chạy trước |
| `run_self_test()` | 185–206 | Chạy thử `<exe> --update-self-test` |
| `launch_app()`, `launch_and_watch()` | 209–233 | Mở phần mềm, theo dõi nó vài giây |
| `apply_staged()` | 240–306 | Toàn bộ bước cài |
| `_discard_broken_version()` | 309–322 | Bỏ bản mới không qua chạy thử |
| `rollback()` | 325–329 | Quay về phiên bản liền trước |

### Dòng 1–16 — Docstring: bảy bước thay tệp an toàn

```python
# ◄ docstring đầu tệp: bản tóm tắt chính xác của toàn bộ thuật toán; các hàm bên dưới lần lượt hiện thực từng bước
"""
Bước 2 - CÀI gói đã tải (`Updater.exe apply`). Chạy khi phần mềm chính đã/đang thoát.

Cách thay tệp an toàn:
1. Giải nén gói vào `.updates/new` (cùng ổ đĩa với thư mục cài đặt).
2. Ghi NHẬT KÝ `.updates/backup/journal.json` liệt kê mọi tệp sẽ thay TRƯỚC khi đụng vào tệp nào.
3. Với từng tệp: đổi tên tệp cũ sang `.updates/backup/files/...` rồi đổi tên tệp mới vào chỗ.
   Đổi tên (không ghi đè) nên làm được cả với Updater.exe đang chạy, và không bao giờ có tệp ghi dở.
4. Lỗi giữa chừng -> khôi phục theo nhật ký. Mất điện giữa chừng -> lần chạy sau thấy nhật ký
   chưa xong và tự khôi phục (recover_interrupted).
5. Chạy thử bản mới (`<exe> --update-self-test`, nếu bản kê khai bật `self_test`): lỗi thì khôi
   phục ngay bản cũ và đánh dấu phiên bản đó là lỗi (không tải lại nữa).
6. Xong -> `backup` đổi thành `previous` (giữ một bản để `Updater.exe rollback`).
7. Nếu được yêu cầu mở lại phần mềm: theo dõi vài giây, phần mềm mới thoát với mã lỗi thì tự quay
   về bản cũ và đánh dấu phiên bản đó là lỗi.
"""
```

Hàm tương ứng với từng bước: 1 → `extract_package()`; 2–3 → `_swap()`; 4 → `_undo()` và `recover_interrupted()`;
5 → `run_self_test()` và `_discard_broken_version()`; 6 → `_finalize()`; 7 → `launch_and_watch()` và `rollback()`.
`apply_staged()` là hàm nối tất cả lại theo đúng thứ tự.

**Vì sao ĐỔI TÊN chứ không chép đè.** Ba lý do, đều đã kiểm trên Windows 11:

- Windows không cho ghi đè hay xóa một tệp exe đang chạy, nhưng cho ĐỔI TÊN nó. Nhờ vậy chính `Updater.exe` đang
  chạy cũng được thay bằng bản mới.
- Đổi tên trong cùng một ổ đĩa là một thao tác tức thời của hệ thống tệp, không phụ thuộc kích thước tệp. Không
  có lúc nào tồn tại một tệp "mới chép được một nửa".
- Tệp cũ không bị mất: nó chỉ chuyển chỗ sang `.updates/backup/files`. Muốn quay lại chỉ việc đổi tên ngược về.

### Dòng 17–44 — Import và hằng số

```python
from __future__ import annotations

import logging
import os                               # ◄ os.replace: đổi tên / chuyển chỗ tệp trong cùng ổ đĩa
import shutil                           # ◄ copyfileobj: chép dữ liệu khi giải nén
import subprocess                       # ◄ chạy thử bản mới và mở lại phần mềm
import time
import zipfile                          # ◄ đọc gói cập nhật (.zip)
from pathlib import Path
from typing import List, Optional, Sequence

from updater import stage as staging    # ◄ bí danh `staging` để khỏi trùng tên với hàm stage()
from updater.config import Context
from updater.errors import UpdateError, VerificationError
from updater.fsutil import (ensure_work_dir, read_json, remove_tree, retry, safe_relative,
                            write_json_atomic)
from updater.winapi import CREATE_NO_WINDOW, spawn_detached

logger = logging.getLogger(__name__)    # ◄ logger "updater.apply", ghi vào .updates/logs/updater.log

JOURNAL = "journal.json"                # ◄ tên tệp nhật ký thay tệp (nằm trong backup/ hoặc previous/)
FILES = "files"                         # ◄ thư mục con chứa các tệp cũ được cất đi
MAX_UNPACKED_BYTES = 4 * 1024 ** 3     # Chặn "zip bomb": 4 GB sau giải nén là quá đủ
# Phần mềm chính nhận cờ này thì chỉ nạp mã + kiểm tra tài nguyên rồi thoát (mã 0 = ổn), không mở
# giao diện. Xem _run_update_self_test() trong src/main.py.
SELF_TEST_FLAG = "--update-self-test"   # ◄ phải giống hệt hằng SELF_TEST_FLAG trong src/services/update_service.py
# Bản PyInstaller một tệp phải giải nén trước khi chạy: máy chậm có thể mất vài chục giây
SELF_TEST_TIMEOUT = 120                 # ◄ giây: chạy thử lâu hơn thế thì coi như thất bại
```

Mọi `import` đều nằm ở đầu tệp, không có lệnh `import` nào trong thân hàm. Với tệp này đó là yêu cầu an toàn chứ
không chỉ là thói quen - xem "Lưu ý khi sửa tệp này" ở cuối.

Chú thích gốc ở dòng 41 nhắc tới `_run_update_self_test()` trong `src/main.py`. Hiện không có hàm nào tên như
vậy: việc xử lý cờ nằm ở khối `if SELF_TEST_FLAG in sys.argv[1:]` cuối `src/main.py`, gọi hàm `run_self_test()`
của `src/services/update_service.py`.

"Zip bomb" là tệp zip rất nhỏ nhưng giải nén ra cực lớn, dùng để làm đầy ổ đĩa. Gói ở đây đã được kiểm chữ ký
trước khi giải nén, nên giới hạn 4 GB chỉ là lớp phòng thủ thêm.

### Dòng 47–72 — `extract_package()`: giải nén gói

```python
# ---------------------------------------------------------------------------
# Giải nén
# ---------------------------------------------------------------------------

def extract_package(package: Path, target: Path) -> List[str]:
    """Giải nén gói, trả danh sách tệp (đường dẫn tương đối dạng a/b.c)."""
    remove_tree(target)                                  # ◄ dọn thư mục .updates/new còn sót từ lần trước
    target.mkdir(parents=True)                           # ◄ tạo lại thư mục trống (còn sót tệp không xóa được thì dòng này báo lỗi)
    files: List[str] = []                                # ◄ danh sách tệp đã giải nén, theo đúng thứ tự trong gói
    total = 0                                            # ◄ tổng kích thước sau giải nén, cộng dồn
    with zipfile.ZipFile(package) as archive:
        for info in archive.infolist():                  # ◄ duyệt từng mục trong zip
            if info.is_dir():                            # ◄ mục thư mục: bỏ qua, thư mục sẽ được tạo khi ghi tệp
                continue
            rel = safe_relative(info.filename)           # ◄ chặn `..`, đường dẫn tuyệt đối, ổ đĩa, ghi vào .updates
            total += info.file_size                      # ◄ kích thước sau giải nén ghi trong zip
            if total > MAX_UNPACKED_BYTES:
                raise VerificationError("Gói giải nén quá lớn")
            destination = target.joinpath(*rel.parts)    # ◄ ghép từng phần của đường dẫn vào thư mục đích
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as src, open(destination, "wb") as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)    # ◄ giải nén theo luồng, mỗi lần 1 MB, không nạp cả tệp vào bộ nhớ
            files.append(rel.as_posix())                 # ◄ lưu dạng "a/b.c" (dấu /) bất kể hệ điều hành
    if not files:
        raise VerificationError("Gói cập nhật rỗng")
    return files
```

Hàm tự ghi từng tệp thay vì gọi `archive.extractall()`, để mỗi tên tệp BẮT BUỘC đi qua `safe_relative()` và để có
danh sách chính xác những gì vừa giải nén (danh sách này trở thành kế hoạch thay tệp). Kiểm thử
`test_zip_slip_is_blocked` nhét một mục `../outside.txt` và kiểm rằng hàm ném `VerificationError`, không tệp nào
lọt ra ngoài.

Tới hết hàm này chưa tệp nào của phần mềm bị đụng tới: mọi thứ mới chỉ nằm trong `.updates/new`. Vì `.updates` ở
ngay trong thư mục cài đặt nên các tệp vừa giải nén đã nằm sẵn trên đúng ổ đĩa đích.

### Dòng 75–81 — `_install_path()`: vị trí thật của một tệp

```python
# ---------------------------------------------------------------------------
# Đổi chỗ tệp có nhật ký
# ---------------------------------------------------------------------------

def _install_path(ctx: Context, rel: str) -> Path:
    """Đường dẫn thật trong thư mục cài đặt của tệp `rel` (dạng a/b.c trong gói)."""
    return ctx.install_dir.joinpath(*rel.split("/"))     # ◄ "data/x.json" -> <thư mục cài đặt>\data\x.json
```

### Dòng 84–115 — `_swap()`: đổi chỗ tệp có nhật ký

```python
def _swap(ctx: Context, files: Sequence[str], from_version: str, to_version: str) -> None:
    """
    Thay toàn bộ tệp theo danh sách `files` (đã giải nén ở new_dir), có nhật ký để khôi phục.

    Thứ tự an toàn: ghi nhật ký (state=swapping) -> với từng tệp: chuyển tệp cũ vào backup rồi đưa tệp
    mới vào chỗ -> ghi nhật ký state=done. Mất điện ở bất kỳ đâu, recover_interrupted() biết phải làm gì.
    """
    backup = ctx.backup_dir
    remove_tree(backup)                                  # ◄ bắt đầu với thư mục backup sạch
    (backup / FILES).mkdir(parents=True)                 # ◄ tạo .updates/backup/files
    journal = {
        "state": "swapping",                             # ◄ "đang đổi chỗ": thấy trạng thái này sau khi khởi động lại = lượt cài bị ngắt
        "from_version": from_version,
        "to_version": to_version,
        # Ghi trước toàn bộ kế hoạch: khôi phục chỉ cần đọc danh sách này
        "replaced": [rel for rel in files if _install_path(ctx, rel).exists()],      # ◄ tệp ĐANG CÓ: sẽ bị thay, bản cũ cất vào backup
        "added": [rel for rel in files if not _install_path(ctx, rel).exists()],     # ◄ tệp CHƯA CÓ: bản mới thêm vào; khôi phục = xóa đi
    }
    write_json_atomic(backup / JOURNAL, journal)         # ◄ nhật ký nằm chắc trên đĩa TRƯỚC khi tệp đầu tiên bị đụng tới

    for rel in files:
        current = _install_path(ctx, rel)                # ◄ tệp đang dùng trong thư mục cài đặt
        saved = backup.joinpath(FILES, *rel.split("/"))  # ◄ nơi cất bản cũ: .updates/backup/files/<rel>
        new = ctx.new_dir.joinpath(*rel.split("/"))      # ◄ bản mới vừa giải nén: .updates/new/<rel>
        if current.exists():
            saved.parent.mkdir(parents=True, exist_ok=True)
            retry(lambda c=current, s=saved: os.replace(c, s))   # ◄ bước A: chuyển tệp cũ vào backup (thử lại tới 10 lần nếu bị khóa)
        current.parent.mkdir(parents=True, exist_ok=True)
        retry(lambda n=new, c=current: os.replace(n, c)) # ◄ bước B: đưa tệp mới vào đúng chỗ

    journal["state"] = "done"                            # ◄ mọi tệp đã vào chỗ
    write_json_atomic(backup / JOURNAL, journal)         # ◄ ghi đè nhật ký với trạng thái "done"
```

Đây là trái tim của cơ chế an toàn. Ví dụ nhật ký ngay sau dòng 102, khi cập nhật 1.0.0 → 1.0.1:

```json
{
  "state": "swapping",
  "from_version": "1.0.0",
  "to_version": "1.0.1",
  "replaced": ["DucQuan.exe", "Updater.exe", "data/update_information.json"],
  "added": ["lib/extra.dll"]
}
```

**Vì sao viết như vậy.**

- *Ghi kế hoạch trước, làm sau.* Hai danh sách `replaced` / `added` được tính và ghi xuống đĩa (ghi nguyên tử, có
  `fsync`) trước khi tệp nào bị đổi tên. Dù quá trình dừng ở đâu, người khôi phục chỉ cần đọc nhật ký là biết mọi
  tệp có thể đã bị đụng tới, không phải dò đoán trên đĩa.
- *Mỗi tệp là hai lần đổi tên* (A rồi B), không có thao tác chép. Bảng dưới cho thấy mọi điểm dừng đều khôi phục
  được bằng `_undo()`:

| Dừng ở đâu | Trên đĩa | `_undo()` làm gì với tệp đó |
|---|---|---|
| Trước bước A | Tệp cũ còn nguyên chỗ, backup chưa có bản cất | Không thấy bản cất → bỏ qua (tệp cũ vẫn đúng chỗ) |
| Giữa A và B | Chỗ cũ TRỐNG, bản cũ nằm trong backup | Đưa bản cất về chỗ cũ |
| Sau bước B | Chỗ cũ là tệp mới, bản cũ nằm trong backup | Chuyển tệp mới ra `trash`, đưa bản cất về |
| Tệp thuộc `added`, sau bước B | Có tệp mới ở chỗ trước đây trống | Xóa tệp mới |

- *`lambda c=current, s=saved: ...`*: `retry()` nhận một hàm không tham số. Gán giá trị qua tham số mặc định
  (`c=current`) "chụp" lại giá trị của biến tại vòng lặp hiện tại, tránh lỗi kinh điển là hàm lambda tạo trong
  vòng lặp lại dùng giá trị của vòng sau.
- *Thứ tự tệp là thứ tự trong gói.* `tools/publish.py` ghi `data/update_information.json` vào zip SAU CÙNG, nên
  số phiên bản trên đĩa chỉ đổi khi mọi tệp khác đã vào chỗ.
- *Trạng thái `done`* chỉ có nghĩa "đổi chỗ xong", chưa có nghĩa "bản mới chạy được": bước chạy thử diễn ra sau.

Những điều hàm này KHÔNG làm:

- Không xóa tệp nào không có trong gói. Tệp dữ liệu, tệp log, cấu hình riêng của máy được giữ nguyên - nhưng tệp
  của phiên bản cũ mà phiên bản mới đã bỏ đi cũng nằm lại mãi trong thư mục cài đặt.
- Không làm cho cả lượt thay tệp thành một thao tác duy nhất. Giữa bước A và bước B của một tệp có một khoảnh
  khắc tệp đó vắng mặt; giữa hai tệp thì thư mục cài đặt là hỗn hợp cũ/mới. Nhật ký bảo đảm KHÔI PHỤC ĐƯỢC, nhưng
  việc khôi phục chỉ diễn ra khi `Updater.exe` được chạy lại.

### Dòng 118–150 — `_undo()`: trả mọi thứ về như trước

```python
def _undo(ctx: Context, snapshot: Path) -> None:
    """Đưa thư mục cài đặt về trạng thái trước khi cập nhật, theo nhật ký trong `snapshot`."""
    journal = read_json(snapshot / JOURNAL)              # ◄ snapshot là backup/ (lượt cài dở) hoặc previous/ (lệnh rollback)
    if not isinstance(journal, dict):
        raise UpdateError(f"Không đọc được nhật ký trong {snapshot}")
    errors: List[str] = []                               # ◄ gom lỗi của từng tệp, không dừng ở lỗi đầu tiên
    for rel in journal.get("added", []):                 # ◄ tệp do bản mới THÊM vào: xóa đi
        target = _install_path(ctx, rel)
        try:
            if target.exists():                          # ◄ chưa kịp thêm, hoặc đã xóa ở lần khôi phục trước: bỏ qua
                retry(target.unlink)
        except OSError as exc:
            errors.append(f"{rel}: {exc}")
    for rel in journal.get("replaced", []):              # ◄ tệp bị bản mới THAY: đưa bản cũ về
        saved = snapshot.joinpath(FILES, *rel.split("/"))
        if not saved.exists():
            continue    # Chưa kịp di chuyển -> tệp cũ vẫn nằm nguyên chỗ
        target = _install_path(ctx, rel)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                # Đổi tên tệp mới ra chỗ khác trước (đề phòng đang bị chạy) rồi mới đặt tệp cũ vào
                trash = ctx.work_dir / "trash" / f"{time.time_ns()}-{target.name}"   # ◄ tên không trùng nhờ đồng hồ nano giây
                trash.parent.mkdir(parents=True, exist_ok=True)
                retry(lambda t=target, d=trash: os.replace(t, d))    # ◄ tệp mới -> .updates/trash
            retry(lambda s=saved, t=target: os.replace(s, t))        # ◄ bản cũ từ backup -> về đúng chỗ
        except OSError as exc:
            errors.append(f"{rel}: {exc}")
    if errors:
        raise UpdateError("Khôi phục chưa trọn vẹn: " + "; ".join(errors))   # ◄ GIỮ nguyên snapshot để lần sau làm tiếp
    remove_tree(snapshot)                                # ◄ khôi phục trọn vẹn: nhật ký và bản cất không còn cần
    remove_tree(ctx.work_dir / "trash")
    logger.info("Đã khôi phục về phiên bản %s", journal.get("from_version"))
```

Một hàm dùng cho cả ba tình huống: lượt cài lỗi giữa chừng, lượt cài bị ngắt ở lần chạy trước (hai trường hợp này
`snapshot` là `.updates/backup`), và lệnh quay về bản trước (`snapshot` là `.updates/previous`).

Ba tính chất làm nó đáng tin:

- **Chạy lại bao nhiêu lần cũng được.** Tệp đã được trả về thì không còn bản cất → vòng lặp bỏ qua. Tệp `added`
  đã xóa thì không còn tồn tại → bỏ qua. Vì vậy khôi phục dở (lỗi, hoặc lại mất điện giữa lúc khôi phục) rồi chạy
  lại vẫn cho kết quả đúng.
- **Không vứt bằng chứng khi chưa xong.** Còn tệp nào chưa trả được thì hàm ném `UpdateError` TRƯỚC khi xóa
  `snapshot`. Nhật ký và các bản cất còn nguyên để `recover_interrupted()` thử lại ở lần chạy sau.
- **Không xóa tệp có thể đang chạy.** Tệp mới ở vị trí đích được đổi tên sang `.updates/trash` chứ không xóa
  (Windows cho đổi tên exe đang chạy, không cho xóa). `remove_tree()` dọn `trash` sau, tệp nào còn bị khóa thì để
  lần dọn kế tiếp.

Chi tiết nhỏ: các thư mục rỗng mà bản mới đã tạo ra (cho tệp `added`) không bị xóa. Chúng vô hại.

### Dòng 153–163 — `_finalize()`: chốt bản mới

```python
def _finalize(ctx: Context) -> None:
    """Cập nhật đã xong: giữ bản sao làm `previous` cho lệnh rollback."""
    remove_tree(ctx.previous_dir)                        # ◄ bỏ bản sao của lần cập nhật trước nữa (chỉ giữ một đời)
    try:
        os.replace(ctx.backup_dir, ctx.previous_dir)     # ◄ đổi tên cả thư mục backup -> previous (kèm journal.json bên trong)
    except OSError:
        # previous cũ còn sót tệp bị khóa: không ảnh hưởng gì, chỉ mất khả năng rollback thủ công
        logger.warning("Không giữ được bản sao phiên bản cũ", exc_info=True)
        remove_tree(ctx.backup_dir)                      # ◄ vẫn phải bỏ backup, nếu không lần sau sẽ tưởng còn lượt cài dở
    remove_tree(ctx.new_dir)                             # ◄ .updates/new giờ chỉ còn thư mục rỗng
    remove_tree(ctx.work_dir / "trash")
```

Sự tồn tại của `.updates/backup` chính là dấu hiệu "có lượt cập nhật chưa chốt". `_finalize()` làm dấu hiệu đó
biến mất bằng MỘT lần đổi tên thư mục. Sau đó `.updates/previous/journal.json` (trạng thái `done`, đủ hai danh
sách) cùng các tệp cũ trong `previous/files` là đủ để `rollback()` quay về phiên bản trước.

Windows không cho đổi tên một thư mục đè lên thư mục đã có, kể cả thư mục rỗng (đã thử: `PermissionError`). Vì
vậy nếu `remove_tree(previous)` ở dòng 155 không xóa hết được (còn tệp bị khóa), dòng 157 thất bại và mã đi vào
nhánh `except`: bản mới vẫn được giữ, chỉ mất khả năng `rollback`. Ngược lại, việc `Updater.exe` đời cũ đang chạy
nằm trong `backup/files` không cản việc đổi tên thư mục `backup` (cũng đã thử).

### Dòng 166–178 — `recover_interrupted()`: xử lý lượt cập nhật bị ngắt

```python
def recover_interrupted(ctx: Context) -> None:
    """Gọi đầu mỗi lần chạy: hoàn tất/khôi phục lượt cập nhật bị ngắt (mất điện, bị tắt ngang)."""
    journal = read_json(ctx.backup_dir / JOURNAL)        # ◄ None nếu không có backup/ hoặc chưa có nhật ký
    if not isinstance(journal, dict):
        remove_tree(ctx.backup_dir)                      # ◄ có thư mục backup mà chưa có nhật ký = chưa tệp nào bị đụng: xóa là xong
        return
    if journal.get("state") == "done":                   # ◄ đổi chỗ đã xong, chỉ chưa kịp chốt
        logger.info("Hoàn tất lượt cập nhật lên %s bị ngắt trước đó", journal.get("to_version"))
        _finalize(ctx)                                   # ◄ giữ bản MỚI, làm nốt việc chốt
    else:                                                # ◄ còn "swapping": dừng giữa chừng lúc đổi chỗ
        logger.warning("Lượt cập nhật lên %s bị ngắt giữa chừng -> khôi phục bản %s",
                       journal.get("to_version"), journal.get("from_version"))
        _undo(ctx, ctx.backup_dir)                       # ◄ trả về bản CŨ; không trả hết được thì ném UpdateError
```

Bảng quyết định khi một lệnh Updater bắt đầu chạy:

| Thấy gì trong `.updates/backup` | Nghĩa là | Việc làm |
|---|---|---|
| Không có thư mục, hoặc không có `journal.json` | Không có gì dở dang (hoặc dừng trước khi ghi nhật ký) | Xóa thư mục thừa |
| `state = "swapping"` | Bị ngắt trong lúc đổi chỗ: thư mục cài đặt có thể là hỗn hợp cũ/mới | `_undo()`: về hẳn bản cũ |
| `state = "done"` | Đổi chỗ xong, bị ngắt trước khi chốt | `_finalize()`: giữ bản mới |

Hàm được gọi ở đầu `apply_staged()`, `cli._cmd_stage()`, `cli._cmd_rollback()` và `install.install()`, luôn trong
lúc đang giữ khóa `updater_lock`. Kiểm thử `test_power_cut_mid_swap_is_recovered_next_run` giả lập mất điện ở lần
đổi tên thứ tư rồi kiểm rằng lần chạy sau đưa máy về đúng bản cũ và cài lại thành công.

Hai hệ quả tinh tế nên biết:

- **`done` chưa phải là "đã chạy thử đạt".** `_swap()` ghi `done` xong thì `apply_staged()` mới chạy thử bản mới
  (tối đa 120 giây). Nếu Updater bị tắt đúng trong khoảng đó (ví dụ người dùng đóng phần mềm rồi tắt máy luôn),
  lần chạy sau thấy `done` và chốt bản mới mà CHƯA qua chạy thử. Nếu bản đó lại đúng là bản hỏng trên máy này,
  phần mềm không mở được và phải gõ tay `Updater.exe rollback --relaunch`.
- **Lệnh `stage` cũng gọi hàm này, trong lúc phần mềm ĐANG CHẠY.** Nếu còn nhật ký `swapping` mà phần mềm vẫn mở
  lên được và không tự giao việc cài (vì không còn gói chờ hợp lệ), thì lượt `stage` đầu tiên sẽ trả tệp cũ về
  ngay bên dưới phần mềm đang chạy. Nhờ đổi tên nên việc này làm được, nhưng tiến trình đang chạy vẫn là bản
  "hỗn hợp" cho tới khi được mở lại.

### Dòng 181–206 — `run_self_test()`: chạy thử bản mới trước khi chốt

```python
# ---------------------------------------------------------------------------
# Chạy thử bản mới, mở lại phần mềm và theo dõi
# ---------------------------------------------------------------------------

def run_self_test(ctx: Context) -> bool:
    """
    Chạy `<exe> --update-self-test` ẩn và chờ kết quả. True nếu thoát với mã 0.
    Bắt được lỗi hay gặp nhất của một bản build hỏng: thiếu module/thư viện, thiếu tệp tài nguyên.
    """
    command = [str(ctx.exe_path), SELF_TEST_FLAG]        # ◄ chính tệp exe MỚI vừa được đưa vào chỗ, kèm cờ --update-self-test
    try:
        # ◄ subprocess.run mở tiến trình con rồi CHỜ nó kết thúc; cwd = thư mục cài đặt, giống lúc phần mềm chạy thật
        # ◄ CREATE_NO_WINDOW: không bật cửa sổ console; DEVNULL: cắt hẳn vào/ra chuẩn (Updater chạy ẩn, không có gì cho mượn)
        # ◄ timeout: quá 120 giây thì thôi chờ; check=False: mã thoát khác 0 không ném lỗi, để tự xét ở dưới
        result = subprocess.run(command, cwd=str(ctx.install_dir),
                                creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=SELF_TEST_TIMEOUT, check=False)
    except subprocess.TimeoutExpired:                    # ◄ subprocess.run đã tự "kill" tiến trình con trước khi ném lỗi này
        logger.error("Chạy thử bản mới quá %d giây", SELF_TEST_TIMEOUT)
        return False
    except OSError:                                      # ◄ Windows không chạy nổi tệp exe (thiếu, hỏng, bị chặn...)
        # ◄ logger.exception: ghi kèm dấu vết lỗi (traceback) vào updater.log
        logger.exception("Không chạy thử được %s", ctx.exe_path)
        return False
    if result.returncode != 0:                           # ◄ phần mềm tự báo "không ổn", hoặc sập trước khi kịp báo
        logger.error("Chạy thử bản mới thất bại (mã thoát %s)", result.returncode)
        return False
    logger.info("Chạy thử bản mới: đạt")
    return True                                          # ◄ mã thoát 0: bản mới nạp được mã và đủ tài nguyên
```

Đây là bước 5 trong docstring đầu tệp. Lúc hàm này chạy, mọi tệp của bản mới đã nằm đúng chỗ, còn bản cũ nằm
nguyên trong `.updates/backup` (nhật ký `done`, chưa chốt). Vì vậy nếu phép thử hỏng, `_discard_broken_version()`
chỉ việc gọi `_undo()` là máy trở về y như trước khi cài.

**Phần mềm chính làm gì khi nhận cờ này.** Khối `if SELF_TEST_FLAG in sys.argv[1:]` ở cuối `src/main.py` gọi
`run_self_test()` của `src/services/update_service.py`: kiểm mọi tệp ảnh khai báo trong `IMAGE` có mặt, gọi thử
từng hàm nạp trang (`frame_loader`), rồi thoát với mã 0 (đạt) hoặc 1 (thiếu thứ gì đó). Không cửa sổ nào được mở,
không kết nối CSDL. Riêng việc chạy tới được khối đó đã chứng tỏ mọi lệnh `import` ở đầu `main.py` thành công, tức
bản build không thiếu module.

Bốn kết cục:

| Chuyện xảy ra | Hàm trả | Dòng log |
|---|---|---|
| Thoát với mã 0 | `True` | `Chạy thử bản mới: đạt` |
| Thoát với mã khác 0 (thiếu ảnh, không nạp được trang, sập lúc import) | `False` | `Chạy thử bản mới thất bại (mã thoát ...)` |
| Chạy quá 120 giây (`SELF_TEST_TIMEOUT`) | `False` | `Chạy thử bản mới quá 120 giây` |
| Windows không khởi động được tệp exe (`OSError`) | `False` | `Không chạy thử được ...` kèm traceback |

`tools/publish.py` chạy đúng phép thử này trên máy phát hành trước khi công bố (`self_test_build()`), nên một bản
build hỏng với MỌI máy thường bị chặn từ đó. Phép thử trên máy người dùng bắt phần còn lại: lỗi chỉ có ở máy đó
(thiếu thư viện hệ thống, tệp bị phần mềm diệt virus cách ly...). Kiểm thử `test_run_self_test_reads_exit_code`
thay `subprocess.run` bằng hàm giả để kiểm cả ba nhánh: mã 0, mã khác 0, quá giờ.

Hai điều cần biết khi vận hành. Cả hai xuất phát từ cách phần mềm chính được đóng gói
(`assets/pyinstaller/exe_config.json`: một tệp exe, không console):

- **Hết giờ chỉ dừng được một nửa.** Bản PyInstaller một tệp chạy thành HAI tiến trình: trình khởi chạy (lo giải
  nén) và tiến trình Python thật. Khi hết giờ, `subprocess.run` chỉ "kill" tiến trình nó đã mở, tức trình khởi
  chạy. Tiến trình Python con có thể còn sống thêm và giữ tệp exe mới (lúc đó đã bị `_undo()` chuyển vào
  `.updates/trash`) cho tới khi nó tự thoát; thư mục giải nén tạm của nó trong `%TEMP%` cũng không được dọn.
- **Bản build hỏng có thể hiện hộp thoại.** Với chương trình không console, PyInstaller báo lỗi Python chưa được
  bắt (ví dụ `ModuleNotFoundError` ngay lúc import) bằng một hộp thoại và đứng chờ người dùng bấm. Khi đó phép thử
  không trả mã lỗi ngay mà treo tới khi có người bấm hoặc hết 120 giây. Kết quả cuối vẫn đúng (trả bản cũ), nhưng
  lượt cập nhật không còn "im lặng" và có thể chậm thêm hai phút.

### Dòng 209–233 — `launch_app()` và `launch_and_watch()`: mở phần mềm, theo dõi 20 giây

```python
def launch_app(ctx: Context, args: Sequence[str]) -> subprocess.Popen:
    """Mở phần mềm chính (tách rời khỏi trình cập nhật)."""
    # ◄ [exe, *args]: dấu * trải danh sách tham số ra; trả về đối tượng Popen để bên gọi theo dõi được
    return spawn_detached([str(ctx.exe_path), *args], cwd=str(ctx.install_dir))


def launch_and_watch(ctx: Context, args: Sequence[str], health_seconds: float) -> bool:
    """
    Mở phần mềm mới và theo dõi `health_seconds` giây.
    False nếu không mở được hoặc nó thoát với mã lỗi trong khoảng đó (coi như bản mới hỏng).
    """
    try:
        process = launch_app(ctx, args)                  # ◄ mở bản MỚI với đúng các tham số mà phần mềm trước đó đã được mở
    except OSError:                                      # ◄ Windows từ chối chạy tệp exe
        logger.exception("Không mở được %s", ctx.exe_path)
        return False
    deadline = time.monotonic() + health_seconds         # ◄ hạn chót theo đồng hồ monotonic (không lệch khi chỉnh giờ máy)
    while time.monotonic() < deadline:
        code = process.poll()                            # ◄ poll(): None = còn đang chạy; một số = mã thoát
        if code is not None:
            if code != 0:                                # ◄ chết với mã khác 0 trong thời gian theo dõi: coi là bản mới hỏng
                logger.error("Phiên bản mới thoát với mã lỗi %s sau khi cập nhật", code)
                return False
            return True     # Người dùng tự đóng sớm - không phải lỗi
        time.sleep(0.25)                                 # ◄ hỏi lại 4 lần mỗi giây
    return True                                          # ◄ còn sống sau thời gian theo dõi: coi là ổn
```

`launch_app()` chỉ một dòng nhưng có bốn nơi gọi, với bốn ý khác nhau: `launch_and_watch()` (mở bản MỚI rồi theo
dõi), `apply_staged()` ở dòng 303 (mở lại bản CŨ sau khi tự quay về), `cli._relaunch_old()` (mở bản đang có kèm
`--skip-update` khi lượt cài không thành) và `install._run()` (mở phần mềm sau khi cài lần đầu). Đối tượng `Popen` do
`spawn_detached()` trả về (xem `winapi.py`, tài liệu 16a) cho phép hỏi "tiến trình còn sống không" mà không phải
đứng chờ: đó là `poll()`.

**`launch_and_watch()` coi điều gì là "bản mới hỏng".** Đúng hai điều: không mở được tệp exe, hoặc tiến trình vừa
mở KẾT THÚC với mã thoát khác 0 trong `health_seconds` giây (mặc định 20, đổi bằng `--health-seconds`). Với bản
đóng gói một tệp, tiến trình được theo dõi là trình khởi chạy; nó chờ tiến trình Python thật rồi thoát cùng mã,
nên mã nhận được vẫn đúng là của phần mềm.

Mã thoát của phần mềm chính trong những giây đầu (xem `run_app()` và khối cuối của `src/main.py`):

| Tình huống ở phần mềm chính | Mã thoát | `launch_and_watch()` trả |
|---|---|---|
| Chạy bình thường quá 20 giây | chưa thoát | `True` |
| Người dùng tự đóng sớm | 0 | `True` |
| Đã có một phiên khác đang chạy (`AlreadyRunningError`) | 0 | `True` |
| Không khởi tạo được dịch vụ CSDL, người dùng bấm OK ở hộp báo lỗi | 1 | `False` nếu bấm trong 20 giây |
| Lỗi Python chưa được bắt (bản không console hiện hộp thoại, tiến trình CHƯA thoát) | chưa có | `False` chỉ khi người dùng bấm trong 20 giây |

Hai hệ quả nên biết:

- Cơ chế này chỉ bắt được kiểu hỏng làm tiến trình TỰ KẾT THÚC nhanh. Bản đóng gói không console thường báo lỗi
  khởi động bằng hộp thoại và đứng chờ; người dùng bấm chậm hơn 20 giây thì hàm đã trả `True` và bản lỗi được giữ.
- Chiều ngược lại: MỌI mã thoát khác 0 trong 20 giây đầu đều bị coi là "bản build hỏng", kể cả khi nguyên nhân là
  hoàn cảnh của máy (ví dụ máy chưa cài ODBC Driver nên `run_app()` trả 1). Khi đó phiên bản bị đánh dấu lỗi vĩnh
  viễn trên máy ấy dù bản build hoàn toàn tốt.

Kiểm thử `test_new_version_crashing_is_rolled_back` thay `launch_app` bằng hàm giả: lần mở đầu thoát với mã 3, lần
sau thoát mã 0. Kết quả phải là `"rolled_back"`, tệp cũ về chỗ, phiên bản mới nằm trong `bad_versions.json` và
không bị tải lại.

### Dòng 236–262 — `apply_staged()` (phần 1): dọn lượt dở dang, kiểm lại gói chờ

```python
# ---------------------------------------------------------------------------
# Lệnh apply / rollback
# ---------------------------------------------------------------------------

# ◄ dấu * đứng riêng: các tham số sau nó BẮT BUỘC truyền theo tên (relaunch_args=..., health_seconds=...)
def apply_staged(ctx: Context, *, relaunch_args: Optional[Sequence[str]] = None,
                 health_seconds: float = 20.0) -> str:
    """
    Cài gói đang chờ. `relaunch_args` khác None = mở lại phần mềm sau khi cài.
    Trả "nothing" | "applied" | "rolled_back". Ném UpdateError nếu không cài được
    (khi đó thư mục cài đặt đã được đưa về nguyên trạng).
    """
    ensure_work_dir(ctx.work_dir)                        # ◄ bảo đảm có thư mục .updates
    recover_interrupted(ctx)                             # ◄ việc đầu tiên: xử lý lượt cài dở của lần chạy trước
    if not staging.read_staged(ctx):                     # ◄ không có staged.json hợp lệ = không có gì để cài
        return "nothing"

    try:
        staged, manifest = staging.load_verified_staged(ctx)     # ◄ kiểm chữ ký + băm lại tệp zip NGAY LÚC NÀY (stage.py)
    except (UpdateError, OSError) as exc:                # ◄ OSError: thiếu tệp bản kê khai / chữ ký trong packages/
        logger.error("Gói đang chờ không dùng được, bỏ đi: %s", exc)
        staging.clear_staged(ctx)                        # ◄ xóa gói hỏng để lượt stage sau tải lại từ đầu
        raise UpdateError(str(exc)) from exc             # ◄ đổi mọi loại lỗi thành UpdateError, giữ lỗi gốc trong log

    if manifest.parsed_version <= staging.installed_version(ctx):    # ◄ phiên bản trong gói không mới hơn bản đang cài
        logger.info("Bản %s đã được cài, xóa gói chờ", manifest.version)
        staging.clear_staged(ctx)                        # ◄ gói thừa: bỏ đi
        return "nothing"
```

Ba dòng đầu của thân hàm là "dọn bàn trước khi làm": bảo đảm có `.updates`, xử lý lượt cài dở
(`recover_interrupted()`), rồi mới xét có gì để cài. Thứ tự này quan trọng: nếu lượt trước dừng giữa lúc đổi chỗ,
thư mục cài đặt đang là hỗn hợp cũ/mới, phải trả về bản cũ xong mới được cài lại từ đầu.

Giá trị trả về của cả hàm, và mã thoát mà `cli._cmd_apply()` đổi ra:

| Trả về / ném | Nghĩa | Mã thoát của lệnh `apply` |
|---|---|---|
| `"nothing"` | Không có gói chờ, hoặc gói chờ không mới hơn bản đang cài | 0 |
| `"applied"` | Đã cài bản mới (nếu có mở lại thì bản mới đã sống qua thời gian theo dõi) | 10 |
| `"rolled_back"` | Đã cài, mở lên thì chết → đã quay về bản cũ | 5 |
| `UpdateError` | Không cài được; thư mục cài đặt đã về nguyên trạng, hoặc sẽ được khôi phục ở lần chạy sau | 4 |

Dòng 252–257: `load_verified_staged()` là lần kiểm chữ ký và mã băm thứ hai (lần đầu là lúc tải). Hỏng ở đây nghĩa
là gói trên đĩa không còn đáng tin: xóa đi và báo lỗi, lượt `stage` kế tiếp sẽ tải lại. Lỗi loại này KHÔNG tính vào
bộ đếm ba lần. Kiểm thử `test_package_modified_after_staging_is_rejected` nối thêm một byte vào tệp zip đã tải rồi
kiểm rằng hàm ném `UpdateError`, tệp cũ còn nguyên và gói chờ đã bị xóa.

Dòng 259–262 xử lý một tình huống có thật: lượt trước đã chốt xong bản mới nhưng bị tắt trước khi kịp xóa gói chờ.
`data/update_information.json` trên đĩa khi đó đã ghi phiên bản mới, nên gói chờ "không mới hơn bản đang cài" và
chỉ cần xóa đi. Lưu ý `installed_version(ctx)` lấy từ `ctx.config`, tức cấu hình được đọc MỘT lần lúc tiến trình
khởi động (`cli.main()` gọi `load_context()`), không đọc lại sau `recover_interrupted()`.

### Dòng 264–285 — `apply_staged()` (phần 2): giải nén, đổi chỗ, chạy thử

```python
    from_version = ctx.config.current_version            # ◄ phiên bản đang cài, đọc lúc tiến trình khởi động
    package = ctx.packages_dir / staged["package_file"]  # ◄ tệp zip trong .updates/packages, vừa được băm lại ở trên
    try:
        files = extract_package(package, ctx.new_dir)    # ◄ bước 1: giải nén vào .updates/new, nhận danh sách tệp
        _swap(ctx, files, from_version, manifest.version)    # ◄ bước 2-3: ghi nhật ký rồi đổi chỗ từng tệp
    except Exception as exc:  # pylint: disable=broad-except     # ◄ MỌI lỗi thường: zip hỏng, tệp bị khóa, hết đĩa...
        logger.exception("Cài bản %s thất bại, khôi phục bản %s", manifest.version, from_version)
        try:
            if (ctx.backup_dir / JOURNAL).exists():      # ◄ có nhật ký = _swap() đã bắt đầu, có thể đã đụng vào tệp
                _undo(ctx, ctx.backup_dir)               # ◄ trả mọi tệp về như trước
        except UpdateError:
            # Nhật ký vẫn còn -> lần chạy sau recover_interrupted() sẽ thử khôi phục tiếp
            # ◄ exc_info=True: ghi kèm traceback của lỗi khôi phục
            logger.critical("Khôi phục chưa xong, sẽ thử lại ở lần chạy sau", exc_info=True)
        finally:                                         # ◄ khôi phục được hay không cũng làm hai việc dưới
            remove_tree(ctx.new_dir)                     # ◄ bỏ phần giải nén dở
            staging.record_attempt(ctx)                  # ◄ đếm một lần cài thất bại; đủ 3 lần thì đánh dấu phiên bản lỗi
        # ◄ báo lên cho cli (mã thoát 4); `from exc` giữ lỗi gốc làm nguyên nhân trong traceback
        raise UpdateError(f"Cài bản {manifest.version} thất bại: {exc}") from exc

    # Tệp mới đã vào chỗ nhưng chưa "chốt" (backup vẫn còn): chạy thử trước, hỏng thì trả lại ngay
    if manifest.self_test and not run_self_test(ctx):    # ◄ chỉ chạy thử khi bản kê khai (đã ký) bật self_test
        _discard_broken_version(ctx, manifest.version, from_version)     # ◄ trả bản cũ + đánh dấu phiên bản lỗi + xóa gói chờ
        # ◄ mã thoát 4; lệnh có --relaunch thì cli mở lại bản cũ kèm --skip-update
        raise UpdateError(f"Bản {manifest.version} không chạy được trên máy này, đã khôi phục như trước khi cài")
```

Đây là đoạn thật sự thay tệp. Hai loại thất bại được xử lý khác hẳn nhau:

| | Lỗi khi giải nén / đổi chỗ (dòng 266–280) | Chạy thử thất bại (dòng 283–285) |
|---|---|---|
| Ví dụ | Một tệp đang bị khóa, hết chỗ trên đĩa, tệp zip hỏng | Thiếu module, thiếu ảnh |
| Bản chất | Có thể chỉ do hoàn cảnh lúc đó | Bản build không chạy được trên máy này |
| Trả tệp cũ | `_undo()` nếu đã có nhật ký | `_undo()` bên trong `_discard_broken_version()` |
| Gói chờ | Giữ lại, `attempts` tăng 1 | Xóa |
| Đánh dấu phiên bản lỗi | Ở lần thất bại thứ 3 | Ngay lập tức |
| Lần sau | Phần mềm lại giao cho Updater cài | Chờ người phát hành ra bản cao hơn |

Vài chi tiết đáng chú ý:

- `except Exception` (dòng 269) cố ý rộng: bất kỳ lỗi nào trong lúc giải nén hay đổi chỗ đều phải dẫn tới việc trả
  tệp cũ. Nó KHÔNG bắt `BaseException` (ví dụ `KeyboardInterrupt`), và dĩ nhiên không bắt được việc tiến trình bị
  giết hay mất điện. Các trường hợp đó để lại nhật ký `swapping` cho `recover_interrupted()` của lần chạy sau. Bộ
  kiểm thử giả lập mất điện đúng bằng cách này: lớp `_PowerCut` kế thừa `BaseException` để lọt qua `except Exception`.
- Dòng 272: sự có mặt của `journal.json` phân biệt lỗi lúc giải nén (chưa đụng tệp nào, không có gì để trả) với lỗi
  lúc đổi chỗ.
- Khối `finally` (dòng 277–279) chạy cả khi `_undo()` thất bại: phần giải nén dở luôn được dọn, lần thử luôn được đếm.
- Kiểm thử liên quan: `test_locked_file_rolls_back_and_counts_attempt` (một tệp bị khóa → tệp cũ về chỗ,
  `attempts == 1`), `test_gives_up_after_max_attempts` (ba lần lỗi → phiên bản vào `bad_versions.json`),
  `test_self_test_fail_restores_old_version_and_marks_bad`, `test_self_test_not_run_when_manifest_does_not_ask`.

### Dòng 287–306 — `apply_staged()` (phần 3): chốt, mở lại, tự quay về bản cũ

```python
    _finalize(ctx)                                       # ◄ chốt: backup/ đổi tên thành previous/, dọn new/ và trash/
    staging.clear_staged(ctx)                            # ◄ xóa gói zip, bản sao bản kê khai, chữ ký và staged.json
    logger.info("Đã cập nhật %s -> %s", from_version, manifest.version)

    if relaunch_args is None:                            # ◄ cài lúc phần mềm thoát (không --relaunch): xong việc
        return "applied"
    if launch_and_watch(ctx, relaunch_args, health_seconds):     # ◄ mở bản mới, theo dõi health_seconds giây (mặc định 20)
        return "applied"

    # Bản mới không khởi động được: quay lại bản cũ, không tải lại bản này nữa
    staging.mark_bad(ctx, manifest.version)              # ◄ ghi vào bad_versions.json TRƯỚC khi quay lại
    try:
        rollback(ctx)                                    # ◄ trả các tệp cũ từ .updates/previous
    except UpdateError:
        # ◄ không quay lại được: máy vẫn ở bản mới đang lỗi, chỉ còn cách ghi log mức nặng nhất
        logger.critical("Không quay về được bản cũ sau khi bản mới lỗi", exc_info=True)
    try:
        launch_app(ctx, relaunch_args)                   # ◄ mở lại phần mềm (bản cũ nếu rollback thành công)
    except OSError:
        logger.exception("Không mở lại được phiên bản cũ")
    return "rolled_back"                                 # ◄ cli đổi thành mã thoát 5
```

`_finalize()` rồi mới `clear_staged()`: nếu bị tắt giữa hai dòng này, gói chờ còn sót lại nhưng vô hại. Phần mềm
chính thấy nó không mới hơn bản đang chạy nên không giao việc cài; lượt `stage` sau (hoặc dòng 259, nếu `apply`
được gọi lại) sẽ xóa nó. Không có điểm dừng nào ở đây dẫn tới cài lặp.

Từ dòng 291 trở đi chỉ dành cho lượt cài có yêu cầu mở lại (`--relaunch`, hoặc lệnh `update`):

| Diễn biến | Việc làm | Trả về |
|---|---|---|
| Không yêu cầu mở lại | Dừng ở dòng 292 | `"applied"` |
| Mở bản mới; nó sống qua 20 giây, hoặc tự đóng với mã 0 | Không làm gì thêm | `"applied"` |
| Không mở được, hoặc thoát với mã lỗi trong 20 giây | Đánh dấu phiên bản lỗi → `rollback()` → mở lại phần mềm | `"rolled_back"` |

Lúc tới dòng 297, bản mới ĐÃ được chốt (`backup` đã thành `previous`) và gói chờ đã xóa. Vì vậy đường lui không còn
là `_undo(backup)` mà là `rollback()`, dùng bản sao trong `.updates/previous`.

Điểm yếu cần biết: nếu trước đó `_finalize()` không giữ được `previous/` (nhánh `except OSError` của nó), thì
`rollback()` ném `UpdateError`, dòng 301 chỉ ghi log mức `CRITICAL`, và dòng 303 mở lại chính bản mới đang lỗi. Hàm
vẫn trả `"rolled_back"` (mã thoát 5) dù thực tế chưa quay về được. Phiên bản đó đã nằm trong `bad_versions.json`
nên không bị tải lại, nhưng máy vẫn chạy nó cho tới khi có bản cao hơn.

### Dòng 309–322 — `_discard_broken_version()`: bỏ bản mới không qua chạy thử

```python
def _discard_broken_version(ctx: Context, version: str, from_version: str) -> None:
    """
    Bản mới không qua chạy thử: khôi phục bản cũ theo nhật ký, bỏ gói và KHÔNG thử lại phiên bản
    này (bản build hỏng thì thử bao nhiêu lần cũng hỏng). Người phát hành cần ra bản mới hơn.
    """
    logger.error("Bản %s hỏng, khôi phục bản %s", version, from_version)
    try:
        _undo(ctx, ctx.backup_dir)                       # ◄ backup/ còn nguyên: trả tệp cũ, xóa tệp bản mới thêm
    except UpdateError:
        # Nhật ký vẫn còn -> lần chạy sau recover_interrupted() sẽ thử khôi phục tiếp
        logger.critical("Khôi phục chưa xong, sẽ thử lại ở lần chạy sau", exc_info=True)
    remove_tree(ctx.new_dir)                             # ◄ dọn .updates/new
    staging.mark_bad(ctx, version)                       # ◄ ghi vào bad_versions.json: không tải, không cài lại phiên bản này
    staging.clear_staged(ctx)                            # ◄ xóa gói zip + staged.json: phần mềm chính không còn thấy gói chờ
```

Hàm chỉ được gọi từ dòng 284, khi tệp mới đã vào chỗ nhưng chưa chốt. Bốn việc theo thứ tự: trả tệp cũ, dọn phần
giải nén, đánh dấu phiên bản lỗi, xóa gói chờ. Khác với nhánh lỗi lúc đổi chỗ, ở đây không có "thử lại lần sau":
bản build đã chứng tỏ không chạy được trên máy này. Lượt `stage` kế tiếp thấy phiên bản đó trong
`bad_versions.json` và bỏ qua (kiểm thử `test_self_test_fail_restores_old_version_and_marks_bad` kiểm đúng điều
này: `stage()` trả `None`).

**Chú thích gốc ở dòng 318 không khớp với mã hiện tại.** Ở thời điểm này nhật ký trong `backup/` đang mang trạng
thái `done` (do `_swap()` ghi khi đổi chỗ xong), và `_undo()` không sửa trạng thái đó. Nếu `_undo()` chỉ trả được
một phần (còn tệp bị khóa) thì nhật ký `done` nằm lại. Ở lần chạy sau, `recover_interrupted()` thấy `done` sẽ gọi
`_finalize()`, tức CHỐT trạng thái đang có, chứ không "thử khôi phục tiếp". Kết quả là một thư mục cài đặt lẫn lộn:
tệp nào đã trả được thì là bản cũ, tệp nào chưa trả được thì vẫn là bản mới, còn các bản cất chưa dùng tới bị
chuyển sang `previous/`. Nguyên nhân chung với hệ quả "`done` chưa phải là đã chạy thử đạt" ở phần
`recover_interrupted()`: nhật ký chỉ có hai trạng thái, không có trạng thái riêng cho "đang chạy thử" hay "đang
trả lại". Nếu gặp, lệnh `Updater.exe rollback` trả nốt được các tệp còn lại, vì nó chạy lại `_undo()` trên chính
`previous/` vừa tạo và `_undo()` vốn chạy lại bao nhiêu lần cũng được.

### Dòng 325–329 — `rollback()`: quay về phiên bản liền trước

```python
def rollback(ctx: Context) -> None:
    """Quay về phiên bản liền trước (dùng bản sao trong `.updates/previous`)."""
    if not (ctx.previous_dir / JOURNAL).exists():        # ◄ không có nhật ký trong previous/ = không có gì để quay lại
        raise UpdateError("Không có bản sao phiên bản trước để quay lại")
    _undo(ctx, ctx.previous_dir)                         # ◄ cùng một hàm _undo(), chỉ khác nguồn: previous/ thay cho backup/
```

Chỉ năm dòng, vì mọi việc khó đã nằm trong `_undo()`. `.updates/previous` là bản sao do `_finalize()` để lại sau
lần cập nhật THÀNH CÔNG gần nhất: `journal.json` (hai danh sách `replaced` / `added`) và thư mục `files/` chứa các
tệp của phiên bản trước.

- Chỉ lùi được MỘT đời. `_undo()` xóa `previous/` khi trả xong, nên gọi lần thứ hai sẽ gặp
  `UpdateError("Không có bản sao phiên bản trước để quay lại")`.
- Hàm không tự đánh dấu phiên bản lỗi và không mở lại phần mềm. Hai việc đó do bên gọi làm: `apply_staged()` (dòng
  297 và 303) và `cli._cmd_rollback()`.
- Máy vừa cài bằng `Setup.exe` không có `previous/` (trình cài cố ý xóa đi), nên không quay lại được.
- `data/update_information.json` cũng là một tệp trong danh sách `replaced`, nên sau khi quay lại, số phiên bản
  trên đĩa tự trở về số cũ. Kiểm thử `test_rollback_restores_previous_version` kiểm cả điều này.

**Tóm tắt luồng chạy**
- `cli._cmd_apply()` (đang giữ khóa, phần mềm đã tắt hẳn) gọi `apply_staged(ctx, relaunch_args=..., health_seconds=...)`.
- `recover_interrupted()` xử lý lượt dở → `staging.load_verified_staged()` kiểm lại chữ ký + mã băm → so phiên bản.
- `extract_package()` giải nén vào `.updates/new` → `_swap()` ghi nhật ký `swapping`, đổi chỗ từng tệp, ghi `done`.
- Lỗi ở hai bước trên: `_undo()` trả tệp cũ, `staging.record_attempt()` đếm một lần, ném `UpdateError`.
- `run_self_test()` (nếu bản kê khai bật `self_test`); hỏng thì `_discard_broken_version()` rồi ném `UpdateError`.
- `_finalize()` (`backup` thành `previous`) → `staging.clear_staged()` → trả `"applied"`.
- Có yêu cầu mở lại: `launch_and_watch()`; bản mới chết sớm thì `staging.mark_bad()` → `rollback()` →
  `launch_app()` → trả `"rolled_back"`.
- Ngoài luồng chính: `recover_interrupted()` còn được gọi ở đầu lệnh `stage`, lệnh `rollback` và trình cài lần đầu;
  `rollback()` được gọi từ `cli._cmd_rollback()`.

**Lưu ý khi sửa tệp này**
- **Không thêm lệnh `import` vào thân hàm, và không dùng lần đầu một module mới ở đoạn chạy sau `_swap()`.** Bản
  đóng gói một tệp cất các module Python ngay trong tệp exe; mỗi lần cần một module CHƯA từng được nạp, PyInstaller
  mở lại tệp exe theo đường dẫn lúc khởi động (xem `PyInstaller/loader/pyimod01_archive.py`: nó cố ý không giữ tệp
  mở, để exe đổi tên được). Sau `_swap()`, đường dẫn đó đã là `Updater.exe` MỚI (gói mặc định mang theo nó) với bố
  cục khác, nên lệnh nạp muộn sẽ hỏng đúng lúc đang thay tệp. Hiện mọi lệnh `import` của tệp này đều nằm ở đầu tệp;
  hãy giữ nguyên như vậy.
- **Nhật ký chỉ có hai trạng thái.** `swapping` nghĩa là "trả về bản cũ", `done` nghĩa là "giữ bản mới". Thêm bước
  nào giữa `_swap()` và `_finalize()` cũng phải tự hỏi: bị tắt ngang ở đây thì lần chạy sau thấy `done` và sẽ chốt.
  Muốn vá hai kẽ hở đã nêu (bị tắt lúc đang chạy thử, trả lại dở dang sau khi chạy thử hỏng) thì thêm một trạng
  thái mới và sửa `recover_interrupted()` cùng lúc.
- **Mã thoát và tên exe của phần mềm chính là một "giao kèo".** `launch_and_watch()` coi mọi mã khác 0 trong 20
  giây đầu là bản build hỏng; `run_self_test()` coi mã khác 0 là thiếu thứ gì đó. Đổi mã thoát trong `src/main.py`,
  hoặc đổi chuỗi `SELF_TEST_FLAG` chỉ ở một phía, là làm sai cả hai cơ chế. Ngoài ra `ctx.config` được đọc một lần
  lúc Updater khởi động, nên `ctx.exe_path` luôn là tên exe của bản CŨ: một bản cập nhật đổi `exe_name` sẽ bị chạy
  thử và mở lại bằng tên cũ.
- **`Updater.exe` mới không được chạy thử.** Gói mang theo cả `Updater.exe`, nhưng phép thử chỉ chạy tệp exe của
  phần mềm chính. Một bản Updater hỏng (ví dụ đóng gói thiếu module) sẽ không tự tải được bản sửa, phải cài lại
  bằng `Setup.exe`. Sau khi sửa mã trong `updater/`, hãy tự chạy thử một vòng `stage` → `apply` trước khi phát hành.
