# Hướng dẫn dùng Claude với dự án mẫu Template-Windows-App-Python

Tài liệu này hướng dẫn dùng **Claude Code trong VS Code** và **Claude app** để xây dựng phần mềm theo dự án mẫu,
thêm nghiệp vụ/bảng CSDL mới, kiểm thử, và cập nhật skill khi mẫu thay đổi.

Ý tưởng chính: Claude **không đọc lại toàn bộ dự án** mỗi lần làm việc. Mọi quy ước của mẫu đã được tóm tắt
trong một **skill** (~20 KB). Claude chỉ đọc skill, sau đó đọc đúng tệp cần sửa, nhờ vậy tiết kiệm token.

---

## 0. Tra cứu nhanh

| Muốn làm | Làm ở đâu | Gõ cho Claude |
| --- | --- | --- |
| Tạo app mới từ mẫu | Claude Code (VS Code) hoặc Claude app | `Tạo app "Quản lý kho" theo mẫu, tên hệ thống QLKho, CSDL QLKhoDB, ẩn trang Trò chuyện` |
| Thêm trang / nghiệp vụ / bảng CSDL | Claude Code, mở thư mục app | `/plan Thêm nghiệp vụ nhập kho: ...` |
| Chạy toàn bộ test | Claude Code hoặc terminal | `Chạy run_checks và sửa lỗi nếu có` |
| Mẫu vừa đổi code → cập nhật skill | Claude Code, mở thư mục mẫu | `Cập nhật skill template theo các commit mới` |
| App cũ → lấy code mới của mẫu | Claude Code, mở thư mục app | `Cập nhật app theo mẫu mới (xem TEMPLATE_VERSION.txt)` |
| Đưa skill mới lên Claude app | PowerShell + Claude app | Xem mục 6.3 |
| Phát hành phiên bản mới (cập nhật tự động) | Terminal (`update_app`) | `Hướng dẫn tôi phát hành bản 0.0.21` – chi tiết: [HUONG_DAN_CAP_NHAT_PHAN_MEM.md](HUONG_DAN_CAP_NHAT_PHAN_MEM.md) |
| Tạo/sửa CSDL gốc bằng SSMS | SSMS | Mở các tệp trong [docs/database/](database/README.md), sửa DECLARE đầu tệp, F5 |

---

## 1. Những gì đã được thêm vào repo mẫu

```
Template-Windows-App-Python/
├─ CLAUDE.md                          Ghi chú ngắn Claude Code nạp ở mọi phiên (trỏ tới skill)
├─ docs/
│  ├─ HUONG_DAN_CLAUDE.md             Tài liệu này
│  ├─ HUONG_DAN_CAP_NHAT_PHAN_MEM.md  Đóng gói, phát hành, cập nhật tự động (Updater.exe)
│  └─ database/                       SQL tạo CSDL gốc, chạy bằng SSMS (tham số DECLARE đầu tệp)
├─ update_app/                        Mã nguồn Updater.exe + công cụ phát hành (keys/ KHÔNG commit)
└─ .claude/
   └─ skills/
      └─ python-windows-app-template/
         ├─ SKILL.md                  Quy ước + quy trình (Claude đọc khi cần)
         ├─ references/
         │  ├─ patterns.md            Mẫu code: trang, hàm CSDL, tác vụ lập lịch, cấu hình, test giao diện
         │  ├─ database.md            Quy tắc bảng/procedure mới, mẫu migration, danh sách đối tượng có sẵn
         │  ├─ testing.md             Quy trình test, mẫu test service/tích hợp, danh sách kiểm tra thủ công
         │  └─ release.md             Đóng gói, phát hành, quy ước của hệ thống cập nhật tự động
         └─ scripts/
            ├─ new_app.py             Tạo app mới từ mẫu (clone + đổi tên, không chép khóa/bí mật), ghi TEMPLATE_VERSION.txt
            ├─ template_changes.py    Liệt kê thay đổi của mẫu kể từ một commit (để cập nhật skill/app)
            ├─ check_sql_conflicts.py Kiểm tra SQL mới không trùng bảng/procedure/mã lỗi có sẵn, không sửa/xóa đối tượng của mẫu
            └─ run_checks.py          Chạy mọi bước kiểm tra + test (cả test của update_app), in bảng tổng kết
```

Hãy **commit** các tệp này vào git (`.claude/`, `CLAUDE.md`, `docs/`) để skill đi cùng phiên bản mẫu.
App tạo bằng `new_app.py` cũng mang theo bản sao skill, nên Claude Code dùng được ngay trong thư mục app.

---

## 2. Cài đặt lần đầu

### 2.0 Đưa skill vào đúng chỗ (làm một lần)

Claude app không được phép ghi vào thư mục `.claude` trên máy, nên skill được đặt tạm trong
`_claude_skill_setup\python-windows-app-template`. Mở PowerShell ở thư mục mẫu và chạy:
```powershell
# cd vào thư mục chứa code, ví dụ skill mới nằm ở: D:\8. Project\Template-Windows-App-Python\_claude_skill_setup
cd "D:\8. Project\Template-Windows-App-Python"
robocopy "_claude_skill_setup\python-windows-app-template" ".claude\skills\python-windows-app-template" /MIR
Remove-Item -Recurse -Force "_claude_skill_setup"
```
Kết quả: `.claude\skills\python-windows-app-template\SKILL.md` tồn tại. Sau đó commit `.claude/`, `CLAUDE.md`, `docs/`.
Mỗi lần cập nhật skill bằng Claude app sau này cũng làm đúng 3 lệnh trên (Claude Code thì sửa thẳng, không cần bước này).

### 2.1 Claude Code trong VS Code

1. **Yêu cầu**: VS Code 1.94.0 trở lên, gói Claude trả phí (Pro, Max, Ultra, Team hoặc Enterprise)
   hoặc tài khoản Claude Console. Máy cần có `git` và Python (đã có khi làm việc với mẫu).
2. **Cài extension**: VS Code → Extensions (`Ctrl+Shift+X`) → tìm **Claude Code** (nhà phát hành Anthropic) → Install.
3. **Đăng nhập**: chọn **Claude.ai subscription** (dùng gói Claude của bạn), hoàn tất trong trình duyệt.
   Extension đã có sẵn Claude Code bên trong, không cần cài thêm.
4. **Mở đúng thư mục**: `File > Open Folder...` chọn **thư mục gốc** của repo (ví dụ
   `D:\8. Project\Template-Windows-App-Python` hoặc thư mục app). Claude Code nạp skill trong `.claude/skills/`
   và `CLAUDE.md` tính từ thư mục bắt đầu phiên lên tới gốc repo, nên mở đúng gốc là quan trọng nhất.
5. **Mở khung chat**: mở một tệp bất kỳ rồi bấm biểu tượng Claude (hình ngôi sao màu cam) ở góc trên bên phải
   trình soạn thảo; hoặc bấm **Claude Code** ở thanh trạng thái; hoặc `Ctrl+Shift+P` → **Claude Code: Open in New Tab**.
   Lần đầu có thể chạy `Ctrl+Shift+P` → **Claude Code: Open Walkthrough** để xem hướng dẫn trong VS Code.


### 2.2 Kiểm tra skill và CLAUDE.md đã được nạp

- Gõ `/` trong ô nhập: trong danh sách lệnh có `python-windows-app-template`. Gọi trực tiếp bằng
  `/python-windows-app-template <yêu cầu>` khi muốn chắc chắn Claude dùng skill.
- Gõ `/context all`: mục **Memory files** có `CLAUDE.md`.
- Vừa thêm/sửa skill mà chưa thấy: gõ `/reload-skills`.

### 2.3 Claude app (desktop hoặc web)

1. **Bật chạy code**: gói cá nhân vào **Settings > Capabilities**, bật **Code execution and file creation**
   (giao diện mới gọi là **Create and edit files**). Gói Team/Enterprise: chủ tổ chức bật Skills trong cài đặt tổ chức.
2. **Tạo tệp zip của skill** (PowerShell, trong thư mục mẫu) bằng `tar` có sẵn trong Windows 10/11:
   ```powershell
   Remove-Item "$env:USERPROFILE\Desktop\python-windows-app-template.zip" -ErrorAction SilentlyContinue
   tar -a -c -f "$env:USERPROFILE\Desktop\python-windows-app-template.zip" -C .claude\skills python-windows-app-template
   tar -t -f "$env:USERPROFILE\Desktop\python-windows-app-template.zip"    # kiểm tra: đường dẫn dùng dấu /
   ```
   Zip phải chứa **thư mục** skill ở cấp ngoài cùng (lệnh trên đã đúng như vậy).
   **Không dùng `Compress-Archive`** của Windows PowerShell 5.1: nó ghi đường dẫn bằng dấu `\` nên Claude app báo
   *"Zip file contains path with invalid characters"*.
3. **Tải lên**: bấm **Plugins** ở thanh bên (hoặc vào claude.ai/plugins) → **Add** → **Upload plugin** → chọn tệp zip.
   Nếu thanh bên vẫn là **Customize**: **Customize > Skills** → **+** → **+ Create skill** → **Upload a skill**.
   (Tên mục có thể thay đổi theo phiên bản ứng dụng.)
4. **Cho Claude truy cập thư mục trên máy** (chỉ ứng dụng desktop): trong khung chat bấm **+** → **Add folder**,
   chọn thư mục mẫu hoặc thư mục app. Khi đó Claude đọc/ghi tệp trên máy của bạn.

**Đồng bộ sang Claude Code**: từ Claude Code v2.1.273, skill đã bật trong tài khoản Claude được tự nạp vào
Claude Code khi đăng nhập cùng tài khoản (gõ `/skills` để thấy mục *claude.ai sync*). Nếu repo cũng có skill
cùng tên thì `/python-windows-app-template` chạy bản **trong repo**, bản đồng bộ chạy bằng
`/anthropic-skills:python-windows-app-template`. Nên dùng bản trong repo vì nó luôn khớp với code mẫu.
Muốn tắt đồng bộ: đặt `syncClaudeAiSkills` thành `false` trong cài đặt Claude Code.

### 2.4 Dùng công cụ nào cho việc gì

| Việc | Claude Code (VS Code) | Claude app |
| --- | --- | --- |
| Viết/sửa code, chạy app | ✅ chạy trực tiếp trên máy Windows | Ghi tệp qua thư mục đã kết nối; không chạy được giao diện |
| Test giao diện, DPAPI, kết nối SQL Server nội bộ | ✅ | ❌ (máy chủ cloud Linux chỉ chạy được test `quick`) |
| Lên kế hoạch, review, viết tài liệu, hỏi đáp | ✅ | ✅ (thuận tiện khi không ở máy) |
| Cập nhật skill | ✅ sửa thẳng trong repo | ✅ nhận tệp `.skill` mới rồi tải lên |

---

## 3. Làm việc hằng ngày trong VS Code

### 3.1 Chế độ quyền (bấm tên chế độ ở dưới ô nhập để đổi)

| Chế độ | Ý nghĩa | Nên dùng khi |
| --- | --- | --- |
| **Auto** | Một mô hình thứ hai duyệt phần lớn thao tác thay vì hỏi bạn (mặc định từ v2.1.283) | Việc thường ngày |
| **Manual** | Hỏi trước mỗi lần sửa tệp và phần lớn lệnh | Sửa phần nhạy cảm (`main.py`, `database_service.py`) |
| **Plan** | Claude lập kế hoạch, chờ bạn duyệt rồi mới sửa | Chức năng lớn, nghiệp vụ có bảng mới |
| **Accept edits** | Tự sửa tệp, không hỏi | Khi đã tin tưởng kế hoạch |

Gõ `/plan <việc cần làm>` để vào Plan và gửi yêu cầu cùng lúc. Kế hoạch mở dạng Markdown trong trình soạn thảo:
bạn ghi chú trực tiếp vào đó rồi chấp nhận hoặc gửi góp ý.

### 3.2 Đưa đúng ngữ cảnh (đỡ tốn token)

- `@` + tên tệp/thư mục: ví dụ `@navigation.py`. Hoặc chuột phải trong Explorer → **Claude Code: Add to Chat**.
- Chọn vài dòng trong trình soạn thảo rồi nhấn `Alt+K` để chèn tham chiếu kiểu `@app.py#5-10`.
- `@terminal:<tên terminal>` để gửi kết quả terminal (ví dụ lỗi khi chạy `python src/main.py`).
- Dán ảnh chụp màn hình giao diện vào ô nhập khi muốn Claude sửa bố cục.

### 3.3 Xem lại và hoàn tác

- **Manual mode**: mỗi lần sửa mở một diff; có thể bấm **Accept this change**/**Reject this change** từng chỗ.
- Sau phiên làm việc: `Ctrl+Shift+P` → **Claude Code: Review Session Changes** để xem mọi thay đổi.
- Hoàn tác: rê chuột lên tin nhắn trước khi Claude sửa → nút mũi tên cong → **Rewind code to here**.
- Xong thì bảo Claude commit, hoặc tự commit bằng Source Control của VS Code.

### 3.4 Thói quen tiết kiệm token

- **Mỗi chức năng một cuộc trò chuyện** (mở tab mới). Cuộc trò chuyện dài thì gõ `/compact`.
- Không yêu cầu "đọc toàn bộ dự án". Skill đã có quy ước, chỉ cần nói rõ việc cần làm và tệp liên quan.
- Ô nhập có chỉ báo mức dùng ngữ cảnh; gõ `/usage` để xem mức dùng của gói.
- Hỏi nhanh bên lề mà không làm dài cuộc trò chuyện: `/btw <câu hỏi>`.

### 3.5 Prompt mẫu

**Tạo app mới**
```
Tạo app mới theo mẫu: tên hệ thống QLKho, tên hiển thị "Quản lý kho", CSDL QLKhoDB,
thư mục D:\8. Project\QLKho. Ẩn trang Cơ sở dữ liệu và Trò chuyện.
```

**Thêm nghiệp vụ có bảng mới**
```
/plan Thêm module Inventory cho app này:
- Trang "Kho hàng" (Admin, User): bảng danh sách mặt hàng, tìm kiếm, sửa số lượng.
- Bảng: mặt hàng (mã, tên, đơn vị, số lượng), phiếu nhập/xuất (ngày, người lập, chi tiết).
- Admin xem báo cáo tồn kho; tác vụ lập lịch gửi email tồn kho thấp lúc 17:00.
Tự thiết kế bảng/procedure theo skill, không đụng bảng có sẵn. Viết đủ test.
```

**Thêm trang đơn giản**
```
Thêm trang "Báo cáo" chỉ Admin thấy, dùng matplotlib (nạp khi mở trang), vẽ số người dùng mới theo tháng.
```

**Sửa lỗi**
```
Chạy app bị lỗi này @terminal:powershell. Tìm nguyên nhân, sửa, thêm test tái hiện lỗi.
```

**Kiểm tra trước khi commit**
```
Chạy run_checks.py mức full, sửa các lỗi do thay đổi của mình, báo lại kết quả.
```

---

## 4. Nghiệp vụ mới và bảng CSDL mới

Khi chức năng cần dữ liệu mới, Claude **tự thiết kế** bảng và procedure, không cần bạn vẽ trước, và tuân thủ:

| Quy tắc | Chi tiết |
| --- | --- |
| Không đụng đối tượng có sẵn | Không tạo trùng, không ALTER/DROP: `Users`, `UserProfiles`, `AuthSessions`, `UserOTP`, `UserExternalLogin`, `usp_User_*`, `usp_UpdateLastLoginAt`, `usp_BackupDatabase` |
| Tên theo module | Bảng `dbo.<Module><Thực thể>` (vd `dbo.InventoryItems`), procedure `dbo.usp_<Module>_<Hành động>`, ràng buộc `PK_/FK_/UQ_/DF_/CK_<Bảng>…` |
| Mã lỗi riêng | Mỗi module một khối 100 mã từ 52100; dải 50000–52099 là của mẫu (52000–52099: Chatbot) |
| Script chạy lại được | `assets/sql/migrations/NNN_<module>_<mô tả>.sql`, ghi nhận vào bảng `dbo.AppSchemaMigrations`, tự báo lỗi nếu gặp tên trùng |
| Kiểm tra tự động | `check_sql_conflicts.py` phải báo `OK` trước khi Claude báo xong |
| An toàn | Claude **không** tự chạy script lên CSDL thật |

Những gì Claude giao cho bạn: các tệp migration, khai báo `PROCEDURES`/`ERRORS`, hàm service, trang giao diện,
test, và đoạn tóm tắt CSDL trong README của app.

**Bạn triển khai lên CSDL** (PowerShell, ở thư mục app):
```powershell
$skill = ".claude\skills\python-windows-app-template\scripts"
python "$skill\check_sql_conflicts.py"                         # 1. kiểm tra tĩnh -> phải OK
python "$skill\check_sql_conflicts.py" --live-check > live_check.sql
# 2. Mở live_check.sql trong SSMS, chạy trên CSDL đích: không có dòng "XUNG ĐỘT" mới tiếp tục
# 3. Chạy từng tệp theo thứ tự số, trên CSDL THỬ NGHIỆM trước (-b: dừng ngay khi lỗi)
sqlcmd -S localhost -d QLKhoDB_Test -E -b -i assets\sql\migrations\000_app_schema_migrations.sql
sqlcmd -S localhost -d QLKhoDB_Test -E -b -i assets\sql\migrations\010_inventory_tables.sql
# 4. Chạy test tích hợp (mục 5), ổn rồi mới lặp lại bước 2-3 trên CSDL thật
```
(`-E` = đăng nhập Windows; dùng `-U <user> -P <mật khẩu>` nếu đăng nhập SQL.) Cuối cùng cấp quyền `EXECUTE`
cho tài khoản SQL của ứng dụng theo dòng `GRANT` trong script.

---

## 5. Quy trình test

| Cấp | Lệnh | Gồm | Ghi chú |
| --- | --- | --- | --- |
| quick | `python .claude\skills\python-windows-app-template\scripts\run_checks.py --level quick` | Biên dịch, kiểm tra SQL, quét mật khẩu viết cứng, test không giao diện | Chạy sau mỗi thay đổi |
| full | `...\run_checks.py` (mặc định trên Windows) | quick + test giao diện (cửa sổ hiện lên vài giây rồi tự đóng) | Trước khi commit |
| db | `...\run_checks.py --level db` | Test `tests/test_*integration*.py` gọi procedure thật | Cần CSDL thử nghiệm |
| lint | thêm `--lint` | `pylint -E src` | Cần `pip install pylint` |
| một module | `...\run_checks.py --only test_inventory_service` | Chỉ module đó | Khi đang sửa một phần |

Chạy trong môi trường ảo `.venv_source` (đã kích hoạt) để dùng đúng thư viện. Lệnh gốc của mẫu
`python -m unittest discover -s tests -t . -v` vẫn dùng được.

**Test tích hợp với CSDL thử nghiệm** (tên CSDL bắt buộc kết thúc `_Test`, nếu không test tự bỏ qua):
```powershell
$env:APP_TEST_DB_SERVER = "localhost"
$env:APP_TEST_DB_NAME   = "QLKhoDB_Test"
python .claude\skills\python-windows-app-template\scripts\run_checks.py --level db
```
Tài khoản lấy từ `DB_USER`/`DB_PASSWORD` trong `.env`; để trống thì dùng tài khoản Windows.

**Mỗi chức năng mới, Claude phải viết**: test service (giả lập CSDL), test giao diện cho trang mới, test tác vụ lập lịch
(nếu có), test tích hợp (nếu có procedure mới). Claude báo rõ lệnh đã chạy và phần nào bạn cần tự chạy.

**Trước khi phát hành exe**: làm theo danh sách kiểm tra thủ công trong
`.claude/skills/python-windows-app-template/references/testing.md` (mục 6): chạy trên máy chưa có `.env`,
đăng nhập theo từng quyền, kéo cửa sổ qua màn hình khác DPI, đổi Dark/Light, khay hệ thống, đóng gói và chạy exe trên máy sạch.

---

## 6. Cập nhật skill và code

### 6.1 Bạn sửa code của mẫu → cập nhật skill

1. Sửa mẫu như bình thường, commit và push.
2. Trong VS Code, mở thư mục mẫu, gõ:
   ```
   Cập nhật skill template theo các commit mới của mẫu.
   ```
3. Claude chạy `template_changes.py --since <commit ghi trong SKILL.md>`, chỉ đọc **phần diff**, sửa các mục bị ảnh hưởng
   trong `SKILL.md`/`references/`, cập nhật dòng commit. Nếu có bảng/procedure mới trong mẫu, Claude cập nhật
   luôn danh sách đối tượng có sẵn trong `check_sql_conflicts.py`.
4. Xem diff (Source Control), rồi commit thay đổi của skill. Mẹo: đổi quy ước và cập nhật skill **trong cùng một commit**
   để hai bên không bao giờ lệch nhau.

Có thể tự kiểm tra trước xem mẫu đổi gì:
```powershell
python .claude\skills\python-windows-app-template\scripts\template_changes.py --since a42c35f --source . --stat-only
```

### 6.2 Chỉ muốn thêm/sửa một quy ước (không đổi code)

```
Thêm vào skill quy ước: mọi bảng dữ liệu phải có nút "Xuất Excel" dùng pandas, đặt ở góc phải thanh công cụ.
```
Claude sửa `SKILL.md` hoặc `references/patterns.md`; bạn xem diff và commit.

### 6.3 Đưa skill mới lên Claude app

Sau mỗi lần skill thay đổi: tạo lại zip (lệnh ở mục 2.3), rồi trong Claude app **xóa skill cũ** và **tải zip mới lên**
(trang trợ giúp hiện chưa mô tả cách thay thế tại chỗ, nên xóa rồi tải lại là cách chắc chắn).
Nếu bạn cập nhật skill ngay trong Claude app, Claude sẽ gửi tệp `python-windows-app-template.skill` để tải về/tải lên,
và ghi bản mới vào `_claude_skill_setup\` trong thư mục mẫu; chạy 3 lệnh ở mục 2.0 để đưa nó vào `.claude\skills\`.

### 6.4 App đã tạo → lấy code mới của mẫu

App tạo bằng `new_app.py` có tệp `TEMPLATE_VERSION.txt` ghi commit mẫu lúc tạo. Mở thư mục app trong VS Code, gõ:
```
Cập nhật app theo mẫu mới nhất (xem TEMPLATE_VERSION.txt). Giữ nguyên phần riêng của app.
```
Claude lấy diff của mẫu từ commit đó, áp nguyên các tệp hạ tầng ít bị sửa (`core/`, `gui/base_page.py`, `dpi.py`,
`theme.py`, `widgets.py`, `logger/`…), gộp tay các tệp app đã tùy biến (`constants.py`, `navigation.py`,
`database_service.py`, `main.py`), chạy test, rồi cập nhật `TEMPLATE_VERSION.txt`.
App tạo trước khi có tệp này: cho Claude biết commit mẫu đã dùng (hoặc ngày tạo app).

### 6.5 Cập nhật bản skill nằm trong app

Mỗi app mang một bản sao skill trong `.claude/skills/`. Khi skill trong mẫu có quy ước mới, chép đè thư mục đó:
```powershell
robocopy "D:\8. Project\Template-Windows-App-Python\.claude\skills\python-windows-app-template" `
         ".claude\skills\python-windows-app-template" /MIR
```
(Hoặc nói với Claude: "Đồng bộ skill của app với bản trong repo mẫu".)

---

## 7. Xử lý sự cố

| Hiện tượng | Cách xử lý |
| --- | --- |
| Claude không dùng skill, tự đọc nhiều tệp | Gọi rõ: `/python-windows-app-template <yêu cầu>`; kiểm tra đã mở đúng thư mục gốc repo |
| Không thấy skill trong danh sách `/` | `/reload-skills`; kiểm tra đường dẫn `.claude/skills/python-windows-app-template/SKILL.md` |
| Tải skill lên Claude app bị từ chối | Mô tả skill phải ≤ 200 ký tự; zip phải chứa thư mục skill ở cấp ngoài cùng |
| *Zip file contains path with invalid characters* | Zip tạo bằng `Compress-Archive` (dấu `\` trong đường dẫn). Tạo lại bằng lệnh `tar` ở mục 2.3 |
| `new_app.py` / `template_changes.py` báo lỗi git | Cài Git for Windows và kiểm tra `git --version`; không có mạng thì thêm `--source "<thư mục mẫu>"` |
| `run_checks.py` báo lỗi test DPAPI/giao diện trong Claude app | Bình thường (máy chủ Linux). Chạy lại trong VS Code trên Windows |
| `check_sql_conflicts.py` báo LỖI | Đổi tên bảng/ràng buộc/mã lỗi theo gợi ý; không sửa đối tượng của mẫu |
| Khung chat VS Code không mở/không phản hồi | Xem trang Troubleshoot ở mục 8 |

---

## 8. Tài liệu tham khảo

- Claude Code trong VS Code: https://code.claude.com/docs/en/vs-code
- Dùng extension (chế độ quyền, plan, checkpoint, phiên): https://code.claude.com/docs/en/vs-code-guide
- Xử lý sự cố extension: https://code.claude.com/docs/en/vs-code-troubleshooting
- Skills trong Claude Code: https://code.claude.com/docs/en/skills
- CLAUDE.md và bộ nhớ dự án: https://code.claude.com/docs/en/memory
- Dùng skills trong Claude app: https://support.claude.com/en/articles/12512180-use-skills-in-claude
- Tạo custom skill: https://claude.com/docs/skills/how-to
