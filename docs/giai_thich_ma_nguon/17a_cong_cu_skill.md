# Công cụ của skill Claude (.claude/skills/python-windows-app-template/scripts)

Bốn script này không thuộc phần mềm chạy trên máy người dùng. Chúng là công cụ dòng lệnh đi kèm skill `python-windows-app-template`, để Claude (hoặc chính bạn) làm những việc lặp lại bằng máy thay vì đọc cả dự án: dựng app mới, kiểm tra trước khi báo xong, soát script SQL mới và xem mẫu đã đổi gì. Cả bốn chỉ dùng thư viện chuẩn của Python, nên bản thân script chạy được khi chưa cài `requirements.txt` (riêng các bộ test mà `run_checks.py` gọi thì vẫn cần thư viện của dự án).

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`new_app.py`](../../.claude/skills/python-windows-app-template/scripts/new_app.py) | 360 | Tạo dự án app mới từ dự án mẫu: lấy mã, bỏ bí mật, đổi tên |
| [`run_checks.py`](../../.claude/skills/python-windows-app-template/scripts/run_checks.py) | 198 | Chạy mọi bước kiểm tra và in bảng tổng kết trước khi báo "xong" |
| [`check_sql_conflicts.py`](../../.claude/skills/python-windows-app-template/scripts/check_sql_conflicts.py) | 371 | Soát script SQL mới có đụng đối tượng, mã lỗi đã có, hay sửa/xóa đối tượng của mẫu không |
| [`template_changes.py`](../../.claude/skills/python-windows-app-template/scripts/template_changes.py) | 107 | Liệt kê thay đổi của mẫu kể từ một commit |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-26. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

Quy ước đọc: trong các khối mã, phần sau dấu `◄` là lời giải thích của tài liệu, không có trong tệp nguồn.

**Script nào dùng lúc nào**

| Tình huống | Bạn gõ cho Claude (ví dụ) | Script được chạy |
|---|---|---|
| Tạo app mới | "Tạo app Quản lý kho theo mẫu, tên hệ thống QLKho" | `new_app.py` |
| Vừa sửa mã, sắp báo xong hoặc sắp commit | "Chạy run_checks và sửa lỗi nếu có" | `run_checks.py` (tự gọi `check_sql_conflicts.py` khi dự án có thư mục migration) |
| Thêm bảng hoặc procedure cho nghiệp vụ mới | "Thêm nghiệp vụ nhập kho" | `check_sql_conflicts.py`, rồi `check_sql_conflicts.py --live-check` trước khi chạy lên CSDL thật |
| App cũ muốn lấy mã mới của mẫu | "Cập nhật app theo mẫu mới (xem TEMPLATE_VERSION.txt)" | `template_changes.py --since <commit của app>`, cuối cùng là `run_checks.py` |
| Mẫu vừa đổi, cần sửa skill cho khớp | "Cập nhật skill template theo các commit mới" | `template_changes.py --since <commit ghi trong SKILL.md>`; nếu có SQL mới thì thêm `check_sql_conflicts.py --dump-baseline` |

Quy trình đầy đủ nằm trong `.claude/skills/python-windows-app-template/SKILL.md` và `docs/HUONG_DAN_CLAUDE.md`. App tạo bằng `new_app.py` mang theo cả thư mục `.claude`, nên trong thư mục app cũng có sẵn bốn script này.

---

## `.claude/skills/python-windows-app-template/scripts/new_app.py`

**Vai trò.** Script dựng một dự án mới từ dự án mẫu: lấy mã nguồn, bỏ những thứ không được mang theo (lịch sử git, môi trường ảo, khóa, cấu hình của máy), đổi tên app rồi in danh sách việc phải làm tay. Không tệp Python nào gọi nó; Claude chạy nó ở bước 2 của "Quy trình tạo app mới" trong `SKILL.md`, hoặc bạn tự gõ trong terminal. Nó cần lệnh `git` và Python 3.9 trở lên.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import | 1–31 | Cách dùng, các bước, thư viện |
| Hằng số | 33–62 | Nguồn mẫu, danh sách bỏ qua, danh sách bí mật, thư mục không đổi tên, các trang demo |
| `run()` | 65–68 | Chạy một lệnh ngoài và lấy kết quả (đọc theo UTF-8) |
| `fetch_template()` | 71–92 | Lấy mẫu từ GitHub hoặc từ thư mục trên máy |
| `copy_tree()`, `remove_secrets()` | 95–115 | Chép sang thư mục mới, xóa tệp bí mật |
| `remove_template_docs()` | 118–133 | Bỏ tài liệu chỉ đúng với mẫu |
| `sub_file()`, `py_str()` | 136–145 | Hai hàm phụ để thay chữ trong tệp |
| `rename_app()` | 148–229 | Đổi tên app, CSDL (cả trong `docs/database`), exe; làm trống khóa và nơi phát hành |
| `hide_nav()` | 232–263 | Bỏ trang demo khỏi thanh điều hướng |
| `write_readme()` | 266–284 | Viết README ngắn cho app mới |
| `_utf8_console()` | 288–295 | In được tiếng Việt ra console |
| `main()` | 297–356 | Đọc tham số, chạy lần lượt các bước, báo lỗi của git |

### Dòng 1–21 — Docstring: cách dùng và năm việc script làm

```python
# ◄ Dòng "shebang": trên Linux/macOS cho phép chạy thẳng tệp bằng python3; Windows coi là chú thích thường.
#!/usr/bin/env python3
# ◄ Docstring dành cho người đọc: ba ví dụ lệnh và năm bước tương ứng với các hàm bên dưới.
"""
Tạo dự án app mới từ dự án mẫu Template-Windows-App-Python mà KHÔNG cần đọc nội dung mẫu.

Ví dụ:
    python new_app.py --name QLKho --title "Quản lý kho" --db QLKhoDB --out ./QLKho
    python new_app.py --name QLKho --title "Quản lý kho" --out ./QLKho --source "D:/8. Project/Template-Windows-App-Python"
    python new_app.py ... --hide-nav database,chat      # bỏ các trang demo khỏi thanh điều hướng

Việc script làm:
  1. Lấy mẫu: git clone --depth 1 từ GitHub (mặc định) hoặc từ thư mục --source. Thư mục --source là
     repo git thì cũng `git clone` (chỉ lấy tệp ĐÃ COMMIT -> không bao giờ chép nhầm khóa ký, .env,
     cấu hình CSDL nhúng... đang nằm trên máy); không phải repo git thì sao chép rồi xóa các tệp bí mật.
  2. Bỏ .git, __pycache__, .venv*, .env, ảnh minh họa README (assets/github), README dài của mẫu và tài
     liệu chỉ đúng với chính dự án mẫu (docs/giai_thich_ma_nguon, báo cáo rà soát); liên kết tới các tài liệu
     đó trong docs/*.md được đổi thành liên kết tới kho mẫu trên GitHub. Giữ tất cả bằng --keep-readme.
  3. Đổi tên app trong utils/constants.py, tên CSDL mặc định (cả trong các script docs/database/*.sql), tên exe,
     update_information.json (app_name, exe_name, phiên bản 0.0.1, XÓA public_key của mẫu: app mới phải tự tạo
     khóa ký riêng).
  4. (Tùy chọn) bỏ các trang demo khỏi build_nav_items() – mã nguồn của trang vẫn giữ nguyên.
  5. Ghi TEMPLATE_VERSION.txt (commit của mẫu), git init (trừ khi --no-git-init).
```

Điểm đáng nhớ nhất là bước 1. Khi `--source` là kho git, script dùng `git clone` nên chỉ lấy tệp **đã commit**. Khóa ký, `.env`, cấu hình CSDL nhúng nằm trong `.gitignore`, chưa bao giờ được commit, nên không thể lọt sang app mới.

### Dòng 22–31 — Đóng docstring và import

```python
# ◄ Hết docstring; từ đây là mã chạy thật.
"""
import argparse    # ◄ đọc các tham số --name, --title... từ dòng lệnh
import json    # ◄ đọc/ghi các tệp cấu hình .json và tạo chuỗi có dấu nháy an toàn
import os    # ◄ chỉ dùng để hỏi "nguồn này có phải thư mục không"
import re    # ◄ biểu thức chính quy: tìm và thay chữ theo mẫu
import shutil    # ◄ chép cả cây thư mục, xóa cả cây thư mục
import subprocess    # ◄ chạy lệnh git như một tiến trình con
import sys    # ◄ luồng in ra màn hình và mã thoát của script
import tempfile    # ◄ thư mục tạm để clone, tự xóa khi xong
from pathlib import Path    # ◄ đường dẫn hướng đối tượng, nối bằng toán tử `/`
```

### Dòng 33–54 — Nguồn mẫu, danh sách bỏ qua và danh sách bí mật

```python
DEFAULT_SOURCE = "https://github.com/NguyenDucQuan12/Template-Windows-App-Python.git"    # ◄ nguồn mặc định khi không truyền --source
# ◄ Tên tệp/thư mục bị bỏ qua ở MỌI cấp khi chép: lịch sử git, môi trường ảo, bản dựng, thiết lập riêng của máy.
IGNORE_NAMES = {".git", "__pycache__", ".venv", ".venv_source", ".env", ".vscode", "output", "build", "dist",
                "settings.local.json", "CLAUDE.local.md", "_claude_skill_setup"}
# Tệp/thư mục bí mật hoặc theo máy, có thể nằm trong thư mục mẫu trên máy (bị .gitignore nhưng vẫn ở đó).
# Chỉ cần khi --source là thư mục KHÔNG phải repo git (repo git thì clone, không chép các tệp này).
# ◄ Đường dẫn cụ thể (tính từ gốc app mới) sẽ bị xóa sau khi chép: khóa ký, bản phát hành, cấu hình CSDL/email...
SECRET_PATHS = ("update_app/keys", "update_app/build", "update_app/dist", "update_app/releases",
                "update_app/.pytest_cache", "update_server/logs", "src/core/_embedded_db.py",
                "src/core/_embedded_secrets.py", "data/database.json",
                "data/email.json", "data/scheduled_tasks.json", "data/backup/scheduler.json",
                "app_config.json", "src/config/login_information.json",
                "assets/config/google_client_secret.json", "assets/config/facebook_app_secret.json")
# ◄ Bí mật nhận ra theo kiểu tên, ở mọi cấp thư mục (`**`): tệp cấp cấu hình CSDL, tệp cấp khóa bí mật, bản phát hành, khóa/chứng chỉ, bản sao lưu CSDL.
SECRET_GLOBS = ("**/db_provision*.json", "**/secrets_provision*.json", "**/secrets.json",
                "update_server/releases/*/**/*", "**/*.pem", "**/*.key", "**/*.pfx", "**/*.bak")
# Không đổi tên trong các thư mục này (skill + tài liệu Claude giữ nguyên để còn đối chiếu với mẫu)
NO_RENAME_DIRS = {".claude", "docs"}    # ◄ thư mục có một trong các tên này thì rename_app() không đụng tới, trừ ngoại lệ ngay dưới
# Ngoại lệ của dòng trên: script tạo CSDL phải mang tên CSDL của app mới (chỉ đổi tên CSDL, không đổi gì khác)
DB_DOCS_DIR = ("docs", "database")    # ◄ viết dạng tuple để so thẳng với hai phần đầu của đường dẫn
# Tài liệu (trong docs/) chỉ đúng với chính dự án mẫu: giải thích từng dòng mã CỦA MẪU (app mới đổi tên và sửa
# mã ngay nên sẽ lệch), báo cáo rà soát của mẫu. App mới không mang theo, chỉ giữ liên kết tới bản trên GitHub.
TEMPLATE_ONLY_DOCS = ("giai_thich_ma_nguon", "BAO_CAO_RA_SOAT_LOI_VAN_HANH.md")    # ◄ tài liệu của riêng mẫu, app mới không mang theo
TEMPLATE_DOCS_URL = DEFAULT_SOURCE.removesuffix(".git") + "/blob/main/docs/"    # ◄ đổi địa chỉ kho ".../X.git" thành địa chỉ trang xem tài liệu trên GitHub
TEXT_SUFFIXES = {".py", ".json", ".md", ".txt", ".example", ".sql", ".cfg", ".ini"}    # ◄ chỉ các loại tệp chữ này mới được mở ra để thay tên
```

`str.removesuffix()` ở dòng 53 chỉ có từ Python 3.9; đây là lý do `SKILL.md` ghi "Python 3.9+".

`NO_RENAME_DIRS` giữ nguyên skill và tài liệu, còn `DB_DOCS_DIR` là ngoại lệ duy nhất: các tệp trong `docs/database` vẫn được đổi tên CSDL, vì chúng tạo ra chính CSDL mà app mới sẽ nối tới. Xem `rename_app()` phần 2.

### Dòng 56–62 — `NAV_DEMOS`: các trang demo có thể ẩn

```python
# Trang demo có thể bỏ khỏi thanh điều hướng: khóa -> (tên hằng NAV, dòng import của lớp trang)
# ◄ Từ điển: khóa gõ ở --hide-nav -> (tên hằng trong constants.py, dòng import phải xóa khỏi navigation.py).
NAV_DEMOS = {
    "database": ("DATABASE_NAV", "from gui.database_window import DatabasePage\n"),    # ◄ trang Cơ sở dữ liệu / sao lưu
    "chat": ("CHAT_NAV", None),    # ◄ None: trang Trò chuyện được import trễ trong _load_chat_page(), không có dòng import ở đầu tệp
    "schedule": ("SCHEDULE_NAV", "from gui.schedule_window import SchedulePage\n"),    # ◄ trang Lập lịch
    "home": ("HOME_NAV", "from gui.home_window import HomePage\n"),    # ◄ Trang chủ
}
```

Chữ trong cột import phải giống **từng ký tự** với dòng tương ứng trong `src/gui/navigation.py`, kể cả ký tự xuống dòng `\n`, vì `hide_nav()` xóa bằng phép thay chuỗi thường. Đổi cách import trong `navigation.py` thì phải sửa ở đây.

### Dòng 65–68 — `run()`: chạy lệnh ngoài

```python
def run(cmd, cwd=None):    # ◄ cmd là danh sách từng phần của lệnh; cwd là thư mục đứng khi chạy
    # git in UTF-8: giải mã theo bảng mã mặc định của Windows (cp1252) sẽ hỏng khi lời báo có đường dẫn có dấu
    # ◄ check=True: lệnh thất bại thì ném CalledProcessError. capture_output giữ kết quả lại thay vì in ra. strip() bỏ dấu xuống dòng cuối.
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout.strip()    # ◄ errors="replace": byte không đọc được thành dấu "�", không làm hỏng cả lời báo
```

Truyền lệnh dưới dạng danh sách (`["git", "clone", ...]`) thay vì một chuỗi giúp đường dẫn có dấu cách như `D:/8. Project/...` không bị cắt đôi.

`capture_output=True` giữ luôn cả thông báo lỗi của git, không in ra màn hình. Thông báo đó nằm trong thuộc tính `stderr` của lỗi `CalledProcessError`; `main()` phần 2 bắt lỗi và in nó ra, nên bạn biết vì sao `git clone` thất bại.

`encoding="utf-8"` cần có vì git viết lời báo theo UTF-8, còn `text=True` một mình thì Python đọc theo bảng mã mặc định của Windows (cp1252). Với lời báo chứa đường dẫn tiếng Việt có dấu, bước đọc đó hỏng: màn hình hiện một traceback `UnicodeDecodeError` và lời báo của git bị mất. `template_changes.py` gọi git theo đúng cách này.

### Dòng 71–92 — `fetch_template()`: lấy mẫu về thư mục tạm

```python
def fetch_template(source: str, ref: str, workdir: Path) -> tuple[Path, str]:    # ◄ trả về một cặp: thư mục chứa mẫu và mã commit của nó
    """Trả về (thư mục mẫu, commit). Không đọc nội dung tệp."""
    dest = workdir / "template"    # ◄ nơi clone vào, nằm trong thư mục tạm
    if os.path.isdir(source):    # ◄ --source là thư mục trên máy, không phải địa chỉ mạng
        src = Path(source)
        try:
            commit = run(["git", "rev-parse", "HEAD"], cwd=src)    # ◄ hỏi mã commit hiện tại; đồng thời là phép thử "đây có phải kho git không"
        except (subprocess.CalledProcessError, FileNotFoundError):    # ◄ git báo lỗi (không phải kho) hoặc máy chưa cài git
            return src, "(không xác định - thư mục không phải git)"    # ◄ dùng thẳng thư mục đó; copy_tree() sẽ lo xóa bí mật
        # Repo git trên máy: clone để chỉ lấy tệp đã commit (thay đổi chưa commit KHÔNG được lấy)
        # ◄ "status --porcelain" in mỗi thay đổi chưa commit một dòng; chuỗi rỗng nghĩa là sạch.
        if run(["git", "status", "--porcelain"], cwd=src):
            # ◄ chỉ nhắc, không dừng: phần chưa commit sẽ KHÔNG có trong app mới
            print("Lưu ý: thư mục mẫu có thay đổi chưa commit - app mới chỉ lấy phần đã commit.")
        cmd = ["git", "clone", "-q", "--no-hardlinks"]    # ◄ --no-hardlinks: chép tệp thật, không dùng chung tệp với kho mẫu trên máy
        if ref:    # ◄ người dùng yêu cầu một nhánh hoặc tag cụ thể
            cmd += ["--branch", ref]
        run(cmd + [str(src.resolve()), str(dest)])    # ◄ resolve(): đổi sang đường dẫn tuyệt đối để clone đúng dù đang đứng ở đâu
        return dest, run(["git", "rev-parse", "HEAD"], cwd=dest)    # ◄ mã commit của bản vừa clone (có thể khác commit ở nguồn khi dùng --ref)
    cmd = ["git", "clone", "-q", "--depth", "1"]    # ◄ nguồn là URL: --depth 1 chỉ tải phiên bản mới nhất, không tải lịch sử
    if ref:
        cmd += ["--branch", ref]
    run(cmd + [source, str(dest)])    # ◄ clone từ mạng; cần có Internet và quyền truy cập kho
    return dest, run(["git", "rev-parse", "HEAD"], cwd=dest)    # ◄ trả thư mục clone và commit để ghi vào TEMPLATE_VERSION.txt
```

Ba trường hợp nguồn:

| `--source` | Cách lấy | Có lấy phần chưa commit? |
|---|---|---|
| (bỏ trống) hoặc URL | `git clone --depth 1` | Không |
| Thư mục là kho git | `git clone` trên máy | Không, có in lời nhắc |
| Thư mục thường | Chép trực tiếp | Có, chép mọi thứ rồi xóa theo danh sách bí mật |

`--ref` nhận tên nhánh hoặc tag, không nhận mã commit, vì `git clone --branch` chỉ hiểu hai loại đó. Với thư mục không phải git, `--ref` bị bỏ qua.

### Dòng 95–115 — `copy_tree()` và `remove_secrets()`: chép và dọn bí mật

```python
def copy_tree(src: Path, out: Path) -> None:    # ◄ chép mẫu (src) thành dự án mới (out)
    def ignore(_dir, names):    # ◄ hàm được copytree gọi ở từng thư mục; names là tên các mục trong thư mục đó
        return [n for n in names if n in IGNORE_NAMES or n.startswith(".venv") or    # ◄ trả về danh sách tên KHÔNG chép: tên trong danh sách bỏ qua, mọi .venv...
                (n.startswith(".env") and n != ".env.example")]    # ◄ ...và mọi .env (.env.local, .env.test) trừ tệp ví dụ .env.example
    shutil.copytree(src, out, ignore=ignore)    # ◄ chép cả cây; out phải chưa tồn tại, copytree tự tạo
    remove_secrets(out)    # ◄ lớp bảo vệ thứ hai, chạy cho mọi loại nguồn


def remove_secrets(out: Path) -> None:
    """Xóa tệp bí mật/theo máy lỡ được chép theo (khóa ký phát hành, cấu hình CSDL nhúng...)."""
    for rel in SECRET_PATHS:    # ◄ các đường dẫn bí mật cụ thể
        target = out / rel    # ◄ ghép thành đường dẫn thật trong app mới
        if target.is_dir():    # ◄ mục là thư mục (ví dụ update_app/keys)
            shutil.rmtree(target, ignore_errors=True)    # ◄ xóa cả thư mục; lỗi khi xóa thì bỏ qua
        elif target.exists():    # ◄ mục là tệp và có mặt
            target.unlink()    # ◄ xóa tệp
    for pattern in SECRET_GLOBS:    # ◄ các kiểu tên bí mật
        for target in out.glob(pattern):    # ◄ glob: tìm mọi tệp khớp kiểu tên trong app mới
            # Xét đường dẫn TRONG dự án: thư mục cha của dự án mang tên gì cũng không được ảnh hưởng
            if target.is_file() and ".claude" not in target.relative_to(out).parts:    # ◄ bỏ qua thư mục, và không đụng tới tệp của skill trong .claude của app mới
                target.unlink()    # ◄ xóa tệp khớp
```

Với nguồn là kho git, `remove_secrets()` thường không tìm thấy gì để xóa. Nó chỉ thật sự cần khi nguồn là thư mục thường (ví dụ bản giải nén từ zip của một máy lập trình).

Dòng 112 xét đường dẫn **tính từ gốc app mới** (`relative_to(out)`). Nhờ vậy, app mới được tạo bên trong một thư mục cha tên `.claude` (ví dụ git worktree ở `.claude/worktrees/...`) vẫn được dọn đủ. Nếu xét đường dẫn tuyệt đối, mọi tệp ở đó đều có `.claude` trong đường dẫn và các tệp khớp `SECRET_GLOBS` sẽ không bị xóa.

Danh sách này phải được cập nhật cùng `.gitignore`. Nó gồm cả ba loại tệp của kho khóa bí mật: `src/core/_embedded_secrets.py` (bản nhúng vào exe), `secrets_provision*.json` và `secrets.json`. Việc xóa thư mục dùng `ignore_errors=True`, nên một thư mục đang bị chương trình khác giữ có thể còn sót mà không có thông báo.

### Dòng 118–133 — `remove_template_docs()`: bỏ tài liệu của riêng mẫu

```python
def remove_template_docs(out: Path) -> None:
    """Bỏ tài liệu chỉ đúng với dự án mẫu; liên kết tới chúng trong docs/*.md trỏ sang kho mẫu trên GitHub."""
    docs = out / "docs"    # ◄ thư mục docs của app mới
    for rel in TEMPLATE_ONLY_DOCS:    # ◄ thư mục giai_thich_ma_nguon và báo cáo rà soát
        target = docs / rel
        if target.is_dir():    # ◄ thư mục thì xóa cả cây
            shutil.rmtree(target, ignore_errors=True)
        elif target.exists():    # ◄ tệp thì xóa tệp
            target.unlink()
    for path in docs.glob("*.md"):    # ◄ chỉ các tệp .md nằm ngay trong docs/, không vào thư mục con
        text = path.read_text(encoding="utf-8")
        new = text    # ◄ bản sẽ được sửa, giữ bản gốc để so
        for rel in TEMPLATE_ONLY_DOCS:
            new = new.replace(f"]({rel}", f"]({TEMPLATE_DOCS_URL}{rel}")    # ◄ trong Markdown, liên kết có dạng [chữ](địa_chỉ); "](" + tên là chỗ địa chỉ bắt đầu
        if new != text:    # ◄ chỉ ghi lại tệp có thay đổi
            path.write_text(new, encoding="utf-8")
```

Ví dụ: `[12d](giai_thich_ma_nguon/12d_khoa_bi_mat.md)` trở thành liên kết tới `https://github.com/.../blob/main/docs/giai_thich_ma_nguon/12d_khoa_bi_mat.md`. Nhờ vậy tài liệu còn lại của app mới không có liên kết chết. Chính tài liệu bạn đang đọc cũng nằm trong nhóm bị bỏ, vì app mới sửa mã ngay nên số dòng sẽ lệch.

### Dòng 136–145 — `sub_file()` và `py_str()`: thay chữ trong tệp

```python
# ◄ Dấu `*` đứng riêng: count và flags bắt buộc phải gọi kèm tên. Hàm trả về số chỗ đã thay.
def sub_file(path: Path, pattern: str, repl: str, *, count: int = 0, flags: int = 0) -> int:
    text = path.read_text(encoding="utf-8")    # ◄ đọc cả tệp vào bộ nhớ
    new, n = re.subn(pattern, repl, text, count=count, flags=flags)    # ◄ subn trả về (chữ mới, số lần thay); count=0 nghĩa là thay tất cả
    if n:    # ◄ có thay thì mới ghi lại tệp
        path.write_text(new, encoding="utf-8")
    return n    # ◄ 0 báo cho nơi gọi biết "không tìm thấy", để in lời nhắc sửa tay


def py_str(value: str) -> str:    # ◄ đổi một chuỗi thành cách viết chuỗi trong mã Python
    return json.dumps(value, ensure_ascii=False)    # ◄ json.dumps thêm dấu nháy kép và thoát ký tự đặc biệt; ensure_ascii=False giữ chữ có dấu
```

Nhờ `py_str()`, tên hiển thị có dấu nháy như `Kho "A"` được ghi thành `"Kho \"A\""` và `constants.py` vẫn đúng cú pháp.

### Dòng 148–161 — `rename_app()` phần 1: các hằng mang tên app

```python
def rename_app(out: Path, name: str, title: str, db: str) -> list[str]:    # ◄ trả về danh sách lời nhắc cho người dùng
    notes = []
    constants = out / "src" / "utils" / "constants.py"    # ◄ tệp chứa mọi tên của phần mềm
    # ◄ Hằng cần đổi -> vế phải mới, viết sẵn theo cú pháp Python.
    replacements = {
        "APP_NAME_SYSTEM": py_str(name),    # ◄ tên hệ thống, ví dụ "QLKho"
        "APP_TITLE": py_str(title),    # ◄ tên hiển thị trên cửa sổ
        "APP_FOLDER_LOG": py_str(f"{name}_logs"),    # ◄ thư mục nhật ký
        "APP_FOLDER_DATA": py_str(name),    # ◄ thư mục dữ liệu trong %APPDATA%; phải khác mẫu để hai app không dùng chung cấu hình
        "APP_MUTEX_NAME": 'r"Local\\' + name + '.SingleInstance"',    # ◄ tên mutex: khóa của Windows để app chỉ mở được một bản; phải khác mẫu
    }
    for key, value in replacements.items():
        # ◄ Tìm dòng "KEY = ..." (^ và $ là đầu/cuối DÒNG nhờ re.M). Phần thay là một hàm lambda, không phải chuỗi.
        if not sub_file(constants, rf"^{key}\s*=.*$", lambda _m, k=key, v=value: f"{k} = {v}",
                        count=1, flags=re.M):    # ◄ mỗi hằng chỉ thay lần gặp đầu tiên
            notes.append(f"Không tìm thấy {key} trong constants.py - cần sửa tay")    # ◄ mẫu đổi tên hằng thì script không dừng, chỉ nhắc
```

**Vì sao dùng lambda ở dòng 159.** Nếu truyền chuỗi, `re.subn` sẽ hiểu dấu `\` trong phần thay là ký hiệu đặc biệt. Tên mutex có dạng `r"Local\QLKho.SingleInstance"`, chứa `\Q`, nên truyền chuỗi sẽ gây lỗi. Hàm thì trả về sao ghi vậy. Hai tham số `k=key, v=value` chốt giá trị của vòng lặp ngay lúc tạo lambda.

Phép thay ở dòng 159 bỏ cả dòng cũ, nên chú thích đứng cuối dòng đó (nếu có) cũng mất.

### Dòng 163–190 — `rename_app()` phần 2: tên exe và tên CSDL trong mọi tệp

```python
    # Tên exe / tên chương trình trên SQL Server trước, rồi tới tên CSDL mặc định
    sql_docs_renamed = 0    # ◄ đếm số tệp trong docs/database đã đổi tên CSDL, để in lời nhắc
    for path in out.rglob("*"):    # ◄ rglob("*"): duyệt mọi tệp ở mọi cấp
        # ◄ Bỏ qua thư mục và tệp không phải chữ (ảnh...).
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        parts = path.relative_to(out).parts    # ◄ các phần của đường dẫn tính từ gốc app mới, ví dụ ("docs", "database", "01_table_users.sql")
        sql_docs = parts[:2] == DB_DOCS_DIR    # ◄ True khi tệp nằm trong docs/database
        # ◄ Ngoài docs/database: bỏ mọi README.md, và bỏ tệp nằm trong .claude hoặc docs (`&` giữa hai tập hợp = phần chung).
        if not sql_docs and (path.name == "README.md" or NO_RENAME_DIRS & set(parts)):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:    # ◄ tệp không phải UTF-8 thì để nguyên
            continue
        if sql_docs:    # ◄ script tạo CSDL và README cạnh chúng
            # Script tạo CSDL và README cạnh chúng: app mới nối tới CSDL `db`, nên script cũng phải tạo đúng tên đó
            new = text.replace("DucQuanApp", db)    # ◄ chỉ đổi tên CSDL, không đổi tên exe hay tên chương trình
            sql_docs_renamed += new != text    # ◄ phép so trả True/False; cộng vào số nguyên thì True tính là 1
        else:    # ◄ mọi tệp khác của app
            # ◄ Thứ tự quan trọng: thay các cụm cụ thể trước, "DucQuanApp" đứng một mình sau cùng.
            new = (text.replace("DucQuan.exe", f"{name}.exe")
                       .replace("DucQuanApp.Backup", f"{name}.Backup")    # ◄ tên chương trình mà SQL Server nhìn thấy khi sao lưu
                       .replace("DucQuanApp.Benchmark", f"{name}.Benchmark")    # ◄ tên chương trình của công cụ đo tải
                       .replace('prog="DucQuan"', f'prog="{name}"')    # ◄ tên hiện trong phần trợ giúp dòng lệnh
                       .replace("DucQuanApp", db))    # ◄ mọi "DucQuanApp" còn lại là tên CSDL mặc định
        if new != text:    # ◄ chỉ ghi lại khi có thay đổi
            path.write_text(new, encoding="utf-8")
    if sql_docs_renamed:    # ◄ mẫu không có docs/database thì không in lời nhắc này
        notes.append(f"docs/database: tên CSDL trong {sql_docs_renamed} tệp đã đổi thành {db} "
                     "(chạy các script này bằng SSMS để tạo CSDL)")
```

**Vì sao thay "DucQuanApp" sau cùng.** Nếu thay trước, `DucQuanApp.Backup` sẽ thành `QLKhoDB.Backup` (tên CSDL) thay vì `QLKho.Backup` (tên app).

**Vì sao `docs/database` được xử lý riêng.** Phần mềm của app mới nối tới CSDL có tên truyền ở `--db`. Các script SQL trong thư mục này tạo ra chính CSDL đó, nên phải mang cùng tên. Ví dụ với `--db QLKhoDB`, dòng `DECLARE @DatabaseName sysname = N'DucQuanApp'` của `00_create_database.sql` thành `N'QLKhoDB'`, và bạn chạy được bộ script bằng SSMS mà không phải sửa tay. Với mẫu hiện tại có 30 tệp được đổi (29 tệp `.sql` và `README.md`). Các tài liệu khác trong `docs` vẫn giữ nguyên tên của mẫu.

Các script SQL được lưu dạng UTF-8 có BOM (ký tự đánh dấu ở đầu tệp, giúp SSMS đọc đúng tiếng Việt). Bảng mã `utf-8` của Python đọc BOM như một ký tự thường rồi ghi lại y nguyên, nên tệp đổi tên xong vẫn còn BOM.

### Dòng 192–216 — `rename_app()` phần 3: cập nhật tự động và nơi phát hành

```python
    update = out / "data" / "update_information.json"    # ◄ cấu hình cập nhật tự động đi kèm phần mềm
    if update.exists():
        info = json.loads(update.read_text(encoding="utf-8"))    # ◄ đọc JSON thành từ điển
        block = info.get("Update_app", {})    # ◄ khối thông số cập nhật; block trỏ vào chính từ điển trong info
        block["app_name"] = name    # ◄ phải trùng tên app, vì nơi phát hành chia thư mục theo tên này
        block["current_version"] = "0.0.1"    # ◄ app mới bắt đầu lại từ phiên bản đầu
        block["exe_name"] = f"{name}.exe"
        # Khóa công khai của MẪU không được dùng cho app mới: ai giữ khóa bí mật của mẫu sẽ đẩy được
        # bản cập nhật xuống máy cài app mới. Tạo khóa riêng: update_app/tools/keygen.py
        block["public_key"] = ""    # ◄ để trống có chủ đích: app mới phải tự tạo cặp khóa ký
        # ◄ indent=4 để tệp dễ đọc, ensure_ascii=False giữ tiếng Việt
        update.write_text(json.dumps(info, ensure_ascii=False, indent=4), encoding="utf-8")
        # ◄ lời nhắc in ra ở cuối
        notes.append("data/update_information.json: sửa 'server' (nơi phát hành), rồi tạo khóa ký riêng "
                     "(chạy update_app/run_keygen.py) - xem docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md")

    # Nơi phát hành của mẫu là máy chủ thật của người khác: app mới phải tự điền, không phát hành nhầm vào đó.
    # Thông số phát hành nằm trong khối THÔNG SỐ ở đầu update_app/run_publish.py (mẫu cũ: publish_settings.json).
    publish = out / "update_app" / "run_publish.py"    # ◄ tệp nhấp đúp để phát hành
    # ◄ Làm trống RELEASE_ROOT. Nhờ `and`, sub_file() chỉ chạy khi tệp tồn tại, và chỉ nhắc khi có thay thật.
    if publish.exists() and sub_file(publish, r'^RELEASE_ROOT\s*=.*$', 'RELEASE_ROOT = ""', count=1, flags=re.M):
        notes.append("update_app/run_publish.py: điền RELEASE_ROOT (nơi ghi bản phát hành) ở khối THÔNG SỐ đầu tệp")
    old_settings = out / "update_app" / "publish_settings.json"    # ◄ tệp cấu hình phát hành của mẫu đời cũ
    if old_settings.exists():    # ◄ mẫu hiện tại không còn tệp này nên nhánh dưới thường không chạy
        settings = json.loads(old_settings.read_text(encoding="utf-8"))
        settings["release_root"] = ""    # ◄ cùng mục đích: không phát hành nhầm vào máy chủ của mẫu
        old_settings.write_text(json.dumps(settings, ensure_ascii=False, indent=4), encoding="utf-8")
        notes.append("update_app/publish_settings.json: điền 'release_root' (nơi publish.py ghi bản phát hành)")
```

Khóa công khai (`public_key`) là thứ phần mềm dùng để kiểm chữ ký của bản cập nhật. Nếu app mới giữ khóa của mẫu, người giữ khóa bí mật của mẫu sẽ ký được bản cập nhật cho app mới.

Lưu ý: trường `server` trong `data/update_information.json` **không** bị làm trống, nó vẫn là địa chỉ nơi phát hành của mẫu. Script chỉ nhắc bạn sửa. Đây là việc phải làm tay trước khi đóng gói app.

### Dòng 218–229 — `rename_app()` phần 4: cấu hình đóng gói exe

```python
    exe = out / "assets" / "pyinstaller" / "exe_config.json"    # ◄ cấu hình của auto-py-to-exe / PyInstaller
    if exe.exists():
        cfg = json.loads(exe.read_text(encoding="utf-8"))
        for option in cfg.get("pyinstallerOptions", []):    # ◄ danh sách tùy chọn, mỗi mục có optionDest (tên) và value (giá trị)
            if option.get("optionDest") == "name":    # ◄ tùy chọn "name" quyết định tên tệp .exe
                option["value"] = name    # ◄ ví dụ "QLKho" -> đóng gói ra QLKho.exe, khớp exe_name ở trên
        exe.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")    # ◄ indent=1 giữ đúng kiểu thụt lề của tệp gốc để diff gọn
        # ◄ Đường dẫn trong tệp là đường dẫn tuyệt đối của máy đóng gói mẫu, script không đoán được nên chỉ nhắc.
        notes.append("assets/pyinstaller/exe_config.json: sửa các đường dẫn tuyệt đối D:/Project/... theo máy đóng gói")
    if (out / "assets" / "pyinstaller" / "exe_config_updater.json").exists():    # ◄ cấu hình đóng gói Updater.exe; cũng chứa đường dẫn tuyệt đối nên chỉ nhắc sửa tay
        notes.append("assets/pyinstaller/exe_config_updater.json (đóng gói Updater.exe): sửa đường dẫn "
                     "filenames, icon_file, pathex theo thư mục app mới")
    return notes    # ◄ trả các lời nhắc về cho main() in
```

### Dòng 232–263 — `hide_nav()`: bỏ trang demo khỏi thanh điều hướng

```python
def hide_nav(out: Path, keys: list[str]) -> list[str]:    # ◄ keys: các khóa người dùng gõ, ví dụ ["database", "chat"]
    """Bỏ NavItem của các trang demo khỏi build_nav_items(); giữ nguyên mã nguồn trang."""
    notes = []
    nav = out / "src" / "gui" / "navigation.py"    # ◄ nơi duy nhất khai báo các trang
    text = nav.read_text(encoding="utf-8")
    for key in keys:
        if key not in NAV_DEMOS:    # ◄ gõ sai tên trang: ghi lời nhắc, làm tiếp trang khác
            notes.append(f"--hide-nav: không biết trang '{key}' (chọn trong {', '.join(NAV_DEMOS)})")
            continue
        const, import_line = NAV_DEMOS[key]    # ◄ tên hằng và dòng import của trang
        marker = text.find(f"name={const},")    # ◄ tìm vị trí "name=DATABASE_NAV," trong mã
        # ◄ Từ đó lùi về trước tìm "NavItem(" gần nhất; find/rfind trả -1 khi không thấy.
        start = text.rfind("NavItem(", 0, marker) if marker >= 0 else -1
        if start < 0:    # ◄ không thấy khai báo của trang (có thể đã bỏ từ trước)
            notes.append(f"--hide-nav: không thấy NavItem của {const}")
            continue
        depth, i = 0, start + len("NavItem")    # ◄ depth: số dấu ngoặc đang mở; i bắt đầu ngay tại dấu "(" đầu tiên
        while i < len(text):    # ◄ đi từng ký tự để tìm dấu ")" khép NavItem
            depth += {"(": 1, ")": -1}.get(text[i], 0)    # ◄ gặp "(" cộng 1, gặp ")" trừ 1, ký tự khác cộng 0
            i += 1
            if depth == 0:    # ◄ về 0 nghĩa là vừa đi qua dấu đóng cuối cùng
                break
        if text[i:i + 1] == ",":    # ◄ nuốt luôn dấu phẩy sau NavItem(...)
            i += 1
        line_start = text.rfind("\n", 0, start) + 1    # ◄ đầu dòng chứa "NavItem("
        line_end = text.find("\n", i)    # ◄ cuối dòng chứa dấu ngoặc đóng
        text = text[:line_start] + text[line_end + 1:]    # ◄ ghép phần trước và phần sau, bỏ trọn các dòng ở giữa
        if import_line:    # ◄ trang có import ở đầu tệp thì xóa dòng import đó
            text = text.replace(import_line, "")
        text = re.sub(rf"^\s+{const},\n", "", text, count=1, flags=re.M)    # ◄ xóa tên hằng khỏi khối "from utils.constants import (...)"
        notes.append(f"Đã bỏ trang '{key}' khỏi thanh điều hướng")
    nav.write_text(text, encoding="utf-8")    # ◄ ghi lại một lần sau khi xử lý hết các trang
    return notes
```

Phải đếm ngoặc vì bên trong `NavItem(...)` còn có `required_permissions=(PERMISSION["ADMIN"], ...)`. Nếu chỉ tìm dấu `)` đầu tiên, script sẽ cắt giữa chừng. Cách đếm này không phân biệt ngoặc nằm trong chuỗi hay chú thích, nên khai báo `NavItem` không nên có dấu ngoặc lẻ trong chú thích.

Mã nguồn của trang vẫn còn nguyên. Với trang Trò chuyện, hàm `_load_chat_page()` ở lại trong `navigation.py` nhưng không ai gọi.

Ẩn trang không làm hỏng bài test giao diện. `tests/app_smoke_harness.py` lấy danh sách trang từ `app.nav_items` thay vì viết cứng bốn trang, nên `test_app_smoke` tự đi theo số trang còn lại. App tạo thử với `--hide-nav database,chat` đã qua `run_checks.py --level full`.

### Dòng 266–284 — `write_readme()`: README ngắn cho app mới

````python
def write_readme(out: Path, title: str, name: str, commit: str) -> None:
    (out / "README.md").write_text(    # ◄ ghi đè README dài của mẫu
        f"# {title}\n\n"    # ◄ các chuỗi đặt cạnh nhau được Python tự nối thành một chuỗi
        f"Phần mềm Windows viết bằng Python (CustomTkinter + SQL Server), tạo từ dự án mẫu\n"
        f"[Template-Windows-App-Python](https://github.com/NguyenDucQuan12/Template-Windows-App-Python)"
        f" (commit `{commit[:7]}`).\n\n"    # ◄ commit[:7]: mã commit rút gọn 7 ký tự như git hay hiển thị
        # ◄ Từ đây là chữ cố định: chỉ đường tới tài liệu, cách tạo môi trường ảo, cách chạy phần mềm.
        "Tài liệu: `docs/database/` (tạo CSDL bằng SSMS), `docs/HUONG_DAN_CAP_NHAT_PHAN_MEM.md` (đóng gói,\n"
        "phát hành, cập nhật tự động), `docs/HUONG_DAN_CLAUDE.md` (làm việc với Claude).\n\n"
        "## Chạy mã nguồn\n\n"
        "```\n"
        "python -m venv .venv_source --prompt=\"virtual environment source\"\n"
        ".venv_source\\Scripts\\activate\n"
        "python -m pip install -r requirements.txt\n"
        "copy .env.example .env   & rem rồi điền thông số\n"
        "python src/main.py\n"
        "```\n\n"
        # ◄ Phần cuối: lệnh chạy toàn bộ test.
        "## Kiểm thử\n\n"
        "```\npython -m unittest discover -s tests -t . -v\n```\n",
        encoding="utf-8")    # ◄ chỉ rõ UTF-8, nếu không Windows ghi bằng bảng mã cũ và hỏng tiếng Việt
````

### Dòng 288–295 — `_utf8_console()`: in tiếng Việt ra console

```python
def _utf8_console() -> None:
    """Console Windows mặc định cp1252/cp437: chuyển sang UTF-8 để in được tiếng Việt."""
    for stream in (sys.stdout, sys.stderr):    # ◄ luồng in thường và luồng in lỗi
        if hasattr(stream, "reconfigure"):    # ◄ luồng bị thay bằng đối tượng khác (IDE, test) có thể không có hàm này
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")    # ◄ đổi bảng mã; errors="replace": ký tự không in được thành dấu hỏi thay vì gây lỗi
            except (OSError, ValueError):    # ◄ console không cho đổi thì vẫn chạy tiếp
                pass
```

Hàm này được chép giống hệt trong cả bốn script. Nhờ vậy mỗi script chạy độc lập, không cần import tệp bên cạnh. Sửa hàm này thì sửa cả bốn nơi.

### Dòng 297–319 — `main()` phần 1: đọc và kiểm tra tham số

```python
def main() -> int:
    _utf8_console()    # ◄ gọi trước mọi lệnh in, kể cả thông báo lỗi của argparse
    # ◄ argparse: thư viện đọc tham số dòng lệnh, tự có --help
    parser = argparse.ArgumentParser(description="Tạo app mới từ Template-Windows-App-Python")
    # ◄ bắt buộc; dùng làm tên exe, thư mục dữ liệu, mutex
    parser.add_argument("--name", required=True, help="Tên hệ thống, không dấu, không cách (vd QLKho)")
    parser.add_argument("--title", required=True, help="Tên hiển thị (vd 'Quản lý kho')")    # ◄ bắt buộc; tên người dùng nhìn thấy
    parser.add_argument("--db", help="Tên CSDL mặc định (mặc định: <name>App)")    # ◄ không bắt buộc, xem dòng 319
    parser.add_argument("--out", required=True, help="Thư mục dự án mới (chưa tồn tại)")    # ◄ bắt buộc; nơi đặt dự án mới
    # ◄ mặc định lấy từ GitHub
    parser.add_argument("--source", default=DEFAULT_SOURCE, help="URL git hoặc thư mục mẫu trên máy")
    # ◄ chuỗi rỗng = nhánh chính
    parser.add_argument("--ref", default="", help="Nhánh/tag của mẫu (mặc định nhánh chính)")
    # ◄ Danh sách khóa trong NAV_DEMOS, cách nhau bằng dấu phẩy.
    parser.add_argument("--hide-nav", default="", help="Bỏ trang demo khỏi điều hướng: database,chat,schedule,home")
    parser.add_argument("--keep-readme", action="store_true",    # ◄ store_true: có gõ tham số thì là True, không gõ là False
                        help="Giữ README dài, ảnh assets/github và tài liệu giải thích mã nguồn của mẫu")
    parser.add_argument("--no-git-init", action="store_true")    # ◄ dùng khi thư mục mới nằm trong một kho git khác
    args = parser.parse_args()    # ◄ đọc dòng lệnh; thiếu tham số bắt buộc thì in hướng dẫn và thoát mã 2

    # ◄ Cả chuỗi phải khớp: bắt đầu bằng chữ cái không dấu, sau đó là chữ, số, gạch dưới.
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", args.name):
        # ◄ parser.error in lỗi rồi thoát chương trình ngay
        parser.error("--name chỉ gồm chữ không dấu, số, dấu gạch dưới và bắt đầu bằng chữ")
    out = Path(args.out).resolve()    # ◄ đổi thành đường dẫn tuyệt đối
    if out.exists() and any(out.iterdir()):    # ◄ any(...) là True khi thư mục có ít nhất một mục
        parser.error(f"Thư mục {out} đã tồn tại và không rỗng")    # ◄ không bao giờ ghi đè lên thư mục đang có dữ liệu
    if out.exists():    # ◄ tới đây chắc chắn thư mục rỗng
        out.rmdir()    # ◄ xóa thư mục rỗng vì copytree đòi đích chưa tồn tại
    db = args.db or f"{args.name}App"    # ◄ không truyền --db thì dùng <name>App, ví dụ QLKhoApp
```

### Dòng 321–332 — `main()` phần 2: lấy mẫu và báo lỗi của git

```python
    with tempfile.TemporaryDirectory() as tmp:    # ◄ thư mục tạm tự xóa khi ra khỏi khối with, kể cả khi có lỗi
        try:    # ◄ bước 1 có thể hỏng vì lý do bên ngoài: chưa cài git, mất mạng, sai địa chỉ
            src, commit = fetch_template(args.source, args.ref, Path(tmp))    # ◄ bước 1: lấy mẫu
        except FileNotFoundError:    # ◄ Windows không tìm thấy chương trình git
            print("LỖI: không tìm thấy lệnh git. Cài Git for Windows rồi chạy lại.")
            return 1    # ◄ mã thoát 1: chưa tạo tệp nào trong --out
        except subprocess.CalledProcessError as exc:    # ◄ git có chạy nhưng báo thất bại; `exc` giữ cả phần chữ git đã in
            # run() giữ lại lời báo của git; không in ra thì chỉ còn "exit status 128", không biết vì sao
            print(f"LỖI: không lấy được mẫu từ {args.source}"
                  # ◄ Có --ref thì nêu thêm tên nhánh/tag. `exc.stderr or ''`: phòng khi git không in lời báo nào.
                  f"{' (nhánh/tag ' + args.ref + ')' if args.ref else ''}:\n{(exc.stderr or '').strip()}")
            return 1
        copy_tree(src, out)    # ◄ bước 2: chép sang thư mục mới (trong with, vì nguồn sắp bị xóa)
```

Khi `git clone` thất bại, script in `LỖI: không lấy được mẫu từ ...` kèm lời báo của git (mất mạng, sai địa chỉ, không có nhánh/tag), rồi thoát mã 1. Lúc này chưa có gì được chép, nên sửa tham số rồi chạy lại ngay được. Nếu `--out` là một thư mục rỗng có sẵn thì nó đã bị xóa ở phần 1; lần chạy sau tự tạo lại.

Lời báo "không tìm thấy lệnh git" chỉ hiện khi nguồn là URL. Nguồn là thư mục trên máy mà chưa cài git thì `fetch_template()` coi như thư mục thường và chép trực tiếp.

Đường dẫn `--source` có chữ tiếng Việt có dấu vẫn hiện đúng trong lời báo, vì `run()` đọc chữ của git theo UTF-8 (dòng 65–68). Đã thử với một đường dẫn có dấu không tồn tại: script in `LỖI: không lấy được mẫu từ ...` kèm hai dòng `fatal:` của git và thoát mã 1.

### Dòng 334–360 — `main()` phần 3: đổi tên, ghi mốc phiên bản, in kết quả

```python
    notes = rename_app(out, args.name, args.title, db)    # ◄ bước 3: đổi tên
    if args.hide_nav:    # ◄ bước 4, chỉ khi có --hide-nav
        notes += hide_nav(out, [k.strip() for k in args.hide_nav.split(",") if k.strip()])    # ◄ tách "database, chat" thành ["database", "chat"], bỏ khoảng trắng và mục rỗng
    if not args.keep_readme:    # ◄ mặc định bỏ README dài và tài liệu của mẫu
        shutil.rmtree(out / "assets" / "github", ignore_errors=True)    # ◄ ảnh minh họa của README mẫu
        write_readme(out, args.title, args.name, commit)
        remove_template_docs(out)
    (out / "TEMPLATE_VERSION.txt").write_text(    # ◄ bước 5: ghi mốc để sau này biết app đang theo commit nào của mẫu
        f"source={args.source}\ncommit={commit}\n"    # ◄ hai dòng "source=" và "commit="
        "# Commit của dự án mẫu lúc tạo app. Dùng với template_changes.py --since <commit> để lấy thay đổi mới.\n",
        encoding="utf-8")
    if not args.no_git_init:    # ◄ tạo kho git trống cho app
        try:
            run(["git", "init", "-q", "-b", "main"], cwd=out)    # ◄ -b main: đặt tên nhánh chính là main (cần git 2.28 trở lên)
        except (subprocess.CalledProcessError, FileNotFoundError):    # ◄ không có git hoặc git quá cũ: app vẫn dùng được, chỉ nhắc
            notes.append("Không chạy được git init")

    print(f"Đã tạo: {out}")    # ◄ tóm tắt cho người chạy
    print(f"Mẫu: {args.source} @ {commit}")
    print(f"APP_NAME_SYSTEM={args.name}  APP_TITLE={args.title}  CSDL={db}")
    for note in notes:    # ◄ in từng việc phải làm tay
        print(f"- {note}")
    return 0    # ◄ 0 = thành công


if __name__ == "__main__":    # ◄ chỉ chạy khi gọi trực tiếp, không chạy khi bị import
    sys.exit(main())    # ◄ đưa số trả về của main() thành mã thoát của tiến trình
```

`TEMPLATE_VERSION.txt` là cầu nối với `template_changes.py`: khi bạn yêu cầu "cập nhật app theo mẫu mới", Claude đọc dòng `commit=` ở đây để biết phải lấy thay đổi từ đâu. Nếu app được tạo từ thư mục không phải git, dòng đó ghi "(không xác định - ...)" và không dùng được cho `--since`.

**Tóm tắt luồng chạy**
- `main()` kiểm tra tên app và thư mục đích; sai thì thoát trước khi tạo bất cứ thứ gì.
- `fetch_template()` clone mẫu vào thư mục tạm và lấy mã commit; git lỗi hoặc chưa cài thì in lý do và thoát mã 1.
- `copy_tree()` chép sang thư mục mới, rồi `remove_secrets()` xóa tệp bí mật còn sót.
- `rename_app()` đổi tên app, CSDL (cả trong `docs/database`), exe; làm trống khóa công khai và nơi ghi bản phát hành.
- `hide_nav()` chạy nếu có `--hide-nav`; `write_readme()` và `remove_template_docs()` chạy nếu không có `--keep-readme`.
- Ghi `TEMPLATE_VERSION.txt`, chạy `git init`, in danh sách việc cần làm tay. Script không tự commit.

**Lưu ý khi sửa tệp này**
- Thêm một tệp bí mật mới vào `.gitignore` thì thêm vào `SECRET_PATHS` hoặc `SECRET_GLOBS`.
- Chuyển thư mục script SQL đi nơi khác thì sửa `DB_DOCS_DIR`, nếu không script của app mới lại tạo CSDL mang tên của mẫu.
- Đổi tên hằng trong `src/utils/constants.py`, cách viết `NavItem` hoặc dòng import trong `src/gui/navigation.py` thì sửa `replacements` và `NAV_DEMOS`.
- Nếu script hỏng giữa chừng sau khi đã chép, thư mục đích còn lại và lần chạy sau sẽ báo "đã tồn tại và không rỗng". Xóa thư mục đó rồi chạy lại.

---

## `.claude/skills/python-windows-app-template/scripts/run_checks.py`

**Vai trò.** Một lệnh duy nhất chạy mọi bước kiểm tra của dự án: biên dịch thử, soát SQL, tìm mật khẩu viết cứng, chạy test, rồi in bảng ĐẠT/LỖI. `CLAUDE.md` và `SKILL.md` yêu cầu Claude chạy nó trước khi báo xong; bạn cũng nên chạy trước khi commit. Phải chạy bằng Python của `.venv_source`, vì script dùng chính trình Python đang chạy nó để chạy test.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–23 | Cách dùng, quy ước tên tệp test |
| Import, hằng số | 24–42 | Mẫu tìm mật khẩu, thư mục cần quét, tệp cấm có trong git |
| `run()` | 45–47 | Chạy một bước, trả đạt hay không |
| `classify()` | 50–55 | Xếp tệp test vào mức quick / full / db |
| `module_name()` | 58–63 | Đưa mọi cách gõ tên module test về một dạng |
| `check_secrets()` | 66–91 | Tìm mật khẩu viết cứng và tệp cấu hình lọt vào git |
| `updater_python()` | 94–102 | Tìm Python riêng của `update_app` |
| `_utf8_console()` | 106–113 | In được tiếng Việt |
| `main()` | 115–194 | Chạy các bước theo mức và tổng kết |

### Dòng 1–23 — Docstring: cách dùng và quy ước tên tệp test

```python
#!/usr/bin/env python3
# ◄ Docstring: các lệnh mẫu và cách tên tệp test quyết định nó chạy ở mức nào.
"""
Chạy toàn bộ bước kiểm tra của dự án (theo mẫu Template-Windows-App-Python) và in bảng tổng kết.

Chạy ở thư mục gốc dự án, trong môi trường ảo của dự án (.venv_source):
    python run_checks.py                 # mặc định: Windows = full, máy khác = quick
    python run_checks.py --level quick   # biên dịch + SQL + bí mật + test không cần giao diện
    python run_checks.py --level full    # quick + test giao diện (cần màn hình Windows)
    python run_checks.py --level db      # test tích hợp với CSDL THỬ NGHIỆM (cần APP_TEST_DB_*)
    python run_checks.py --lint          # thêm pylint -E (chỉ lỗi) nếu đã cài pylint
    python run_checks.py --only test_inventory_service   # chỉ chạy một/vài module test (tên sai = LỖI)

Quy ước tên tệp test:
  tests/test_*gui*.py, tests/test_app_smoke.py   -> test giao diện (level full)
  tests/test_*integration*.py                    -> test tích hợp CSDL (level db)
  các tests/test_*.py còn lại                     -> test nhanh (level quick)
  update_app/tests (pytest)                      -> test trình cập nhật (mọi level trừ db), chạy bằng
                                                    update_app/.venv_update nếu có, không thì bỏ qua.
Ngoài ra: biên dịch src + tests + tools, tìm mật khẩu viết cứng trong src + tools, và (chỉ ở repo mẫu, nếu có
docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py) đối chiếu tài liệu giải thích mã nguồn với mã hiện tại - bước
này chỉ NHẮC, không làm hỏng kết quả.
Mã thoát 0 khi mọi bước đạt.
"""
```

| Mức | Biên dịch, SQL, bí mật | Test nhanh | Test giao diện | Test CSDL | Test `update_app` | Nhắc tài liệu |
|---|---|---|---|---|---|---|
| `quick` | có | có | không | không | có | có |
| `full` | có | có | có | không | có | có |
| `db` | có | không | không | có | không | không |
| `--only ...` | có | chỉ các module nêu tên | (như bên trái) | (như bên trái) | không | không |

### Dòng 24–42 — Import và hằng số

```python
import argparse    # ◄ đọc tham số dòng lệnh
import os    # ◄ hỏi hệ điều hành (os.name) và lấy biến môi trường
import re    # ◄ mẫu tìm mật khẩu
import subprocess    # ◄ chạy từng bước như một tiến trình riêng
import sys    # ◄ đường dẫn Python đang chạy, mã thoát
from pathlib import Path    # ◄ đường dẫn hướng đối tượng

HERE = Path(__file__).resolve().parent    # ◄ thư mục chứa chính script này, để tìm check_sql_conflicts.py nằm cạnh
# ◄ Tìm kiểu password="abc": tên biến kết thúc bằng một trong bốn từ, dấu =, rồi chuỗi từ 3 ký tự không có khoảng trắng. re.I: không phân biệt hoa/thường.
SECRET_RE = re.compile(r"""(password|passwd|pwd|secret)\s*=\s*['"]([^'"\s]{3,})['"]""", re.I)
# Tệp ví dụ có sẵn của mẫu (hash.py: ví dụ trong __main__; test_database_load.py: công cụ đo tải)
SECRET_ALLOW = ("hide_password.txt", "test_database_load.py", "hash.py")    # ◄ các tệp được miễn vì chứa ví dụ có chủ ý
# ◄ Giá trị chỉ là chỗ giữ: xxx, ***, ..., <mật khẩu>, your..., viet_...
PLACEHOLDERS = re.compile(r"^(x+|\*+|\.+|<.*>|your.*|viet_.*)$", re.I)
# Thư mục mã nguồn được biên dịch thử; SOURCE_DIRS còn được quét tìm mật khẩu viết cứng
COMPILE_DIRS = ("src", "tests", "tools")    # ◄ thư mục được biên dịch thử
SOURCE_DIRS = ("src", "tools")    # ◄ thư mục được quét mật khẩu (tests không quét vì có mật khẩu giả)
# ◄ Các đường dẫn/kiểu tên không bao giờ được phép nằm trong git: cấu hình theo máy, bí mật nhúng, khóa.
TRACKED_FORBIDDEN = (".env", "data/database.json", "data/email.json", "data/scheduled_tasks.json",
                     "src/core/_embedded_db.py", "src/core/_embedded_secrets.py", "update_app/keys",
                     "*.pem", "*.key", "*.pfx", "data/db_provision*.json", "*secrets_provision*.json",
                     "secrets.json", "*/secrets.json")    # ◄ kho khóa bí mật dạng tệp, ở gốc dự án hoặc trong bất kỳ thư mục con nào
```

### Dòng 45–47 — `run()`: chạy một bước

```python
def run(cmd, cwd, env=None):
    # ◄ In lệnh sắp chạy. flush=True đẩy chữ ra ngay, để dòng này đứng trước phần in của tiến trình con.
    print(f"\n$ {' '.join(str(c) for c in cmd)}", flush=True)
    return subprocess.run(cmd, cwd=cwd, env=env).returncode == 0    # ◄ không ném lỗi; mã thoát 0 = True = đạt. Kết quả của lệnh in thẳng ra màn hình
```

Khác với `run()` trong `new_app.py`, hàm này không dừng khi có lỗi: mục đích là chạy hết các bước rồi mới tổng kết.

### Dòng 50–55 — `classify()`: tệp test thuộc mức nào

```python
def classify(name: str) -> str:    # ◄ name là tên tệp bỏ đuôi .py
    if "integration" in name:    # ◄ xét trước, nên test_x_gui_integration được xếp vào db
        return "db"    # ◄ cần SQL Server thử nghiệm
    if "gui" in name or name == "test_app_smoke":    # ◄ test có mở cửa sổ
        return "full"    # ◄ cần màn hình Windows
    return "quick"    # ◄ còn lại: chạy được ở mọi nơi
```

Phép so chỉ tìm chữ `gui` ở bất kỳ đâu trong tên. Một tệp như `test_guide.py` cũng bị coi là test giao diện và không chạy ở mức `quick`. Đặt tên tệp test nên tránh trường hợp này.

### Dòng 58–63 — `module_name()`: hiểu mọi cách gõ tên module

```python
def module_name(text: str) -> str:    # ◄ text là tên người dùng gõ sau --only
    """Tên module test từ cách gõ bất kỳ: tests.test_core, tests/test_core.py, test_core.py -> test_core."""
    name = text.replace("\\", "/").rstrip("/").split("/")[-1]    # ◄ đổi dấu \ thành /, rồi lấy phần sau dấu / cuối cùng: bỏ được tiền tố tests/
    if name.endswith(".py"):
        name = name[:-3]    # ◄ bỏ ba ký tự ".py" ở cuối
    return name.split(".")[-1]    # ◄ dạng tests.test_core: lấy phần sau dấu chấm cuối cùng
```

Ví dụ: `tests.test_core`, `tests/test_core.py`, `tests\test_core.py` và `test_core.py` đều thành `test_core`. Phải bỏ đuôi `.py` trước khi tách theo dấu chấm; nếu không, phần cuối của `test_core.py` sẽ là `py`.

### Dòng 66–91 — `check_secrets()`: tìm bí mật

```python
def check_secrets(root: Path) -> bool:
    ok = True    # ◄ chuyển thành False ngay khi có một chỗ nghi ngờ
    # ◄ Gom mọi tệp .py ở mọi cấp trong src và tools; thư mục nào không có thì bỏ qua.
    sources = [path for folder in SOURCE_DIRS if (root / folder).is_dir()
               for path in sorted((root / folder).rglob("*.py"))]
    for path in sources:
        if path.name in SECRET_ALLOW:    # ◄ tệp được miễn
            continue
        # ◄ Đọc từng dòng, đánh số từ 1. errors="replace": ký tự hỏng không làm dừng việc quét.
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("#"):    # ◄ dòng chú thích không tính
                continue
            match = SECRET_RE.search(line)    # ◄ tìm kiểu gán mật khẩu trong dòng
            # ◄ group(2) là giá trị trong dấu nháy. Bỏ qua giá trị giữ chỗ và dòng có chữ "example".
            if match and not PLACEHOLDERS.match(match.group(2)) and "example" not in line.lower():
                # ◄ In tệp, số dòng và tối đa 100 ký tự đầu của dòng để bạn mở ra xem.
                print(f"  Nghi viết cứng bí mật: {path.relative_to(root)}:{number}: {stripped[:100]}")
                ok = False
    try:
        # ◄ "git ls-files <kiểu tên>" liệt kê các tệp khớp mà git ĐANG theo dõi; không có gì là tốt.
        tracked = subprocess.run(["git", "ls-files", *TRACKED_FORBIDDEN], cwd=root,
                                 # ◄ check=False: không phải kho git thì chỉ nhận chuỗi rỗng, không báo lỗi
                                 capture_output=True, text=True, check=False).stdout.split()
    except FileNotFoundError:    # ◄ máy chưa cài git
        tracked = []
    for name in tracked:    # ◄ mỗi tệp lọt vào git là một lỗi
        # ◄ gợi ý lệnh bỏ theo dõi mà vẫn giữ tệp trên máy
        print(f"  Tệp cấu hình theo máy đang nằm trong git: {name} (git rm --cached {name})")
        ok = False
    if ok:    # ◄ chỉ in lời xác nhận khi cả hai phần đều sạch
        print("  Không thấy mật khẩu viết cứng hay tệp cấu hình theo máy trong git.")
    return ok
```

Bước này là lưới lọc nhanh, không phải bảo đảm. Nó không nhận ra dạng `password: str = "..."` (có chú thích kiểu), dạng từ điển `"password": "..."`, mật khẩu có dấu cách, và không quét `update_app`, `update_server`. Khi thư mục không phải kho git, phần kiểm tra git im lặng coi như đạt.

`git rm --cached` chỉ ngừng theo dõi từ commit sau. Nếu bí mật đã được đẩy lên kho chung, nó vẫn nằm trong lịch sử và phải được thay mới.

### Dòng 94–102 — `updater_python()`: Python riêng của trình cập nhật

```python
def updater_python(root: Path):
    """Python dùng để chạy test của update_app (môi trường ảo riêng của nó), None nếu không có."""
    app = root / "update_app"    # ◄ update_app có môi trường ảo riêng, khác .venv_source
    if not (app / "tests").is_dir():    # ◄ app không có bộ test này
        return None
    # ◄ Vị trí python trong môi trường ảo: kiểu Windows (Scripts/python.exe) rồi kiểu Linux (bin/python).
    for candidate in (app / ".venv_update" / "Scripts" / "python.exe", app / ".venv_update" / "bin" / "python"):
        if candidate.is_file():    # ◄ trả về cái đầu tiên có thật
            return candidate
    return None    # ◄ chưa tạo môi trường ảo: main() sẽ in lời nhắc và bỏ qua bước này
```

### Dòng 106–113 — `_utf8_console()`: in tiếng Việt ra console

```python
def _utf8_console() -> None:
    """Console Windows mặc định cp1252/cp437: chuyển sang UTF-8 để in được tiếng Việt."""
    for stream in (sys.stdout, sys.stderr):    # ◄ luồng in thường và luồng in lỗi
        if hasattr(stream, "reconfigure"):    # ◄ chỉ đổi được khi luồng có hàm reconfigure
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")    # ◄ chuyển sang UTF-8; ký tự lạ thành dấu hỏi thay vì gây lỗi
            except (OSError, ValueError):    # ◄ không đổi được thì chạy tiếp
                pass
```

### Dòng 115–126 — `main()` phần 1: tham số

```python
def main() -> int:
    _utf8_console()
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")    # ◄ thư mục dự án; mặc định là thư mục đang đứng
    parser.add_argument("--level", choices=["quick", "full", "db"],    # ◄ gõ mức khác ba giá trị này thì argparse báo lỗi
                        default="full" if os.name == "nt" else "quick")    # ◄ os.name bằng "nt" trên Windows
    parser.add_argument("--lint", action="store_true")    # ◄ thêm bước pylint
    # ◄ nargs="*": nhận nhiều tên cách nhau bằng dấu cách
    parser.add_argument("--only", nargs="*", help="Tên module test (vd test_core) - bỏ qua phân loại")
    args = parser.parse_args()
    root = Path(args.root).resolve()    # ◄ đường dẫn tuyệt đối để các bước con không phụ thuộc chỗ đứng
    py = sys.executable    # ◄ chính Python đang chạy script này
    results = []    # ◄ danh sách (tên bước, đạt hay không), dùng cho bảng tổng kết
```

### Dòng 128–142 — `main()` phần 2: biên dịch, SQL, bí mật, pylint

```python
    folders = [name for name in COMPILE_DIRS if (root / name).is_dir()]    # ◄ chỉ lấy thư mục có thật
    # ◄ compileall dịch thử mọi tệp .py để bắt lỗi cú pháp; -q chỉ in khi có lỗi. Không chạy mã trong tệp.
    results.append((f"Biên dịch {' + '.join(folders)}", run([py, "-m", "compileall", "-q", *folders], root)))

    if (root / "assets" / "sql" / "migrations").is_dir():    # ◄ chỉ soát SQL khi dự án đã có thư mục migration
        # ◄ Gọi check_sql_conflicts.py nằm cạnh; mã thoát 1 của nó thành LỖI ở đây.
        results.append(("Xung đột SQL", run([py, str(HERE / "check_sql_conflicts.py"), "--root", str(root)], root)))

    print("\n$ kiểm tra bí mật")
    results.append(("Bí mật / tệp cấu hình", check_secrets(root)))    # ◄ bước này chạy ngay trong tiến trình, không gọi lệnh ngoài

    if args.lint:    # ◄ chỉ khi có --lint
        try:
            # ◄ import thử để biết đã cài pylint chưa; hai chú thích noqa/pylint tắt cảnh báo "import không dùng"
            import pylint  # noqa: F401  pylint: disable=import-outside-toplevel,unused-import
            results.append(("pylint -E", run([py, "-m", "pylint", "-E", "src"], root)))    # ◄ -E: chỉ báo lỗi thật, bỏ qua góp ý phong cách
        except ImportError:    # ◄ chưa cài: nhắc cách cài, không tính là lỗi
            print("\n(pylint chưa cài: python -m pip install pylint)")
```

Repo mẫu hiện không có thư mục `assets/sql/migrations`, nên bước "Xung đột SQL" không xuất hiện trong bảng tổng kết của mẫu. Nó xuất hiện khi app có nghiệp vụ mới với tệp SQL đầu tiên.

### Dòng 144–168 — `main()` phần 3: chọn và chạy test

```python
    names = sorted(p.stem for p in (root / "tests").glob("test_*.py"))    # ◄ p.stem: tên tệp bỏ đuôi, ví dụ "test_core"
    if args.only:    # ◄ --only thắng --level
        only = [module_name(n) for n in args.only]    # ◄ đưa mọi cách gõ về cùng một dạng tên
        selected = [n for n in names if n in only]    # ◄ chỉ giữ tên có thật trong thư mục tests
        unknown = sorted(set(only) - set(names))    # ◄ hiệu hai tập hợp: tên được yêu cầu mà không có tệp
        if unknown:
            # Gõ sai tên mà vẫn báo ĐẠT thì dễ tưởng là đã kiểm thử
            # ◄ In tên sai đầu tiên, kèm số tên sai còn lại nếu có nhiều.
            print(f"\n--only: không có tests/{unknown[0]}.py" + (f" (và {len(unknown) - 1} tên khác)" if len(unknown) > 1 else ""))
            results.append((f"--only: không tìm thấy module {', '.join(unknown)}", False))    # ◄ thêm một dòng LỖI vào bảng tổng kết, nên mã thoát thành 1
    elif args.level == "db":    # ◄ mức db: chỉ test tích hợp
        selected = [n for n in names if classify(n) == "db"]
    else:
        wanted = {"quick"} if args.level == "quick" else {"quick", "full"}    # ◄ full gồm cả quick
        selected = [n for n in names if classify(n) in wanted]

    env = dict(os.environ, PYTHONUTF8="1")    # ◄ bản sao biến môi trường, thêm chế độ UTF-8 cho tiến trình con
    if args.level == "db" and not os.environ.get("APP_TEST_DB_NAME"):    # ◄ chưa chỉ định CSDL thử nghiệm
        # ◄ các test tự bỏ qua; đây là lời nhắc để bạn không tưởng là đã kiểm tra
        print("\nThiếu APP_TEST_DB_SERVER / APP_TEST_DB_NAME: các test tích hợp sẽ tự bỏ qua (skipped).")
    if selected:
        results.append((f"unittest ({args.level}: {len(selected)} module)",
                        # ◄ Chạy "python -m unittest tests.test_a tests.test_b ... -v". Dấu `*` trải danh sách thành từng tham số.
                        run([py, "-m", "unittest", *[f"tests.{n}" for n in selected], "-v"], root, env)))
    elif args.level == "db":    # ◄ cấp db mà dự án chưa có tệp test tích hợp nào
        print("\nKhông có test tích hợp nào (tests/test_*integration*.py): cấp db không chạy test nào.")
    # ◄ Không có gì để chạy: in thông báo. Nhánh này không tự thêm dòng nào vào bảng.
    else:
        print("\nKhông có module test nào phù hợp.")
```

**Gõ sai tên ở `--only` là LỖI.** Ví dụ `--only test_inventry`: bảng tổng kết có dòng `[LỖI ] --only: không tìm thấy module test_inventry` và mã thoát là 1. Nếu trong các tên có tên đúng, module đó vẫn được chạy, nhưng kết quả chung vẫn là lỗi.

Còn hai trường hợp ở mức `db` mà bảng toàn "ĐẠT" dù chưa có test CSDL nào thật sự chạy:
- Chưa đặt `APP_TEST_DB_NAME`: test được đánh dấu skipped, unittest vẫn coi là thành công.
- Dự án chưa có tệp `tests/test_*integration*.py` nào: script chỉ in "Không có test tích hợp nào ...", không thêm dòng vào bảng.

### Dòng 170–185 — `main()` phần 4: test trình cập nhật và đối chiếu tài liệu

```python
    # ◄ Test của update_app chạy ở quick và full, không chạy ở db hay khi dùng --only.
    if args.level != "db" and not args.only and (root / "update_app" / "tests").is_dir():
        updater_py = updater_python(root)
        if updater_py is None:    # ◄ chưa có môi trường ảo riêng
            # ◄ chỉ nhắc, không thêm vào bảng tổng kết
            print("\nBỏ qua test update_app: chưa có update_app/.venv_update (xem update_app/README.md).")
        else:
            # ◄ -q: in gọn; chạy bằng Python của .venv_update
            results.append(("pytest update_app", run([str(updater_py), "-m", "pytest", "-q", "tests"],
                                                      root / "update_app", env)))    # ◄ đứng trong thư mục update_app để pytest đọc đúng cấu hình

    # Repo mẫu có bộ tài liệu giải thích từng dòng mã nguồn. Sửa mã mà chưa sửa tài liệu thì chỉ NHẮC:
    # tài liệu lệch không làm phần mềm sai, nên không tính là lỗi của lần kiểm tra này.
    notes = []    # ◄ các lời nhắc, tách khỏi results vì không ảnh hưởng mã thoát
    doc_checker = root / "docs" / "giai_thich_ma_nguon" / "kiem_tra_tai_lieu.py"    # ◄ công cụ đối chiếu tài liệu, chỉ có ở repo mẫu
    if doc_checker.is_file() and args.level != "db" and not args.only:
        if not run([py, str(doc_checker)], root, env):    # ◄ tài liệu lệch so với mã
            # ◄ thêm lời nhắc thay vì tính là lỗi
            notes.append("Tài liệu docs/giai_thich_ma_nguon chưa khớp mã nguồn hiện tại (xem danh sách ở trên; "
                         "cập nhật tài liệu khi tiện - không tính là lỗi)")
```

App tạo bằng `new_app.py` không có thư mục `docs/giai_thich_ma_nguon`, nên bước đối chiếu tài liệu tự biến mất ở đó.

### Dòng 187–198 — `main()` phần 5: tổng kết và mã thoát

```python
    print("\n================ TỔNG KẾT ================")
    for title, ok in results:    # ◄ duyệt các bước đã chạy theo thứ tự
        # ◄ Dấu cách sau "ĐẠT " và "LỖI " chỉ để hai nhãn cân nhau.
        print(f"  [{'ĐẠT ' if ok else 'LỖI '}] {title}")
    for note in notes:    # ◄ lời nhắc in sau, không ảnh hưởng kết quả
        print(f"  [NHẮC] {note}")
    if os.name != "nt" and args.level != "db":    # ◄ chạy trên Linux (Claude app)
        # ◄ DPAPI là cơ chế mã hóa của Windows, không có trên Linux, nên test liên quan không chạy được ở đó.
        print("  Lưu ý: không phải Windows - test DPAPI/giao diện có thể lỗi hoặc bị bỏ qua; chạy lại trên máy Windows.")
    return 0 if all(ok for _t, ok in results) else 1    # ◄ chỉ cần một bước lỗi thì mã thoát là 1


if __name__ == "__main__":    # ◄ chỉ chạy khi gọi trực tiếp
    sys.exit(main())    # ◄ trả mã thoát cho terminal hoặc Claude đọc
```

**Tóm tắt luồng chạy**
- Đọc `--level` (mặc định `full` trên Windows, `quick` ở nơi khác).
- Biên dịch thử `src`, `tests`, `tools`; soát SQL nếu có migration; tìm bí mật; chạy pylint nếu có `--lint`.
- Chọn module test theo mức hoặc theo `--only` (tên không có thật thì ghi một dòng LỖI), chạy bằng `unittest`.
- Chạy `pytest` của `update_app` bằng môi trường ảo riêng nếu có.
- Đối chiếu tài liệu (chỉ nhắc), in bảng tổng kết, thoát mã 0 khi mọi bước đạt.

**Lưu ý khi sửa tệp này**
- Bước mới phải thêm `(tên, True/False)` vào `results` thì mới tính vào mã thoát; chỉ `print` thì không ai biết nó lỗi.
- Có thêm loại tệp bí mật thì cập nhật `TRACKED_FORBIDDEN` cùng `.gitignore` và danh sách trong `new_app.py`.
- Đọc kỹ các dòng "Bỏ qua", "Không có" và "skipped" phía trên bảng: bước không chạy thì không có mặt trong bảng.

---

## `.claude/skills/python-windows-app-template/scripts/check_sql_conflicts.py`

**Vai trò.** Script đọc các tệp SQL mới trong `assets/sql/migrations/` và báo nếu chúng tạo trùng bảng, procedure, ràng buộc hay mã lỗi đã có, hoặc sửa/xóa (`ALTER`, `DROP`, `TRUNCATE`, tạo/xóa chỉ mục) đối tượng có sẵn của mẫu. Nó chỉ đọc chữ trong tệp, **không kết nối SQL Server**. Claude phải chạy nó và nhận `OK` trước khi báo xong một nghiệp vụ có SQL; `run_checks.py` (dòng 132) cũng tự gọi nó. "Migration" ở đây là một tệp SQL bổ sung cho CSDL đang có, ghi nhận đã chạy vào bảng `dbo.AppSchemaMigrations`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import | 1–23 | Cách dùng, ba nguồn so sánh |
| `BASELINE*` | 25–64 | Danh sách đối tượng và mã lỗi có sẵn của mẫu |
| Quy ước | 66–78 | Mã dùng chung, dải mã của mẫu, tiền tố dành riêng |
| Biểu thức chính quy | 80–106 | Nhận ra câu `CREATE ...`, câu sửa/xóa (`ALTER`, `DROP`, `TRUNCATE`, chỉ mục), `THROW` |
| `strip_comments()`, `norm()` | 109–121 | Bỏ chú thích, chuẩn hóa tên |
| `scan()` | 124–135 | Rút đối tượng được tạo và mã lỗi |
| `modifications()` | 138–166 | Rút các lệnh sửa/xóa đối tượng |
| `module_of()` | 169–172 | Đoán module từ tên tệp |
| `collect_sources()` | 175–197 | Gom SQL đã có trong dự án |
| `dump_baseline()` | 200–212 | In danh sách để cập nhật `BASELINE` |
| `live_check()` | 215–250 | Tạo câu SQL kiểm tra trên CSDL thật |
| `_utf8_console()` | 254–261 | In được tiếng Việt |
| `main()` | 263–367 | So sánh và báo kết quả |

### Dòng 1–18 — Docstring: cách dùng, ba nguồn so sánh và lệnh bị cấm

```python
#!/usr/bin/env python3
# ◄ Docstring: ba chế độ chạy, ý nghĩa mã thoát và ba nơi được đem ra so.
"""
Kiểm tra các script SQL MỚI (migration) không xung đột với bảng/procedure/ràng buộc/mã lỗi có sẵn.

Chạy ở thư mục gốc dự án:
    python check_sql_conflicts.py                     # kiểm tra assets/sql/migrations/*.sql
    python check_sql_conflicts.py --live-check        # in câu SQL để kiểm tra trên CSDL thật trước khi chạy
    python check_sql_conflicts.py --dump-baseline     # (khi cập nhật skill) in danh sách đối tượng có sẵn
                                                      #  của dự án mẫu, lấy từ README.md + *.sql + *.py

Mã thoát: 0 = không có lỗi, 1 = có xung đột (danh sách in ra kèm cách sửa).

So sánh với:
  1. BASELINE bên dưới: mọi đối tượng CSDL của dự án mẫu (commit ghi trong SKILL.md).
  2. Các tệp .sql / .py khác trong dự án (ngoài thư mục migration).
  3. Giữa các tệp migration với nhau (trùng tên bảng, trùng ràng buộc, trùng mã lỗi giữa các module).
Ngoài ra báo lỗi khi migration sửa/xóa một bảng, procedure... có sẵn của mẫu (ALTER, DROP, TRUNCATE, tạo/xóa chỉ mục).
"""
```

| Chế độ | Dùng khi nào |
|---|---|
| (không tham số) | Sau khi viết hoặc sửa một tệp migration |
| `--live-check` | Ngay trước khi chạy migration lên CSDL thật; in ra câu SQL để bạn chạy trong SSMS |
| `--dump-baseline` | Khi cập nhật skill, nếu mẫu có thêm bảng hoặc procedure |

### Dòng 19–46 — Import và `BASELINE`: đối tượng có sẵn của mẫu

```python
import argparse    # ◄ đọc tham số dòng lệnh
import re    # ◄ biểu thức chính quy, phần chính của script
import sys    # ◄ luồng in và mã thoát
from collections import defaultdict    # ◄ từ điển tự tạo giá trị rỗng khi gặp khóa mới, khỏi phải kiểm tra
from pathlib import Path    # ◄ đường dẫn hướng đối tượng

# ---------------------------------------------------------------------------
# Đối tượng có sẵn của dự án mẫu. Cập nhật bằng --dump-baseline khi mẫu thay đổi.
# ---------------------------------------------------------------------------
# ◄ Loại đối tượng -> tập tên có sẵn. Tên viết thường, có "dbo." với loại thuộc schema, để so không phân biệt hoa/thường.
BASELINE = {
    # ◄ bảy bảng gốc; `authsessionactivity` (script 07_) và `usernotifications` (script 08_) là hai bảng thêm sau
    "TABLE": {"dbo.users", "dbo.userprofiles", "dbo.authsessions", "dbo.authsessionactivity", "dbo.userotp",
              "dbo.userexternallogin", "dbo.usernotifications"},
    # ◄ Các procedure gốc: tài khoản, sao lưu, phiên của Chatbot.
    "PROCEDURE": {
        "dbo.usp_user_get", "dbo.usp_user_list", "dbo.usp_user_registerlocal", "dbo.usp_user_loginexternal",
        "dbo.usp_user_updateprofile", "dbo.usp_user_delete", "dbo.usp_user_linkexternal",
        "dbo.usp_user_unlinkexternal", "dbo.usp_user_activate", "dbo.usp_user_setstatus",
        "dbo.usp_user_changeemail", "dbo.usp_user_getlocalcredentials", "dbo.usp_user_recordlocallogin",
        "dbo.usp_user_setpassword", "dbo.usp_user_deactivate", "dbo.usp_updatelastloginat",
        "dbo.usp_backupdatabase", "dbo.usp_chatbot_resolvesession",
    },
    "VIEW": set(), "FUNCTION": set(), "TYPE": set(), "SCHEMA": set(), "TRIGGER": set(),    # ◄ mẫu chưa có các loại này; để tập rỗng cho đủ khóa
    # ux_users_email, ux_externallogin_provider_provideruserid: mẫu đã bỏ (trùng UQ/PK) nhưng CSDL cũ
    # chưa chạy lại 01/05 vẫn còn -> GIỮ trong danh sách (kể cả khi --dump-baseline không còn thấy).
    # ◄ Chỉ mục có sẵn; hai tên ux_... được giữ vì CSDL cũ có thể còn (xem chú thích gốc phía trên).
    "INDEX": {"ux_users_email", "ix_authsession_useractive", "ix_authsession_expiry", "ix_authsession_revoked",
              "ux_externallogin_provider_provideruserid", "ix_usernotifications_createdat"},
    "CONSTRAINT": set(),          # điền bởi --dump-baseline (xem BASELINE_CONSTRAINTS)    # ◄ điền ở dòng 63
    "CODES": set(),               # điền bởi --dump-baseline (xem BASELINE_CODES)    # ◄ điền ở dòng 64
}
```

**Vì sao ghi cứng danh sách này.** App mới có thể không còn mang theo SQL gốc của mẫu, nhưng CSDL thật vẫn có các bảng đó. Ghi cứng trong script thì vẫn bắt được trùng tên.

### Dòng 47–64 — Ràng buộc và mã lỗi có sẵn

```python
# ◄ Tên ràng buộc của bảy bảng gốc. PK = khóa chính, UQ = duy nhất, FK = khóa ngoại, DF = giá trị mặc định, CK = điều kiện kiểm tra.
BASELINE_CONSTRAINTS = {
    "df_users_isactive", "df_users_privilege", "df_users_createdat", "df_users_updatedat", "df_users_authversion",
    "pk_users", "uq_users_email", "uq_email", "df_userprofiles_createdat", "df_userprofiles_updatedat",
    "pk_userprofiles", "fk_userprofiles_users", "pk_authsessions", "df_authsessions_createdat",
    "uq_authsessions_tokenhash", "fk_authsessions_users", "ck_authsessions_authversion", "ck_authsessions_expires",
    "df_userotp_attempts", "df_userotp_createdat", "pk_userotp", "fk_userotp_users", "ck_userotp_attempts",
    "ck_userotp_authversion", "ck_userotp_expires", "pk_userexternallogin", "fk_userexternallogin_users",
    "df_authsessionactivity_lastseenat", "pk_authsessionactivity", "fk_authsessionactivity_authsessions",
    "pk_usernotifications", "uq_usernotifications_source", "fk_usernotifications_users",
    "ck_usernotifications_severity", "df_usernotifications_body", "df_usernotifications_severity",
    "df_usernotifications_kind", "df_usernotifications_createdat",
}
# THROW trong SQL của mẫu + các mã khai báo trong ERRORS (database_service.py) + 50001-50004 của usp_BackupDatabase
# + 52000-52001 của usp_Chatbot_ResolveSession
# ◄ Mã lỗi mẫu đã dùng trong câu THROW (lệnh báo lỗi của SQL Server) và trong từ điển ERRORS phía Python.
BASELINE_CODES = {50001, 50002, 50003, 50004, 51100, 51101, 51102, 51103, 51104, 51105, 51106, 51107, 51108,
                  51109, 51110, 51111, 51112, 51113, 51115, 51116, 51117, 51118, 51300, 52000, 52001}
BASELINE["CONSTRAINT"] |= BASELINE_CONSTRAINTS    # ◄ `|=`: gộp thêm vào tập đã có
BASELINE["CODES"] |= BASELINE_CODES    # ◄ tách riêng rồi gộp cho phần khai báo phía trên gọn
```

Trong một schema của SQL Server, tên ràng buộc phải duy nhất như tên bảng. Hai bảng khác nhau không thể cùng có `DF_Status`, nên script phải soát cả loại tên này.

### Dòng 66–78 — Quy ước mã lỗi và tên dành riêng

```python
# Mã dùng chung được phép tái sử dụng ở mọi module
# ◄ Các mã được phép dùng lại ở mọi module mà không bị báo trùng.
SHARED_CODES = {
    51101,  # INVALID_PAGE - thông tin phân trang không hợp lệ
    51102,  # TRANSACTION_MODE - procedure không được chạy trong transaction bao ngoài
    51103,  # BUSY - không lấy được applock
    59001,  # MIGRATION_ORDER - chưa chạy migration phụ thuộc
    59002,  # MIGRATION_CONFLICT - đối tượng đã tồn tại nhưng migration chưa ghi nhận
}
# Dải mã của mẫu (50000-51999) và của Chatbot (52000-52099): module mới không dùng, bắt đầu từ 52100
TEMPLATE_CODE_RANGE = range(50000, 52100)    # ◄ range không gồm số cuối, tức 50000 tới 52099
RESERVED_TABLE_PREFIXES = ("User", "Auth", "App")   # tiền tố của mẫu / hạ tầng    # ◄ bảng mới không nên bắt đầu bằng User, Auth, App
# ◄ Bảng AppSchemaMigrations và ràng buộc của nó: migration nào cũng được phép tạo (nếu chưa có).
ALLOWED_NEW_INFRA = {"dbo.appschemamigrations", "pk_appschemamigrations",
                     "df_appschemamigrations_appliedat", "df_appschemamigrations_appliedby"}
```

Module mới lấy khối 100 mã kể từ 52100, ví dụ kho dùng 52100–52199, bán hàng dùng 52200–52299. Nhờ mỗi mã chỉ có một nghĩa, từ điển `ERRORS` trong `src/services/database_service.py` đổi được mã thành đúng câu tiếng Việt.

### Dòng 80–106 — Biểu thức chính quy nhận ra câu SQL

````python
# ◄ Một tên SQL: kiểu [Tên có dấu cách], hoặc chữ/gạch dưới/#/@ rồi chữ, số.
IDENT = r"(?:\[[^\]]+\]|[A-Za-z_#@][\w@$#]*)"
NAME = rf"({IDENT}(?:\s*\.\s*{IDENT})?)"    # ◄ tên có thể kèm schema: dbo.Users, [dbo].[Users]. Ngoặc ngoài cùng là phần được lấy ra
# ◄ Mỗi cặp: loại đối tượng và mẫu tìm. \b = ranh giới từ, \s+ = khoảng trắng hoặc xuống dòng, re.I = không phân biệt hoa/thường.
PATTERNS = [
    ("TABLE", re.compile(rf"\bCREATE\s+TABLE\s+{NAME}", re.I)),
    # ◄ Nhận cả CREATE PROC, CREATE PROCEDURE và CREATE OR ALTER PROCEDURE.
    ("PROCEDURE", re.compile(rf"\bCREATE\s+(?:OR\s+ALTER\s+)?PROC(?:EDURE)?\s+{NAME}", re.I)),
    ("VIEW", re.compile(rf"\bCREATE\s+(?:OR\s+ALTER\s+)?VIEW\s+{NAME}", re.I)),
    ("FUNCTION", re.compile(rf"\bCREATE\s+(?:OR\s+ALTER\s+)?FUNCTION\s+{NAME}", re.I)),
    ("TRIGGER", re.compile(rf"\bCREATE\s+(?:OR\s+ALTER\s+)?TRIGGER\s+{NAME}", re.I)),
    ("TYPE", re.compile(rf"\bCREATE\s+TYPE\s+{NAME}", re.I)),
    ("SCHEMA", re.compile(rf"\bCREATE\s+SCHEMA\s+({IDENT})", re.I)),    # ◄ schema không có tiền tố nên chỉ lấy một tên
    # ◄ Bỏ qua các từ UNIQUE, CLUSTERED, NONCLUSTERED đứng trước INDEX.
    ("INDEX", re.compile(rf"\bCREATE\s+(?:UNIQUE\s+)?(?:CLUSTERED\s+|NONCLUSTERED\s+)?INDEX\s+({IDENT})", re.I)),
    ("CONSTRAINT", re.compile(rf"\bCONSTRAINT\s+({IDENT})", re.I)),    # ◄ bắt mọi "CONSTRAINT <tên>", cả trong CREATE TABLE lẫn ALTER TABLE
]
# Sửa/xóa một đối tượng (để so với BASELINE: đối tượng của mẫu không được ALTER/DROP).
# Tên trong các lệnh này có thể kèm tên CSDL (CSDL.dbo.Users) nên nhận tới ba phần; norm() chỉ giữ hai phần cuối.
LONG_NAME = rf"({IDENT}(?:\s*\.\s*{IDENT}){{0,2}})"    # ◄ `{{0,2}}` trong chuỗi f là `{0,2}` của biểu thức: thêm nhiều nhất hai lần ".tên"
# ◄ Nhóm 1 là lệnh (ALTER/DROP/TRUNCATE), nhóm 2 là loại, nhóm 3 là tên. Hiểu cả dạng DROP ... IF EXISTS và chữ viết tắt PROC.
MODIFY_RE = re.compile(
    rf"\b(ALTER|DROP|TRUNCATE)\s+(TABLE|PROC(?:EDURE)?|VIEW|FUNCTION|TRIGGER)\s+(?:IF\s+EXISTS\s+)?{LONG_NAME}", re.I)
# ◄ Một dấu phẩy rồi một tên nữa: dùng để đọc tiếp các tên đứng sau tên đầu tiên của lệnh DROP.
NEXT_NAME_RE = re.compile(rf"\s*,\s*{LONG_NAME}")          # DROP nhận một danh sách: DROP TABLE dbo.A, dbo.B
# Tạo/xóa chỉ mục trên một bảng cũng là sửa bảng đó: CREATE [UNIQUE] [NONCLUSTERED] INDEX <tên> ON <bảng>
# ◄ Nhóm 1 là CREATE hoặc DROP; nhóm 2 là tên BẢNG đứng sau chữ ON (tên chỉ mục không được lấy ra).
INDEX_ON_RE = re.compile(
    rf"\b(CREATE|DROP)\s+(?:UNIQUE\s+)?(?:CLUSTERED\s+|NONCLUSTERED\s+)?(?:COLUMNSTORE\s+)?INDEX\s+"
    rf"(?:IF\s+EXISTS\s+)?{IDENT}\s+ON\s+{LONG_NAME}", re.I)
THROW_RE = re.compile(r"\bTHROW\s+(\d{5})\s*,", re.I)    # ◄ lấy mã 5 chữ số viết thẳng trong THROW
# ◄ Lấy phần SQL trong khối mã sql của tệp Markdown. re.S: dấu chấm khớp cả xuống dòng.
SQL_BLOCK_RE = re.compile(r"```\s*sql\s*\n(.*?)```", re.I | re.S)
PY_ERRORS_RE = re.compile(r"^\s*(\d{3,5})\s*:\s*\(", re.M)    # ◄ dòng khai báo trong ERRORS, dạng `51100: (`
SCHEMA_SCOPED = {"TABLE", "PROCEDURE", "VIEW", "FUNCTION", "TRIGGER", "TYPE"}    # ◄ các loại có tên dạng schema.tên
````

`PATTERNS` tìm câu **tạo** đối tượng; `MODIFY_RE` và `INDEX_ON_RE` tìm câu **sửa hoặc xóa**. Nhờ chúng, migration có `ALTER TABLE dbo.Users ...`, `DROP PROCEDURE dbo.usp_User_Get`, `TRUNCATE TABLE dbo.UserOTP` hay `CREATE INDEX ... ON dbo.Users` bị báo LỖI, đúng quy định trong `SKILL.md`.

Ba trường hợp được xử lý riêng:
- **Tên kèm CSDL.** `LONG_NAME` nhận tới ba phần (`DucQuanApp.dbo.Users`); `norm()` bỏ phần tên CSDL trước khi so.
- **Danh sách tên.** `DROP TABLE dbo.A, dbo.Users` xóa hai bảng trong một lệnh. `MODIFY_RE` chỉ khớp tên đầu; `NEXT_NAME_RE` đọc tiếp từng tên sau dấu phẩy (xem `modifications()`).
- **Chỉ mục.** Tạo hoặc xóa chỉ mục trên bảng của mẫu làm đổi bảng đó, nên được tính như sửa bảng. Chỉ mục trên bảng của chính module không bị báo, vì bảng đó không nằm trong `BASELINE`.

Phần vẫn phải đọc bằng mắt (đã chạy thử, các lệnh sau **không** bị báo):
- `EXEC sp_rename 'dbo.Users', ...`, `ALTER INDEX ... ON dbo.Users`, và lệnh sửa dữ liệu (`UPDATE dbo.Users`, `DELETE FROM dbo.UserOTP`).
- Cách viết cũ `DROP INDEX dbo.Users.IX_Ten`, và lệnh xóa nhiều chỉ mục một lúc (`DROP INDEX IX_A ON dbo.KhoHang, IX_B ON dbo.Users` chỉ được nhận ra bảng đầu).
- Tên bỏ trống schema kiểu `DucQuanApp..Users`.

Mã lỗi truyền qua biến (`THROW @code, ...`) hoặc bằng `RAISERROR` cũng không được nhận ra.

### Dòng 109–121 — `strip_comments()` và `norm()`: chuẩn hóa trước khi so

```python
def strip_comments(sql: str) -> str:
    # ◄ Bỏ chú thích khối /* ... */. Dấu `?` làm phép tìm dừng ở */ gần nhất.
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    return re.sub(r"--[^\n]*", " ", sql)    # ◄ bỏ chú thích từ -- tới hết dòng


def norm(kind: str, raw: str) -> str:
    parts = [p.strip().strip("[]") for p in raw.split(".")]    # ◄ tách theo dấu chấm, bỏ khoảng trắng và ngoặc vuông
    if kind in SCHEMA_SCOPED:    # ◄ loại có schema
        parts = parts[-2:]                      # bỏ tên CSDL đứng trước (CSDL.dbo.Users)
        if len(parts) == 1:    # ◄ viết thiếu schema thì SQL Server thường hiểu là dbo
            parts = ["dbo"] + parts
        return ".".join(parts).lower()    # ◄ ghép lại, đổi thành chữ thường
    return parts[-1].lower()    # ◄ chỉ mục, ràng buộc, schema: chỉ lấy tên cuối
```

Nhờ vậy `[dbo].[Users]`, `Users`, `DBO.USERS` và `DucQuanApp.dbo.Users` đều thành `dbo.users`. Việc bỏ chú thích không phân biệt chuỗi: dấu `--` nằm trong một chuỗi SQL cũng làm phần sau của dòng đó bị bỏ.

### Dòng 124–135 — `scan()`: rút đối tượng và mã lỗi từ một tệp SQL

```python
def scan(sql: str):
    """Trả về (danh sách (kind, tên chuẩn hóa, tên gốc), tập mã lỗi THROW)."""
    sql = strip_comments(sql)    # ◄ tránh nhận nhầm câu CREATE nằm trong chú thích
    found = []
    for kind, pattern in PATTERNS:    # ◄ thử từng loại đối tượng
        for match in pattern.finditer(sql):    # ◄ finditer: duyệt mọi chỗ khớp
            raw = match.group(1)    # ◄ tên đúng như người viết đã gõ
            # ◄ Bảng tạm (#) và biến bảng (@) chỉ sống trong phiên, không thể trùng với bảng thật.
            if raw.startswith(("#", "@")):      # bảng tạm / biến bảng
                continue
            found.append((kind, norm(kind, raw), raw.strip()))    # ◄ giữ cả tên chuẩn hóa để so và tên gốc để in
    codes = {int(c) for c in THROW_RE.findall(sql)}    # ◄ tập hợp nên mã lặp lại chỉ tính một lần
    return found, codes    # ◄ trả về hai phần: đối tượng và mã lỗi
```

### Dòng 138–166 — `modifications()`: các lệnh sửa/xóa đối tượng

```python
def modifications(sql: str):
    """Các lệnh sửa/xóa đối tượng trong script: danh sách (lệnh, kind, tên chuẩn hóa, tên gốc).

    Nhận: ALTER/DROP TABLE|PROCEDURE|VIEW|FUNCTION|TRIGGER (DROP kèm cả danh sách tên), TRUNCATE TABLE, và
    CREATE/DROP INDEX ... ON <bảng> (tính là sửa bảng đó).
    """
    sql = strip_comments(sql)    # ◄ lệnh nằm trong chú thích không tính
    found = []

    def add(action, kind, raw):    # ◄ hàm con dùng chung cho ba chỗ thêm kết quả bên dưới
        if not raw.startswith(("#", "@")):                      # bảng tạm / biến bảng
            found.append((action, kind, norm(kind, raw), raw.strip()))    # ◄ giữ cả tên chuẩn hóa để so và tên gốc để in

    for match in MODIFY_RE.finditer(sql):    # ◄ duyệt mọi lệnh ALTER/DROP/TRUNCATE trong tệp
        action, kind = match.group(1).upper(), match.group(2).upper()    # ◄ lệnh và loại đổi thành chữ hoa
        # ◄ Đoạn ngay trước chữ ALTER kết thúc bằng "OR", tức là câu CREATE OR ALTER.
        if re.search(r"\bOR\s+$", sql[:match.start()]):       # CREATE OR ALTER ...: scan() đã xét
            continue
        kind = "PROCEDURE" if kind.startswith("PROC") else kind    # ◄ PROC và PROCEDURE là một, đổi về tên khóa dùng trong BASELINE
        add(action, kind, match.group(3))    # ◄ tên đầu tiên của lệnh
        position = match.end()    # ◄ vị trí ngay sau tên vừa đọc
        while action == "DROP":                                 # các tên còn lại của DROP TABLE dbo.A, dbo.B
            more = NEXT_NAME_RE.match(sql, position)    # ◄ match(sql, vị trí): chỉ khớp nếu dấu phẩy đứng ĐÚNG tại vị trí đó
            if more is None:    # ◄ không còn ", tên" nào nữa
                break
            add(action, kind, more.group(1))
            position = more.end()    # ◄ nhích tới sau tên vừa đọc để tìm tên kế tiếp
    for match in INDEX_ON_RE.finditer(sql):    # ◄ lượt thứ hai: lệnh tạo/xóa chỉ mục
        add(f"{match.group(1).upper()} INDEX ON", "TABLE", match.group(2))    # ◄ ghi là sửa BẢNG đứng sau chữ ON, ví dụ ("CREATE INDEX ON", "TABLE", "dbo.users", ...)
    return found
```

`CREATE OR ALTER PROCEDURE` bị bỏ qua ở đây vì `scan()` đã coi nó là một câu tạo đối tượng và so với `BASELINE` rồi.

Vòng `while` chỉ chạy với `DROP`, vì chỉ lệnh này nhận danh sách tên. Ví dụ `DROP TABLE dbo.KhoTam, dbo.UserOTP;` cho hai kết quả; kết quả thứ hai trùng tên bảng của mẫu nên `main()` báo LỖI.

Kết quả của lệnh chỉ mục mang loại `TABLE` và tên bảng, không mang tên chỉ mục. `main()` chỉ báo LỖI khi tên đó nằm trong `BASELINE["TABLE"]`, nên `CREATE INDEX IX_KhoHang_Ma ON dbo.KhoHang(Ma)` trên bảng của chính module đi qua bình thường.

### Dòng 169–172 — `module_of()`: tên module từ tên tệp

```python
def module_of(path: Path) -> str:
    """Tên module từ tên tệp NNN_<module>_<mô tả>.sql (vd 010_inventory_tables.sql -> inventory)."""
    parts = path.stem.split("_")    # ◄ "010_inventory_tables" -> ["010", "inventory", "tables"]
    # ◄ Đúng quy ước NNN_<module>_<mô tả> thì lấy phần giữa; sai quy ước thì coi cả tên tệp là module.
    return parts[1].lower() if len(parts) > 2 and parts[0].isdigit() else path.stem.lower()
```

Đặt tên tệp sai quy ước, ví dụ `011_inventory.sql` (thiếu phần mô tả), sẽ bị coi là module riêng tên `011_inventory`. Nếu nó dùng chung mã lỗi với `010_inventory_tables.sql`, script báo nhầm là "nhiều module dùng chung mã".

### Dòng 175–197 — `collect_sources()`: gom SQL đã có

```python
def collect_sources(root: Path, migrations: Path, include_readme: bool):
    """Các nguồn SQL 'đã có' (ngoài thư mục migration)."""
    sources = []    # ◄ danh sách (đường dẫn, nội dung)
    for path in root.rglob("*"):    # ◄ duyệt mọi tệp của dự án
        if not path.is_file():
            continue    # ◄ bỏ qua thư mục
        # Xét đường dẫn TRONG dự án. So cả đường dẫn tuyệt đối thì dự án nằm dưới một thư mục tên ".claude"
        # (ví dụ git worktree) sẽ bị bỏ qua toàn bộ mà không có lời báo nào.
        parts = path.relative_to(root).parts    # ◄ các phần của đường dẫn tính từ gốc dự án
        if ".git" in parts or any(part.startswith(".venv") for part in parts):    # ◄ bỏ kho git và mọi môi trường ảo: .venv, .venv_source, .venv_update...
            continue
        # ◄ Bỏ chính thư mục migration đang soát, bỏ skill và bản skill tạm.
        if migrations in path.parents or ".claude" in parts or "_claude_skill_setup" in parts:
            continue
        if path.suffix.lower() == ".sql":    # ◄ mọi tệp .sql, ví dụ docs/database/*.sql
            sources.append((path, path.read_text(encoding="utf-8", errors="replace")))
        # ◄ Mã Python cũng có thể tạo bảng/procedure; bỏ qua thư mục tests.
        elif path.suffix.lower() == ".py" and "tests" not in parts:
            text = path.read_text(encoding="utf-8", errors="replace")
            if re.search(r"\bCREATE\s+(TABLE|(OR\s+ALTER\s+)?PROC)", text, re.I):    # ◄ chỉ giữ tệp .py thật sự có câu CREATE TABLE/PROC
                sources.append((path, text))
        # ◄ README chỉ được đọc khi lập BASELINE.
        elif include_readme and path.name.lower() == "readme.md":
            text = path.read_text(encoding="utf-8", errors="replace")
            sources.append((path, "\n".join(SQL_BLOCK_RE.findall(text))))    # ◄ ghép mọi khối SQL trong README thành một văn bản
    return sources
```

Biến `parts` chỉ gồm phần đường dẫn **bên trong** dự án, và mọi phép xét tên thư mục (`.git`, `.venv*`, `.claude`, `tests`) đều dùng nó. Vì vậy dự án nằm dưới một thư mục cha tên `.claude` (ví dụ git worktree do Claude Code tạo ở `.claude/worktrees/...`) hay tên `tests` vẫn được đọc đầy đủ. Đã thử cả hai trường hợp: tệp `.sql` và `.py` bên trong đều được đem ra so.

### Dòng 200–212 — `dump_baseline()`: in danh sách để cập nhật skill

```python
def dump_baseline(root: Path) -> int:
    objects, codes = defaultdict(set), set()    # ◄ mỗi loại một tập tên; tập mã lỗi
    # ◄ root / "__none__" là thư mục không có thật, nên không tệp nào bị loại vì là migration.
    for _path, text in collect_sources(root, root / "__none__", include_readme=True):
        found, found_codes = scan(text)    # ◄ đọc từng nguồn
        for kind, name, _raw in found:
            objects[kind].add(name)    # ◄ gộp tên, tự bỏ trùng
        codes |= found_codes    # ◄ gộp mã lỗi
    for kind in sorted(objects):    # ◄ in theo thứ tự chữ cái cho dễ so với bản cũ
        print(f"{kind}: {sorted(objects[kind])}")
    print(f"CODES: {sorted(codes)}")
    # ◄ Kết quả cần người đọc lại: có thể dính tên giả và thiếu mã chỉ khai báo phía Python.
    print("Lưu ý: bỏ các tên nhận nhầm từ chú thích (vd 'dbo.phải'); thêm các mã chỉ có trong ERRORS.")
    # ◄ script không tự sửa chính nó
    print("\nChép các tập hợp trên vào BASELINE / BASELINE_CONSTRAINTS / BASELINE_CODES ở đầu script.")
    return 0    # ◄ chế độ này luôn thoát 0
```

### Dòng 215–227 — `live_check()` phần 1: gom tên cần hỏi CSDL thật

```python
def live_check(migration_files) -> str:    # ◄ nhận danh sách tệp migration, trả về một đoạn SQL
    rows = []    # ◄ mỗi phần tử là một dòng VALUES
    for path in migration_files:
        found, _ = scan(path.read_text(encoding="utf-8", errors="replace"))    # ◄ `_` : không dùng tới mã lỗi
        for kind, name, raw in found:
            # ◄ OBJECT_ID() không tìm được chỉ mục, schema, kiểu dữ liệu; bảng AppSchemaMigrations thì được phép có sẵn.
            if kind in ("INDEX", "SCHEMA", "TYPE") or name in ALLOWED_NEW_INFRA:
                continue
            # ◄ Bỏ ngoặc vuông nhưng giữ nguyên hoa/thường để người đọc dễ nhận ra.
            clean = ".".join(part.strip().strip("[]") for part in raw.split("."))
            obj = clean if "." in clean else f"dbo.{clean}"    # ◄ thiếu schema thì thêm dbo
            # ◄ N'...' là chuỗi Unicode của SQL Server. path.stem đóng vai mã migration (MigrationId).
            rows.append(f"(N'{obj}', N'{kind}', N'{path.stem}')")
    if not rows:    # ◄ migration chỉ có lệnh khác, ví dụ INSERT
        return "-- Không có đối tượng nào để kiểm tra."
    values = ",\n    ".join(sorted(set(rows)))    # ◄ set() bỏ dòng trùng, sorted() cho thứ tự ổn định
```

### Dòng 228–250 — `live_check()` phần 2: câu SQL được in ra

```python
    # ◄ Chuỗi f-string nhiều dòng: toàn bộ phần dưới là SQL, chỉ {values} được Python điền vào.
    return f"""-- Chạy trên CSDL đích TRƯỚC khi chạy migration. Dòng nào có Status = 'XUNG ĐỘT' thì dừng lại.
SET NOCOUNT ON;    -- ◄ không in "(n rows affected)"
IF OBJECT_ID(N'tempdb..#Objects') IS NOT NULL DROP TABLE #Objects;    -- ◄ xóa bảng tạm còn lại từ lần chạy trước trong cùng cửa sổ SSMS
-- ◄ bảng tạm chứa danh sách tên sắp tạo
CREATE TABLE #Objects (ObjectName NVARCHAR(400), Kind NVARCHAR(40), MigrationId NVARCHAR(200));
INSERT #Objects (ObjectName, Kind, MigrationId) VALUES
    {values};    -- ◄ Python điền các dòng (tên, loại, migration) vào đây
IF OBJECT_ID(N'dbo.AppSchemaMigrations', N'U') IS NULL    -- ◄ CSDL chưa có bảng ghi nhận migration
    SELECT o.ObjectName, o.Kind, o.MigrationId, s.type_desc AS ExistingType,    -- ◄ thì mọi đối tượng trùng tên đều là xung đột
           N'XUNG ĐỘT: đã tồn tại trước khi có bảng AppSchemaMigrations' AS Status
    FROM #Objects AS o JOIN sys.objects AS s ON s.object_id = OBJECT_ID(o.ObjectName);    -- ◄ JOIN chỉ giữ tên ĐÃ tồn tại trong CSDL
ELSE
    -- Một đối tượng có thể nằm trong nhiều migration (tệp sau sửa bằng CREATE OR ALTER): chỉ cần MỘT trong
    -- các migration đó đã được ghi nhận thì đối tượng là do migration tạo ra.
    SELECT o.ObjectName, o.Kind, o.MigrationId, s.type_desc AS ExistingType,    -- ◄ trường hợp CSDL đã có bảng ghi nhận
           -- ◄ o2 là mọi dòng cùng tên đối tượng, tức mọi migration có định nghĩa đối tượng này
           CASE WHEN EXISTS (SELECT 1 FROM #Objects AS o2
                             JOIN dbo.AppSchemaMigrations AS m ON m.MigrationId = o2.MigrationId    -- ◄ JOIN chỉ giữ migration đã được ghi nhận
                             WHERE o2.ObjectName = o.ObjectName)
                THEN N'OK: do migration tạo'    -- ◄ có ít nhất một migration đã ghi nhận: chạy tiếp là an toàn
                ELSE N'XUNG ĐỘT: đã tồn tại nhưng migration chưa ghi nhận' END AS Status    -- ◄ không migration nào nhận: do người khác tạo
    FROM #Objects AS o
    JOIN sys.objects AS s ON s.object_id = OBJECT_ID(o.ObjectName);    -- ◄ chỉ giữ tên đã tồn tại trong CSDL
DROP TABLE #Objects;    -- ◄ dọn bảng tạm
-- Không có dòng nào = chưa có đối tượng trùng tên: an toàn để chạy migration."""
```

Đoạn SQL này chỉ đọc danh mục hệ thống và tạo một bảng tạm trong `tempdb`; nó không sửa CSDL của bạn.

**Vì sao xét mọi migration cùng định nghĩa một đối tượng.** Ví dụ `010_inventory_procs.sql` tạo `usp_Inventory_List`, sau đó `012_inventory_fix.sql` sửa lại bằng `CREATE OR ALTER`. Khi `010` đã chạy còn `012` chưa, kết quả có hai dòng cho cùng procedure và cả hai đều là `OK: do migration tạo`, vì `010` đã được ghi nhận. Nếu xét riêng từng cặp (đối tượng, tệp), dòng của `012` sẽ bị báo XUNG ĐỘT sai.

### Dòng 254–261 — `_utf8_console()`: in tiếng Việt ra console

```python
def _utf8_console() -> None:
    """Console Windows mặc định cp1252/cp437: chuyển sang UTF-8 để in được tiếng Việt."""
    for stream in (sys.stdout, sys.stderr):    # ◄ luồng in thường và luồng in lỗi
        if hasattr(stream, "reconfigure"):    # ◄ chỉ đổi được khi luồng có hàm reconfigure
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")    # ◄ chuyển sang UTF-8; ký tự lạ thành dấu hỏi thay vì gây lỗi
            except (OSError, ValueError):    # ◄ không đổi được thì chạy tiếp
                pass
```

### Dòng 263–282 — `main()` phần 1: tham số và các chế độ phụ

```python
def main() -> int:
    _utf8_console()
    parser = argparse.ArgumentParser(description="Kiểm tra xung đột SQL của migration mới")
    parser.add_argument("--root", default=".", help="Thư mục gốc dự án")    # ◄ run_checks.py truyền thư mục dự án qua tham số này
    # ◄ Đổi được nếu app để migration ở nơi khác.
    parser.add_argument("--migrations", default="assets/sql/migrations", help="Thư mục migration (tính từ root)")
    parser.add_argument("--live-check", action="store_true")    # ◄ chỉ in câu SQL
    parser.add_argument("--dump-baseline", action="store_true")    # ◄ chỉ in danh sách đối tượng
    args = parser.parse_args()

    root = Path(args.root).resolve()    # ◄ đường dẫn tuyệt đối
    if args.dump_baseline:    # ◄ chế độ này không cần thư mục migration
        return dump_baseline(root)
    migrations = (root / args.migrations).resolve()    # ◄ thư mục chứa các tệp SQL mới
    files = sorted(migrations.glob("*.sql")) if migrations.is_dir() else []    # ◄ sắp theo tên, tức theo số thứ tự NNN
    if not files:    # ◄ dự án chưa có nghiệp vụ SQL riêng
        print(f"Không có migration nào trong {migrations} - bỏ qua.")
        return 0    # ◄ không có gì để soát thì coi là đạt
    if args.live_check:    # ◄ chế độ in câu SQL
        print(live_check(files))
        return 0    # ◄ không kiểm tra xung đột tĩnh trong chế độ này
```

### Dòng 284–293 — `main()` phần 2: lập danh sách "đã có" trong dự án

```python
    errors, warnings = [], []    # ◄ errors làm script thất bại; warnings chỉ để xem
    # ◄ khóa là cặp (loại, tên)
    existing = defaultdict(set)              # (kind, name) -> nơi định nghĩa (ngoài migration)
    existing_codes = defaultdict(set)    # ◄ mã lỗi -> các tệp đang dùng
    # ◄ Không đọc README: khối SQL trong đó có thể chỉ là ví dụ.
    for path, text in collect_sources(root, migrations, include_readme=False):
        found, codes = scan(text)
        rel = path.relative_to(root)    # ◄ đường dẫn ngắn, tính từ gốc dự án, để in
        for kind, name, _raw in found:
            existing[(kind, name)].add(str(rel))    # ◄ ghi lại nơi định nghĩa
        for code in codes:
            existing_codes[code].add(str(rel))    # ◄ ghi lại nơi dùng mã
```

### Dòng 295–326 — `main()` phần 3: so từng đối tượng của migration

```python
    defined = defaultdict(list)              # (kind, name) -> [tệp migration]    # ◄ dùng để phát hiện hai migration tạo cùng tên
    code_modules = defaultdict(set)    # ◄ mã lỗi -> các module dùng nó
    module_codes = defaultdict(set)    # ◄ module -> các mã nó dùng, để in tổng kết
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        found, codes = scan(text)
        module = module_of(path)    # ◄ tên module lấy từ tên tệp
        for kind, name, raw in found:
            defined[(kind, name)].append(path.name)    # ◄ ghi nhận trước khi xét, để bước sau so các tệp với nhau
            if name in ALLOWED_NEW_INFRA:    # ◄ bảng ghi nhận migration được phép xuất hiện ở mọi tệp
                continue
            if name in BASELINE.get(kind, set()):    # ◄ trùng đối tượng của mẫu: lỗi nặng nhất
                # ◄ Thông báo kèm luôn cách sửa, để Claude hoặc người đọc biết phải làm gì.
                errors.append(f"{path.name}: {kind} '{raw}' trùng với đối tượng có sẵn của mẫu -> đổi tên "
                              f"(thêm tiền tố module) và KHÔNG sửa đối tượng của mẫu.")
            elif (kind, name) in existing:    # ◄ elif: đã báo trùng mẫu thì không báo thêm lần nữa
                errors.append(f"{path.name}: {kind} '{raw}' đã được định nghĩa ở "
                              f"{', '.join(sorted(existing[(kind, name)]))} -> đổi tên.")
            if kind == "TABLE":    # ◄ quy ước tên bảng
                short = name.split(".")[-1]    # ◄ bỏ phần "dbo."
                if any(short.startswith(p.lower()) for p in RESERVED_TABLE_PREFIXES):    # ◄ bắt đầu bằng user, auth hoặc app
                    warnings.append(f"{path.name}: bảng '{raw}' dùng tiền tố dành cho mẫu "
                                    f"({'/'.join(RESERVED_TABLE_PREFIXES)}) -> nên dùng tên module làm tiền tố.")
            if kind == "PROCEDURE":    # ◄ quy ước tên procedure
                short = name.split(".")[-1]
                if not short.startswith("usp_"):    # ◄ thiếu tiền tố usp_
                    warnings.append(f"{path.name}: procedure '{raw}' nên đặt tên usp_<Module>_<Hành động>.")
                elif short.startswith("usp_user_"):    # ◄ đúng tiền tố nhưng lấn vào nhóm procedure tài khoản của mẫu
                    warnings.append(f"{path.name}: procedure '{raw}' dùng tiền tố usp_User_ của mẫu.")
        for action, kind, name, raw in modifications(text):    # ◄ lượt xét thứ hai: các lệnh sửa/xóa trong cùng tệp
            if name in BASELINE.get(kind, set()) and name not in ALLOWED_NEW_INFRA:    # ◄ chỉ báo khi đối tượng là của mẫu; sửa bảng của chính module thì được
                errors.append(f"{path.name}: {action} {kind} '{raw}' sửa/xóa đối tượng có sẵn của mẫu -> không được. "
                              f"Tạo bảng/procedure riêng của module (bảng mới tham chiếu bằng khóa ngoại).")
```

Trùng tên và sửa/xóa đối tượng của mẫu là **LỖI**, sai quy ước đặt tên là **CẢNH BÁO**. Muốn thêm thông tin cho người dùng, module tạo bảng riêng có khóa ngoại tới `dbo.Users`, không thêm cột vào bảng của mẫu. Chỉ LỖI làm mã thoát thành 1.

### Dòng 327–339 — `main()` phần 4: ghi nhận migration và mã lỗi

```python
        # ◄ Tệp có tạo bảng mà cả tệp không nhắc tới AppSchemaMigrations: có thể quên ghi nhận đã chạy.
        if any(k == "TABLE" for k, _n, _r in found) and "AppSchemaMigrations" not in text:
            warnings.append(f"{path.name}: tạo bảng nhưng không ghi vào dbo.AppSchemaMigrations "
                            f"(xem mẫu migration trong references/database.md).")
        for code in codes:    # ◄ xét từng mã trong câu THROW
            if code in SHARED_CODES:    # ◄ mã dùng chung thì bỏ qua
                continue
            if code in TEMPLATE_CODE_RANGE or code in BASELINE["CODES"]:    # ◄ nằm trong dải của mẫu
                errors.append(f"{path.name}: mã lỗi {code} thuộc dải 50000-52099 của mẫu -> dùng khối mã của module "
                              f"(mỗi module một khối 100 mã, từ 52100).")
            elif code in existing_codes:    # ◄ mã ngoài dải nhưng tệp khác trong dự án đã dùng
                errors.append(f"{path.name}: mã lỗi {code} đã dùng ở {', '.join(sorted(existing_codes[code]))}.")
            code_modules[code].add(module)    # ◄ vẫn ghi lại để so giữa các module
            module_codes[module].add(code)    # ◄ để in tổng kết theo module
```

### Dòng 341–357 — `main()` phần 5: so giữa các migration và với phía Python

```python
    for (kind, name), where in defined.items():
        if len(where) > 1 and name not in ALLOWED_NEW_INFRA:    # ◄ cùng một tên xuất hiện nhiều lần
            message = f"{kind} '{name}' được định nghĩa ở nhiều tệp: {', '.join(where)}"
            if kind in ("PROCEDURE", "VIEW", "FUNCTION", "TRIGGER", "INDEX"):    # ◄ các loại có thể được sửa lại hợp lệ ở tệp sau
                # ◄ nên chỉ cảnh báo
                warnings.append(message + " (hợp lệ nếu tệp sau là bản sửa bằng CREATE OR ALTER).")
            else:
                errors.append(message)    # ◄ bảng, ràng buộc... tạo hai lần là lỗi
    for code, modules in code_modules.items():
        if len(modules) > 1:    # ◄ hai module chung một mã: phần mềm không biết hiện câu nào
            errors.append(f"Mã lỗi {code} được dùng bởi nhiều module: {', '.join(sorted(modules))}.")

    service = root / "src" / "services" / "database_service.py"    # ◄ nơi khai báo câu thông báo cho từng mã
    if service.exists():
        # ◄ Lấy mọi số đứng đầu dòng dạng "52100: (" trong tệp này, coi là mã đã khai báo.
        declared = {int(c) for c in PY_ERRORS_RE.findall(service.read_text(encoding="utf-8", errors="replace"))}
        missing = sorted(c for c in code_modules if c not in declared)    # ◄ mã dùng trong SQL nhưng Python chưa biết
        if missing:
            # ◄ nhắc bổ sung vào ERRORS
            warnings.append(f"Mã lỗi chưa khai báo trong ERRORS (src/services/database_service.py): {missing}")
```

Mã chưa khai báo trong `ERRORS` không có câu thông báo riêng cho người dùng, nên cảnh báo cuối này nên được xử lý dù không chặn kết quả.

### Dòng 359–371 — `main()` phần 6: in kết quả

```python
    print(f"Đã kiểm tra {len(files)} tệp migration trong {migrations.relative_to(root)}")    # ◄ số tệp đã soát
    for module in sorted(module_codes):    # ◄ danh sách mã theo module, giúp chọn khối mã cho module tiếp theo
        print(f"  module {module}: mã lỗi {sorted(module_codes[module])}")
    for warning in warnings:    # ◄ cảnh báo in trước
        print(f"CẢNH BÁO: {warning}")
    for error in errors:    # ◄ lỗi in sau để dễ thấy
        print(f"LỖI: {error}")
    print("KẾT QUẢ: " + ("CÓ XUNG ĐỘT" if errors else "OK - không xung đột"))    # ◄ dòng cần tìm: phải là "OK - không xung đột"
    return 1 if errors else 0    # ◄ mã thoát 1 làm run_checks.py báo LỖI


if __name__ == "__main__":    # ◄ chỉ chạy khi gọi trực tiếp
    sys.exit(main())    # ◄ trả mã thoát
```

**Tóm tắt luồng chạy**
- Đọc tham số; `--dump-baseline` và `--live-check` in kết quả rồi thoát ngay.
- Gom tên và mã lỗi đã có từ `.sql` và `.py` của dự án.
- Với từng migration: `scan()` rút tên và mã, so với `BASELINE`, với dự án, rồi soát quy ước đặt tên; `modifications()` tìm lệnh sửa/xóa (ALTER, DROP, TRUNCATE, chỉ mục) nhắm vào đối tượng của mẫu.
- So các migration với nhau; so mã lỗi với `ERRORS` trong `src/services/database_service.py`.
- In CẢNH BÁO, LỖI, KẾT QUẢ; thoát 1 nếu có LỖI.

**Lưu ý khi sửa tệp này**
- Mẫu có bảng hoặc procedure mới thì cập nhật `BASELINE*`; tên phải viết thường, vì `norm()` luôn trả chữ thường.
- `OK` nghĩa là không trùng tên trong phạm vi tệp của dự án và không có lệnh sửa/xóa nào mà `MODIFY_RE`, `INDEX_ON_RE` nhận ra nhắm vào đối tượng của mẫu. Đối tượng do người khác tạo thẳng trên CSDL thật chỉ được phát hiện bằng `--live-check`.
- Đổi dải mã của mẫu thì sửa cả `TEMPLATE_CODE_RANGE`, câu báo lỗi ở dòng 334–335 và `references/database.md` của skill.

---

## `.claude/skills/python-windows-app-template/scripts/template_changes.py`

**Vai trò.** Script trả lời câu hỏi "từ commit X tới nay mẫu đã đổi gì?" bằng danh sách commit, danh sách tệp và phần diff đã lọc. Claude chạy nó trong hai quy trình: cập nhật skill (X là commit ghi trong `SKILL.md`) và cập nhật app cũ theo mẫu (X là commit trong `TEMPLATE_VERSION.txt`). Nhờ đó Claude chỉ đọc phần thay đổi. Script chỉ đọc và in, không sửa tệp nào của dự án.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–18 | Cách dùng, những gì bị bỏ qua và được in |
| Import, hằng số | 19–30 | Nguồn mẫu, danh sách loại trừ |
| `git()` | 33–35 | Chạy một lệnh git và lấy kết quả |
| `_utf8_console()` | 39–46 | In được tiếng Việt |
| `main()` | 48–58 | Gọi `report()`, in lời báo khi git lỗi |
| `report()` | 61–103 | Đọc tham số, lấy kho mẫu, so commit, in kết quả |

### Dòng 1–18 — Docstring: cách dùng

```python
#!/usr/bin/env python3
# ◄ Docstring: bốn lệnh mẫu và những phần bị bỏ qua.
"""
Liệt kê những gì dự án mẫu đã thay đổi kể từ commit mà skill được tóm tắt, để cập nhật skill
mà KHÔNG phải đọc lại toàn bộ dự án.

Ví dụ:
    python template_changes.py --since a42c35f7a98ea57f1ae9a18a23afcc90b7b556a8
    python template_changes.py --since a42c35f --source "D:/8. Project/Template-Windows-App-Python"
    python template_changes.py --since a42c35f --stat-only        # chỉ danh sách tệp
    python template_changes.py --since <commit trong TEMPLATE_VERSION.txt của app>   # cập nhật app đã tạo

Bỏ qua chính skill (.claude/), CLAUDE.md và docs/HUONG_DAN_CLAUDE.md để không tự kích hoạt cập nhật skill.
Bỏ qua docs/giai_thich_ma_nguon (giải thích từng dòng mã, hàng chục nghìn dòng, đổi theo mọi lần sửa mã) và
báo cáo rà soát của mẫu: chúng không chứa quy ước nào mà mã nguồn không có.

In ra: commit mới nhất, danh sách commit, thống kê tệp đổi, và diff đã lọc
(bỏ ảnh/nhị phân, __pycache__, README ảnh minh họa; diff mỗi tệp cắt ở --max-lines dòng).
"""
```

### Dòng 19–30 — Import và danh sách loại trừ

```python
import argparse    # ◄ đọc tham số dòng lệnh
import os    # ◄ phân biệt thư mục với URL, nối đường dẫn
import subprocess    # ◄ chạy git
import sys    # ◄ luồng in và mã thoát
import tempfile    # ◄ nơi clone tạm

DEFAULT_SOURCE = "https://github.com/NguyenDucQuan12/Template-Windows-App-Python.git"    # ◄ cùng địa chỉ với new_app.py
# ◄ Cú pháp ":(exclude)..." của git: loại các đường dẫn này khỏi kết quả. Gồm ảnh, tệp biên dịch, chính skill, tài liệu Claude, bộ giải thích từng dòng và báo cáo rà soát.
EXCLUDES = [":(exclude)assets/images", ":(exclude)assets/github", ":(exclude)*.pyc",
            ":(exclude)*/__pycache__/*", ":(exclude)*.png", ":(exclude)*.jpg", ":(exclude)*.gif",
            ":(exclude)*.ico", ":(exclude).claude", ":(exclude)_claude_skill_setup", ":(exclude)CLAUDE.md",
            ":(exclude)docs/HUONG_DAN_CLAUDE.md", ":(exclude)docs/giai_thich_ma_nguon",
            ":(exclude)docs/BAO_CAO_RA_SOAT_LOI_VAN_HANH.md"]
```

Loại `.claude` và `CLAUDE.md` để tránh vòng lặp: cập nhật skill tạo ra một commit mới, nếu tính cả commit đó thì lần sau lại thấy "có thay đổi". Mặt trái là khi cập nhật một app cũ, script không báo rằng bản skill trong app cũng đã cũ; muốn có skill mới phải chép riêng thư mục `.claude/skills`.

Loại `docs/giai_thich_ma_nguon` và báo cáo rà soát vì lý do khác: bộ giải thích từng dòng dài hàng chục nghìn dòng và đổi theo mọi lần sửa mã. Đưa vào diff thì Claude phải đọc rất nhiều mà không biết thêm quy ước nào. Hai mục này cũng là hai mục mà `new_app.py` không chép sang app mới (`TEMPLATE_ONLY_DOCS`).

### Dòng 33–35 — `git()`: chạy lệnh git

```python
def git(args, cwd):    # ◄ args là phần sau chữ "git"; cwd là thư mục kho
    # ◄ check=True: git báo lỗi thì ném CalledProcessError. `*args` trải danh sách thành từng tham số.
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True, encoding="utf-8", errors="replace").stdout    # ◄ ép đọc kết quả bằng UTF-8 vì diff có tiếng Việt; Windows mặc định dùng bảng mã khác
```

Thông báo lỗi của git bị giữ lại trong `stderr` của `CalledProcessError`, không in ngay. `main()` bắt lỗi này và in thông báo đó ra.

### Dòng 39–46 — `_utf8_console()`: in tiếng Việt ra console

```python
def _utf8_console() -> None:
    """Console Windows mặc định cp1252/cp437: chuyển sang UTF-8 để in được tiếng Việt."""
    for stream in (sys.stdout, sys.stderr):    # ◄ luồng in thường và luồng in lỗi
        if hasattr(stream, "reconfigure"):    # ◄ chỉ đổi được khi luồng có hàm reconfigure
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")    # ◄ chuyển sang UTF-8; ký tự lạ thành dấu hỏi thay vì gây lỗi
            except (OSError, ValueError):    # ◄ không đổi được thì chạy tiếp
                pass
```

### Dòng 48–58 — `main()`: chạy `report()` và báo lỗi của git

```python
def main() -> int:
    _utf8_console()    # ◄ gọi trước mọi lệnh in
    try:
        return report()    # ◄ toàn bộ công việc nằm trong report(); trả nguyên mã thoát của nó
    except FileNotFoundError:    # ◄ máy chưa cài git, hoặc git không có trong PATH
        print("LỖI: không tìm thấy lệnh git. Cài Git for Windows rồi chạy lại.")
    except subprocess.CalledProcessError as exc:    # ◄ bất kỳ lệnh git nào bên trong thất bại
        # git() giữ lại lời báo của git; không in ra thì chỉ còn "exit status 128", không biết vì sao
        # (mất mạng, sai --source, hay commit --since không có trong kho)
        # ◄ cmd[:3]: ba phần đầu của lệnh, đủ để biết lệnh nào hỏng. stderr: lời báo của git.
        print(f"LỖI: lệnh git thất bại: {' '.join(str(part) for part in exc.cmd[:3])} ...\n{(exc.stderr or '').strip()}")
    return 1    # ◄ tới đây nghĩa là đã có lỗi
```

Ví dụ `--since` là commit không có trong kho: script in `LỖI: lệnh git thất bại: git -c core.quotepath=false ...` và ngay dưới là lời báo của git về commit đó, rồi thoát mã 1. Thường gặp khi kho mẫu trên máy chưa `git pull`, hoặc gõ nhầm mã.

### Dòng 61–67 — `report()` phần 1: tham số

```python
def report() -> int:    # ◄ phần việc chính, tách khỏi main() để main() chỉ lo bắt lỗi
    parser = argparse.ArgumentParser()
    # ◄ Bắt buộc: mốc để so. Mã rút gọn như a42c35f cũng được.
    parser.add_argument("--since", required=True, help="Commit đã dùng để tóm tắt skill")
    # ◄ Mặc định lấy từ GitHub; "--source ." khi đang đứng trong kho mẫu.
    parser.add_argument("--source", default=DEFAULT_SOURCE, help="URL git hoặc thư mục mẫu (có .git)")
    # ◄ Tệp đổi quá nhiều thì chỉ in phần đầu, tránh tốn token.
    parser.add_argument("--max-lines", type=int, default=400, help="Số dòng diff tối đa mỗi tệp")
    parser.add_argument("--stat-only", action="store_true")    # ◄ chỉ xem danh sách, không in diff
    args = parser.parse_args()    # ◄ đọc dòng lệnh
```

### Dòng 69–80 — `report()` phần 2: lấy kho mẫu và so commit

```python
    with tempfile.TemporaryDirectory() as tmp:    # ◄ thư mục tạm, tự xóa khi xong
        if os.path.isdir(args.source):    # ◄ nguồn là thư mục trên máy
            repo = args.source    # ◄ dùng thẳng kho đó, không chép
        else:
            repo = os.path.join(tmp, "tpl")    # ◄ nguồn là URL: clone vào thư mục tạm
            # ◄ --filter=blob:none: tải đủ lịch sử commit nhưng chưa tải nội dung tệp; git tự tải nội dung khi diff cần.
            git(["clone", "-q", "--filter=blob:none", args.source, repo], cwd=tmp)

        head = git(["rev-parse", "HEAD"], repo).strip()    # ◄ commit mới nhất của kho
        print(f"COMMIT MỚI NHẤT: {head}")    # ◄ ghi lại để cập nhật mốc sau khi xong việc
        # ◄ So hai chiều để mã rút gọn vẫn khớp mã đầy đủ.
        if head.startswith(args.since) or args.since.startswith(head):
            print("Không có thay đổi - skill đang khớp với mẫu.")
            return 0    # ◄ không có gì mới
```

Không dùng `--depth 1` như `new_app.py`, vì ở đây cần lịch sử để git tìm được commit `--since`.

Khi `--source` là thư mục trên máy, "mới nhất" là commit mà kho đó đang đứng. Script không tự `git pull`, và thay đổi chưa commit không được tính.

### Dòng 82–95 — `report()` phần 3: danh sách commit và tệp

```python
        # -z + quotepath=false: tên tệp có dấu cách hoặc chữ có dấu vẫn giữ nguyên (không bị cắt, không bị bọc nháy)
        # ◄ -z: các tên cách nhau bằng ký tự \0 thay vì xuống dòng. "--" ngăn phần commit với phần đường dẫn. `if name` bỏ mục rỗng ở cuối.
        files = [name for name in git(["-c", "core.quotepath=false", "diff", "--name-only", "-z", args.since, "HEAD",
                                       "--", ".", *EXCLUDES], repo).split("\0") if name]
        if not files:    # ◄ có commit mới nhưng chỉ đụng phần đã loại trừ
            print("Chỉ có thay đổi ở skill/tài liệu Claude - code mẫu không đổi, skill đang khớp.")
            return 0    # ◄ không cần cập nhật gì

        print("\n=== CÁC COMMIT MỚI (có đổi code mẫu) ===")
        # ◄ %h mã rút gọn, %ad ngày, %s tiêu đề. "A..B" = các commit có ở B mà chưa có ở A.
        print(git(["log", "--date=short", "--format=%h %ad %s", f"{args.since}..HEAD", "--", ".", *EXCLUDES], repo))

        print("=== TỆP THAY ĐỔI ===")
        print(git(["diff", "--stat=160", args.since, "HEAD", "--", ".", *EXCLUDES], repo))    # ◄ bảng số dòng thêm/bớt của từng tệp, rộng 160 cột
        if args.stat_only:    # ◄ người dùng chỉ cần danh sách
            return 0    # ◄ thư mục tạm vẫn được xóa vì đang ở trong khối with
```

**Vì sao cần `-z` và `core.quotepath=false`.** Mặc định git bọc tên có chữ tiếng Việt trong dấu nháy và thay chữ có dấu bằng mã số; tên có dấu cách thì bị cắt đôi nếu tách theo khoảng trắng. Hai tùy chọn này giữ nguyên tên thật, nên phần diff bên dưới tìm đúng tệp, ví dụ `docs/Hướng dẫn.md`. Bảng `--stat` không dùng hai tùy chọn đó, nên tên có dấu trong bảng vẫn hiện dạng mã số.

### Dòng 97–107 — `report()` phần 4: in diff từng tệp

```python
        for name in files:    # ◄ lần lượt từng tệp đã đổi
            # ◄ --unified=2: chỉ kèm 2 dòng ngữ cảnh quanh chỗ sửa (git mặc định 3) cho gọn.
            diff = git(["diff", "--unified=2", args.since, "HEAD", "--", name], repo).splitlines()
            print(f"\n=== DIFF: {name} ({len(diff)} dòng) ===")    # ◄ tiêu đề kèm độ dài thật của diff
            print("\n".join(diff[:args.max_lines]))    # ◄ in tối đa --max-lines dòng
            if len(diff) > args.max_lines:    # ◄ báo rõ khi có phần bị cắt
                # ◄ Người đọc biết phải tự mở tệp này, tránh hiểu nhầm là đã xem hết.
                print(f"... (cắt bớt {len(diff) - args.max_lines} dòng; xem riêng tệp này nếu cần)")
    return 0    # ◄ hoàn tất


if __name__ == "__main__":    # ◄ chỉ chạy khi gọi trực tiếp
    sys.exit(main())    # ◄ trả mã thoát
```

**Tóm tắt luồng chạy**
- `main()` gọi `report()`; git lỗi hoặc chưa cài thì in lý do và thoát mã 1.
- Xác định kho mẫu: thư mục trên máy, hoặc clone vào thư mục tạm.
- In commit mới nhất; trùng với `--since` thì dừng.
- Lấy danh sách tệp đã đổi, bỏ ảnh, phần của skill và bộ tài liệu giải thích mã; không còn tệp nào thì dừng.
- In danh sách commit và bảng thống kê; có `--stat-only` thì dừng.
- In diff từng tệp, cắt ở `--max-lines` dòng.
- Sau đó Claude mới sửa skill hoặc app, và cập nhật mốc commit trong `SKILL.md` hoặc `TEMPLATE_VERSION.txt`. Script không tự làm việc này.

**Lưu ý khi sửa tệp này**
- Thêm thư mục nặng hoặc tệp nhị phân mới vào mẫu thì thêm vào `EXCLUDES`, nếu không phần in ra sẽ dài vô ích.
- `EXCLUDES` được dùng ở ba lệnh git (dòng 83–84, 90, 93). Thêm lệnh mới thì truyền cùng danh sách để các phần khớp nhau.
