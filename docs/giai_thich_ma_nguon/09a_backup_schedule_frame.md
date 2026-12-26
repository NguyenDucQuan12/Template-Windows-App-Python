# Trang backup: mục Lịch Backup

Mục "Lịch Backup" (khóa `Schedule`) là nơi người dùng chọn một CSDL, nhập thư mục lưu bản sao lưu, ba dòng CRON (FULL, DIFF, LOG) rồi chọn một trong hai cách tự động hóa: tạo ba tác vụ Windows Task Scheduler chạy một script PowerShell, hoặc tạo ba job trong SQL Server Agent. Mục này còn có nút sao lưu thủ công và nút kiểm tra quyền ghi của SQL Server vào thư mục đích.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/gui/backup_page/schedule_frame.py`](../../src/gui/backup_page/schedule_frame.py) | 1731 | Khung Lịch Backup: CRON, Task Scheduler, SQL Server Agent, sao lưu thủ công |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

---

## `src/gui/backup_page/schedule_frame.py`

**Vai trò.** Chứa lớp giao diện `ScheduleFrame` (kế thừa `BackupFrame` ở `src/gui/backup_page/base.py`) cùng các hàm thuần túy không cần giao diện: đổi CRON sang tham số `schtasks`, dựng tệp XML của Task Scheduler, thoát ký tự cho `cmd.exe`, chuẩn hóa đường dẫn. `DatabasePage` (`src/gui/database_window.py`) tạo khung này ở lần mở đầu tiên rồi gọi `on_show`, `on_connection_changed`, `on_databases_changed`. Tệp dựa vào `services/sql_agent_jobs.py` (tạo/xóa/đọc job Agent), `services/sql_server_session.py` (phiên kết nối `self.sql`, `describe_sql_error`, `drain_result_sets`, `quote_identifier`), `services/sql_server_monitor.py` (kiểm tra máy chủ có Agent) và `utils/secure_session_store.py` (DPAPI để mã hóa mật khẩu SQL). Cấu hình (thư mục, lịch, tài khoản) nằm trong `self.owner.settings["per_db"][<tên CSDL>]` và được lưu bằng `self.owner.save_config`, gọi tới `utils/app_config.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Import, hằng số | 11–61 | Thư viện, giá trị mặc định, giới hạn Task Scheduler |
| `_PS1_CONTENT` | 63–197 | Nội dung script PowerShell sao lưu dùng chung cho mọi CSDL |
| `_parse_cron`, `_dow_to_names`, `_safe_time`, `cron_to_schtasks_args` | 204–323 | Phân tích CRON và đổi sang kiểu lịch của schtasks |
| `build_task_xml` | 336–401 | Dựng XML định nghĩa tác vụ |
| `_MachineProtector`, `escape_for_cmd`, `normalize_windows_directory` | 404–446 | Mã hóa DPAPI theo máy, thoát ký tự cmd, chuẩn hóa thư mục |
| `ScheduleFrame.__init__` và các `_build_*` | 449–775 | Dựng giao diện |
| Tiện ích, chọn CSDL, lưu cấu hình | 777–925 | `_log`, `_db_settings`, nạp/xóa form |
| Kiểm tra quyền ghi, lưu lịch | 927–1037 | `check_backup_folder`, `_save_schedule` |
| Sao lưu thủ công | 1039–1219 | `_run_manual_backup`, `backup_manual_in_thread` |
| SQL Server Agent | 1221–1400 | Kiểm tra Agent, tạo/kiểm tra/xóa job |
| Task Scheduler | 1402–1731 | Sinh PS1, tạo/xóa/kiểm tra task bằng quyền Administrator |

### Dòng 1–35 — Docstring đầu tệp và import

```python
# ◄ Docstring của module: tóm tắt các việc của mục Lịch Backup
"""
Mục "Lịch Backup": kịch bản sao lưu SQL Server cho từng CSDL.

  - Chọn DB, thư mục backup (trên máy SQL Server)
  - Lịch CRON (tham khảo → ánh xạ sang schtasks của Windows Task Scheduler)
  - Tạo script PS1 (ghi lịch sử)
  - Tạo/Xoá Task (run whether user is logged on or not) → bắt buộc nhập RU/RP
  - Hiển thị lệnh để copy
  - Backup thủ công
"""
import base64    # ◄ mã hóa/giải mã base64 cho mật khẩu SQL đã qua DPAPI trước khi ghi ra tệp JSON
import ctypes    # ◄ ctypes: gọi trực tiếp hàm Windows (ở đây là ShellExecuteW để xin quyền Administrator)
import json    # ◄ ghi/đọc JSON của tệp tài khoản SQL
import logging    # ◄ ghi nhật ký của ứng dụng
import os    # ◄ os.path, makedirs, getpid...
import re    # ◄ biểu thức chính quy cho CRON và đường dẫn
import subprocess    # ◄ chạy chương trình ngoài (schtasks) và ghép dòng lệnh an toàn
import tempfile    # ◄ tạo tệp tạm cho tệp .cmd và tệp tài khoản
import time    # ◄ lấy số giây hiện tại để đặt tên tệp thử
from datetime import datetime    # ◄ kiểu datetime dùng khi dựng XML
from tkinter import filedialog    # ◄ hộp thoại chọn thư mục/chọn nơi lưu của Tk
from xml.sax.saxutils import escape as xml_escape    # ◄ thoát ký tự &, <, > trong XML (đổi tên thành xml_escape cho dễ đọc)
from typing import Any, Dict, List, Optional, Tuple    # ◄ type hint

import customtkinter as ctk    # ◄ CustomTkinter

from gui.backup_page.base import BackupFrame    # ◄ lớp cơ sở BackupFrame
from gui.dpi import hide_grid_widget, show_grid_widget    # ◄ ẩn/hiện widget đặt bằng grid mà nhớ vị trí (src/gui/dpi.py)
from gui.widgets import LogBox    # ◄ hộp văn bản chỉ đọc có thể ghi từ mọi luồng (src/gui/widgets.py)
from services import sql_agent_jobs    # ◄ module tạo/xóa job SQL Agent
# ◄ format_moment định dạng ngày giờ; load_server_overview đọc tổng quan máy chủ (có Agent hay không)
from services.sql_server_monitor import format_moment, load_server_overview
# ◄ các hàm tiện ích SQL: diễn giải lỗi, đọc hết result set, bọc tên đối tượng bằng []
from services.sql_server_session import describe_sql_error, drain_result_sets, quote_identifier
from utils.secure_session_store import DPAPIProtector, StoreError    # ◄ DPAPIProtector: lớp mã hóa dữ liệu bằng Windows DPAPI; StoreError: lỗi của nó

logger = logging.getLogger(__name__)    # ◄ logger của module
```

### Dòng 37–61 — Hằng số

```python
# ◄ Mẫu CRON 5 trường (phút giờ ngày-tháng tháng thứ), mỗi trường là chuỗi không có khoảng trắng
# Regex để bắt 5 trường CRON (minute hour day-of-month month day-of-week):
#   ^\s*        : cho phép khoảng trắng đầu chuỗi
#   ([^\s]+)    : 1 trường bất kỳ (không chứa whitespace) – lặp 5 lần, ngăn cách bởi \s+
#   \s*$        : cho phép khoảng trắng cuối chuỗi
# ◄ biên dịch sẵn biểu thức chính quy; match() trả 5 nhóm nếu đúng định dạng
_CRON_RE = re.compile(r"^\s*([^\s]+)\s+([^\s]+)\s+([^\s]+)\s+([^\s]+)\s+([^\s]+)\s*$")

# ◄ lịch mặc định cho CSDL mới: FULL chủ nhật 00:00, DIFF thứ 2-7 lúc 00:30, LOG mỗi 15 phút
DEFAULT_SCHEDULE = {"full": "0 0 * * 0", "diff": "30 0 * * 1-6", "log": "*/15 * * * *"}
DEFAULT_INSTANCE = ".\\SQLEXPRESS"    # ◄ tên instance mặc định (dấu chấm = máy hiện tại, SQLEXPRESS = tên instance Express); dấu \\ là một \
DEFAULT_PS1_PATH = "C:\\Scripts\\Backup-Db.ps1"    # ◄ nơi lưu script PS1 mặc định
DEFAULT_STRIPES = 2    # ◄ số tệp (stripe) mặc định cho mỗi bản sao lưu
MANUAL_BACKUP_FALLBACK_STRIPES = 4    # ◄ số tệp dự phòng cho sao lưu thủ công khi ô nhập bị trống hoặc sai
# schtasks giới hạn độ dài lệnh của tác vụ khi truyền bằng /TR. Tác vụ nay được tạo từ tệp XML
# (/XML) - chương trình và tham số nằm ở hai trường riêng, không còn giới hạn này.
SCHTASKS_TR_MAX_LENGTH = 261    # ◄ giới hạn cũ 261 ký tự của /TR; hiện không còn dùng vì tác vụ tạo từ XML (hằng này còn để tham chiếu)
# Giới hạn độ dài trường Arguments của một tác vụ trong Task Scheduler
TASK_ARGUMENTS_MAX_LENGTH = 32000    # ◄ giới hạn độ dài trường Arguments trong Task Scheduler
# Đánh thức máy tính khỏi chế độ ngủ để chạy sao lưu (False: chỉ chạy khi máy đang thức; lượt bị lỡ
# do máy ngủ/tắt sẽ chạy bù ngay khi máy thức dậy nhờ StartWhenAvailable)
TASK_WAKE_TO_RUN = False    # ◄ không đánh thức máy khỏi chế độ ngủ để chạy sao lưu
# Một lượt sao lưu chạy quá thời gian này thì Task Scheduler dừng nó
TASK_EXECUTION_TIME_LIMIT = "PT8H"    # ◄ một lượt sao lưu chạy quá 8 giờ thì Task Scheduler dừng (PT8H là kiểu thời lượng ISO-8601)
# Entropy DPAPI của tệp tài khoản SQL (phải trùng với script PS1)
SQL_CREDENTIAL_ENTROPY = b"Quan.BackupSqlCredential.v1"    # ◄ entropy DPAPI: một "muối" công khai, PHẢI trùng với entropy trong script PS1 (dòng 96)
# Ẩn cửa sổ console khi gọi schtasks từ ứng dụng không có console
# ◄ cờ Windows để schtasks không bật cửa sổ console; getattr phòng khi hệ điều hành không có hằng này
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
```

### Dòng 63–68 — `BATCH_SELF_DELETE_LINE`: dòng lệnh để tệp .cmd tạm tự xóa

```python
# Dòng cuối của tệp .cmd tạm chạy bằng quyền Administrator (xem _run_elevated_batch).
# Tệp có thể chứa mật khẩu Windows nên phải tự xóa TRƯỚC khi dừng chờ phím: nếu xóa sau lệnh pause, người dùng
# đóng cửa sổ bằng nút X là tệp nằm lại trong thư mục TEMP. "(goto) 2>nul" kết thúc việc đọc tệp lệnh, các
# lệnh còn lại trên CÙNG dòng (đã được cmd đọc vào bộ nhớ) vẫn chạy tiếp: xóa tệp, in thông báo, chờ phím.
BATCH_SELF_DELETE_LINE = ('(goto) 2>nul & del "%~f0" & echo. & '    # ◄ thoát chế độ đọc tệp lệnh, rồi xóa chính tệp đang chạy (%~f0 = đường dẫn đầy đủ của tệp)
                          'echo ===== Done. Press any key to close... ===== & pause > nul')    # ◄ sau khi tệp đã xóa mới in "Done" và chờ một phím
```

**Vì sao viết trên một dòng.** `cmd.exe` đọc tệp lệnh từng dòng một từ đĩa. Một dòng đã đọc xong thì nằm trọn
trong bộ nhớ, nên các lệnh nối bằng `&` trên dòng đó vẫn chạy dù tệp đã bị xóa. Bản cũ đặt lệnh xóa ở dòng
SAU lệnh `pause`: người dùng đóng cửa sổ bằng nút X trong lúc chờ phím thì dòng xóa không bao giờ chạy, và tệp
(có mật khẩu Windows dạng thường) nằm lại trong thư mục TEMP. `tests/test_backup_helpers.py` chạy thật một tệp
.cmd có cấu trúc này và kiểm tra tệp đã mất trong lúc `cmd` còn đang chờ phím.

### Dòng 70–85 — Script PS1: tham số

```python
# ◄ Script PowerShell dùng chung cho mọi CSDL; tên CSDL truyền qua -Database
# Script PowerShell dùng chung cho mọi CSDL (tên CSDL truyền qua tham số -Database)
PS1_VERSION_MARKER = "# Backup-Db.ps1 - phien ban 2"    # ◄ dòng đầu của script, dùng làm dấu phiên bản để phần mềm biết script cũ cần cập nhật
# ◄ chuỗi thô (r'''...''') chứa nguyên script; dấu \ không bị xử lý
_PS1_CONTENT = PS1_VERSION_MARKER + r''' (tao boi phan mem; tao lai bang nut "Tao file script")
param(    # ◄ khai báo tham số của script
  [Parameter(Mandatory=$true)] [string]$Instance,    # ◄ tên instance SQL, bắt buộc
  [Parameter(Mandatory=$true)] [string]$Database,    # ◄ tên CSDL, bắt buộc
  [Parameter(Mandatory=$true)] [string]$BasePath,    # ◄ thư mục gốc chứa bản sao lưu, bắt buộc
  [Parameter(Mandatory=$true)] [ValidateSet("Full","Diff","Log")] [string]$Type,    # ◄ loại sao lưu, chỉ nhận Full, Diff hoặc Log
  [Parameter(Mandatory=$true)] [int]$Stripes,    # ◄ số tệp stripe
  [Parameter(Mandatory=$false)] [string]$LogPath,    # ◄ đường dẫn tệp log (tùy chọn)
  [Parameter(Mandatory=$false)] [string]$SqlUser,    # ◄ tên đăng nhập SQL (tùy chọn)
  [Parameter(Mandatory=$false)] [string]$SqlPass,    # ◄ mật khẩu SQL (tùy chọn; không nên truyền trên dòng lệnh)
  [Parameter(Mandatory=$false)] [string]$CredFile    # ◄ đường dẫn tệp tài khoản đã mã hóa (tùy chọn)
)

$ErrorActionPreference = "Stop"    # ◄ mọi lỗi PowerShell dừng script thay vì chạy tiếp
```

### Dòng 87–110 — Script PS1: tệp log mặc định và tài khoản SQL

```python
# Tep log mac dinh: <BasePath>\_TaskLogs\<Database>.log
if ([string]::IsNullOrWhiteSpace($LogPath)) {    # ◄ LogPath trống
  $LogPath = Join-Path $BasePath (Join-Path "_TaskLogs" "$Database.log")    # ◄ ghép đường dẫn mặc định
}

# Tai khoan SQL (tuy chon): KHONG truyen mat khau tren dong lenh cua tac vu (ai mo Task Scheduler cung
# doc duoc). Phan mem ghi tai khoan vao <thu muc script>\cred\<Database>.sqlcred, mat khau ma hoa bang
# Windows DPAPI pham vi may (chi giai ma duoc tren chinh may nay), quyen doc chi danh cho tai khoan
# chay tac vu va Administrators. Khong co tep nay thi dang nhap SQL bang tai khoan Windows (-E).
if ([string]::IsNullOrWhiteSpace($SqlUser)) {    # ◄ chỉ đọc tệp tài khoản khi KHÔNG truyền SqlUser
  if ([string]::IsNullOrWhiteSpace($CredFile)) {    # ◄ chưa chỉ rõ tệp thì dùng <thư mục script>\cred\<Database>.sqlcred
    $CredFile = Join-Path $PSScriptRoot (Join-Path "cred" "$Database.sqlcred")
  }
  if (Test-Path -LiteralPath $CredFile) {    # ◄ có tệp tài khoản
    Add-Type -AssemblyName System.Security    # ◄ nạp thư viện .NET chứa ProtectedData (DPAPI)
    $cred = Get-Content -LiteralPath $CredFile -Raw | ConvertFrom-Json    # ◄ đọc tệp JSON thành đối tượng
    $entropy = [Text.Encoding]::UTF8.GetBytes("Quan.BackupSqlCredential.v1")    # ◄ entropy phải trùng SQL_CREDENTIAL_ENTROPY của Python (dòng 59)
    $plain = [Security.Cryptography.ProtectedData]::Unprotect(    # ◄ giải mã mật khẩu bằng DPAPI phạm vi máy
      [Convert]::FromBase64String($cred.password), $entropy,
      [Security.Cryptography.DataProtectionScope]::LocalMachine)
    $SqlUser = [string]$cred.user    # ◄ tên đăng nhập SQL
    $SqlPass = [Text.Encoding]::UTF8.GetString($plain)    # ◄ mật khẩu dạng chữ
  }
}
```

Tệp tài khoản do `_credential_lines` (dòng 1579) ghi ra: JSON `{"user", "password"}` với mật khẩu đã mã hóa DPAPI phạm vi máy rồi base64. Vì phạm vi máy, tệp chỉ giải mã được trên đúng máy này; quyền đọc do `icacls` giới hạn.

### Dòng 112–141 — Script PS1: ghi log, tên CSDL an toàn, thư mục đích, danh sách tệp

```python
function Write-Log($ok, $targets) {    # ◄ hàm ghi một dòng log: thời gian|CSDL|loại|OK/FAIL|tệp
  try {    # ◄ try/catch bao quanh: lỗi ghi log không được làm hỏng bản sao lưu
    $logDir = Split-Path -Parent $LogPath
    if ($logDir -and -not (Test-Path -LiteralPath $logDir)) {    # ◄ tạo thư mục chứa log nếu chưa có
      New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    }
    $ts = (Get-Date).ToString("s")    # ◄ dấu thời gian dạng ISO rút gọn
    $status = if ($ok) { "OK" } else { "FAIL" }    # ◄ trạng thái OK hoặc FAIL
    $files = ($targets -join ";")    # ◄ nối các tệp bằng dấu chấm phẩy
    # ◄ thêm dòng vào cuối tệp log (UTF-8)
    "$ts|$Database|$Type|$status|$files" | Add-Content -LiteralPath $LogPath -Encoding UTF8
  } catch { }    # ◄ nuốt mọi lỗi ghi log
}

# ◄ Tên CSDL an toàn cho T-SQL
# Ten CSDL dang an toan cho T-SQL: [ten] va N'ten'
$dbName = "[" + $Database.Replace("]", "]]") + "]"    # ◄ dạng [tên], thoát ] thành ]]
$dbText = $Database.Replace("'", "''")    # ◄ dạng dùng trong N'tên' (nhân đôi dấu nháy đơn)

# ◄ Bước 1: thư mục đích theo ngày
# 1) Tao thu muc dich theo ngay
$day = Get-Date -Format "yyyyMMdd"    # ◄ ngày dạng yyyyMMdd
$dir = Join-Path $BasePath (Join-Path $Database (Join-Path $Type $day))    # ◄ <BasePath>\<CSDL>\<Loại>\<yyyyMMdd>
New-Item -ItemType Directory -Force -Path $dir | Out-Null    # ◄ tạo thư mục (không báo lỗi nếu đã có)

# ◄ Bước 2: danh sách tệp stripe
# 2) Danh sach file striped
$time   = Get-Date -Format "HHmmss"    # ◄ giờ dạng HHmmss
# ◄ phần mở rộng theo loại: .trn (log), .dif (diff), .bak (full)
$ext    = if ($Type -eq "Log") { "trn" } elseif ($Type -eq "Diff") { "dif" } else { "bak" }
$targets = @()    # ◄ mảng rỗng để chứa đường dẫn
for ($i=1; $i -le $Stripes; $i++) {    # ◄ lặp 1..Stripes
  $targets += (Join-Path $dir ("${Database}_$($Type.ToUpper())_${time}_$i.$ext"))    # ◄ <CSDL>_<LOẠI>_<giờ>_<số>.<đuôi>
}
# ◄ chuỗi "DISK = N'...', DISK = N'...'" dùng trong BACKUP
$disks = ($targets | ForEach-Object { "DISK = N'" + $_.Replace("'", "''") + "'" }) -join ", "
```

### Dòng 143–185 — Script PS1: chọn lệnh T-SQL theo loại

```python
# ◄ Bước 3: chọn lệnh T-SQL
# 3) Chon chuoi T-SQL theo Type
if ($Type -eq "Full") {    # ◄ Full
  $tsql = @"    # ◄ here-string @" ... "@: chuỗi nhiều dòng, biến $ được thay giá trị
IF SERVERPROPERTY('EngineEdition') <> 4    # ◄ EngineEdition = 4 là Express; Express không hỗ trợ nén nên dùng nhánh không có COMPRESSION
BEGIN
  BACKUP DATABASE $dbName    # ◄ sao lưu đầy đủ có nén và CHECKSUM
  TO $disks
  WITH COMPRESSION, CHECKSUM, STATS = 5;
END
ELSE
BEGIN
  BACKUP DATABASE $dbName    # ◄ nhánh Express: không nén
  TO $disks
  WITH CHECKSUM, STATS = 5;
END;
RESTORE VERIFYONLY FROM $disks WITH CHECKSUM;    # ◄ kiểm tra lại tệp vừa sao lưu có đọc được không
"@
}
elseif ($Type -eq "Diff") {    # ◄ Diff: sao lưu chênh lệch
  $tsql = @"
BACKUP DATABASE $dbName
TO $disks
WITH DIFFERENTIAL, CHECKSUM, STATS = 5;    # ◄ DIFFERENTIAL so với bản FULL gần nhất
"@
}
else {    # ◄ còn lại là Log
  $tsql = @"
IF EXISTS (    # ◄ nếu đang có một BACKUP chạy cho CSDL này
  SELECT 1
  FROM sys.dm_exec_requests
  WHERE command IN ('BACKUP DATABASE','BACKUP LOG')
    AND database_id = DB_ID(N'$dbText')
)
BEGIN
  PRINT 'Backup in progress. Skipping LOG backup.';    # ◄ in thông báo rồi RETURN để bỏ qua lượt LOG này
  RETURN;
END;

BACKUP LOG $dbName    # ◄ sao lưu nhật ký giao dịch
TO $disks
WITH CHECKSUM, STATS = 5;
"@
}
```

### Dòng 187–209 — Script PS1: chạy sqlcmd và ghi kết quả

```python
# 4) Goi sqlcmd: uu tien SQL Auth neu co, neu khong dung -E
try {    # ◄ bắt lỗi để ghi FAIL vào log
  # ◄ không có tài khoản SQL
  if ([string]::IsNullOrWhiteSpace($SqlUser) -or [string]::IsNullOrWhiteSpace($SqlPass)) {
    & sqlcmd -S $Instance -d master -E -b -Q $tsql    # ◄ dùng đăng nhập Windows (-E); -b: lỗi SQL làm sqlcmd trả mã khác 0
  } else {
    # ◄ đặt mật khẩu qua biến môi trường SQLCMDPASSWORD (tham số -P lộ trong danh sách tiến trình)
    # Mat khau qua bien moi truong SQLCMDPASSWORD thay vi -P (tham so -P hien trong danh sach tien trinh)
    $env:SQLCMDPASSWORD = $SqlPass    # ◄ gán biến môi trường
    try { & sqlcmd -S $Instance -d master -U $SqlUser -b -Q $tsql }    # ◄ gọi sqlcmd với tài khoản SQL
    finally { Remove-Item Env:SQLCMDPASSWORD -ErrorAction SilentlyContinue }    # ◄ xóa biến môi trường dù thành công hay lỗi
  }
  if ($LASTEXITCODE -ne 0) { throw "Backup failed with exit code $LASTEXITCODE" }    # ◄ mã thoát khác 0 thì ném lỗi để Task Scheduler thấy lần chạy thất bại
  Write-Log $true $targets    # ◄ ghi log OK
}
catch {
  Write-Log $false $targets    # ◄ ghi log FAIL
  throw    # ◄ ném lại lỗi
}
'''    # ◄ kết thúc chuỗi script


# =============================================================================
# CRON → schtasks
# =============================================================================
```

Script được ghi bằng `_generate_ps1` (dòng 1440) sang tệp `.ps1` với mã hóa `utf-8-sig` vì Windows PowerShell 5.1 cần BOM để đọc đúng chữ UTF-8. Dòng 64 (`PS1_VERSION_MARKER`) là dấu để `_ensure_current_ps1` (dòng 1565) nhận ra script cũ.

### Dòng 211–220 — `_parse_cron`

```python
def _parse_cron(expr: str) -> Tuple[str, str, str, str, str]:    # ◄ tách chuỗi CRON thành 5 trường, trả về bộ 5 chuỗi
    """
    Tách 5 trường từ chuỗi CRON: phút, giờ, ngày-tháng, tháng, thứ.
    Báo lỗi nếu không đúng định dạng
    """
    match = _CRON_RE.match(expr or "")    # ◄ so khớp biểu thức chính quy; `expr or ""` phòng None
    if not match:    # ◄ sai định dạng
        raise ValueError("Chuỗi CRON không hợp lệ (phải có 5 trường).")    # ◄ ném ValueError tiếng Việt
    # Trả về 5 nhóm: minute, hour, day-of-month (DOM), month (MON), day-of-week (DOW).
    # ◄ trả minute, hour, dom, month, dow
    return match.group(1), match.group(2), match.group(3), match.group(4), match.group(5)
```

### Dòng 223–267 — `_dow_to_names`: trường "thứ" của CRON thành tên viết tắt

```python
def _dow_to_names(dow_field: str) -> List[str]:    # ◄ đổi trường thứ (vd "1-5", "MON,WED") thành danh sách tên MON..SUN
    """
    Chuyển trường 'thứ' của CRON thành danh sách tên viết tắt MON..SUN.
    Hỗ trợ số (0..7), tên (MON..SUN), dải (MON-FRI), danh sách (MON,WED,FRI).
    """
    # Bản đồ số->tên: CRON cho phép 0 hoặc 7 đều là Chủ nhật.
    # ◄ bản đồ số sang tên; cả 0 và 7 đều là chủ nhật
    num_map = {0: "SUN", 7: "SUN", 1: "MON", 2: "TUE", 3: "WED", 4: "THU", 5: "FRI", 6: "SAT"}
    # Mảng thứ theo thứ tự tuần để duyệt dải bằng tên (MON-FRI, v.v.).
    order = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"]    # ◄ thứ tự trong tuần, để duyệt dải bằng tên

    field = (dow_field or "").strip().upper()    # ◄ chuẩn hóa: bỏ khoảng trắng đầu/cuối, đổi sang chữ hoa
    # "*" hoặc "?" nghĩa là “mọi thứ”/“không chỉ định” ⇒ không lọc theo thứ ⇒ trả [].
    if field in ("*", "?"):    # ◄ "*" hoặc "?" nghĩa là mọi thứ
        return []    # ◄ trả danh sách rỗng (không lọc theo thứ)

    names: List[str] = []    # ◄ danh sách kết quả, có thể trùng
    try:    # ◄ bắt ValueError từ int() hoặc index() để đổi thành thông báo thống nhất
        # ◄ tách theo dấu phẩy sau khi bỏ khoảng trắng; bỏ phần rỗng
        for part in [p.strip() for p in field.replace(" ", "").split(",") if p.strip()]:
            if "-" in part:    # ◄ có dấu gạch ngang nghĩa là dải
                # Dải: ví dụ "MON-FRI" hoặc "1-5" (số).
                start, end = part.split("-", 1)    # ◄ tách đầu và cuối dải
                if start.isalpha():    # ◄ dải dạng tên (MON-FRI)
                    first, last = order.index(start[:3]), order.index(end[:3])    # ◄ vị trí đầu/cuối trong mảng order (3 ký tự đầu của tên)
                    # Nếu dải “quấn tuần” (vd SAT-MON), ghép đuôi + đầu.
                    # ◄ dải quấn tuần (SAT-MON) thì ghép đuôi với đầu
                    names.extend(order[first:last + 1] if first <= last else order[first:] + order[:last + 1])
                else:
                    first, last = int(start), int(end)    # ◄ dải dạng số
                    numbers = range(first, last + 1) if first <= last \    # ◄ dải số: nếu đầu <= cuối thì range thường
                        else list(range(first, 7)) + list(range(0, last + 1))    # ◄ dải quấn tuần số: first..6 rồi 0..last
                    names.extend(num_map.get(number, "") for number in numbers)    # ◄ đổi từng số sang tên (số lạ thành chuỗi rỗng)
            elif part.isalpha():    # ◄ phần tử đơn dạng tên
                if part[:3] not in order:    # ◄ tên không có trong danh sách
                    raise ValueError(part)    # ◄ ném để rơi vào khối except
                names.append(part[:3])              # Tên (MON, TUE, ...)    # ◄ lấy 3 ký tự đầu (MONDAY -> MON)
            else:
                names.append(num_map.get(int(part), ""))    # Số (0..7) → tên    # ◄ phần tử đơn dạng số
    except ValueError as exc:    # ◄ bắt lỗi
        raise ValueError(f"Trường 'thứ' của CRON không hợp lệ: {dow_field}") from exc    # ◄ đổi thành thông báo tiếng Việt, giữ lỗi gốc

    result: List[str] = []    # ◄ danh sách không trùng
    for name in names:    # ◄ duyệt
        # Loại trùng và bỏ rỗng (“” có thể do số ngoài 0..7).
        if name and name not in result:    # ◄ bỏ tên rỗng và tên đã có
            result.append(name)
    return result    # ◄ trả về
```

### Dòng 270–283 — `_safe_time`

```python
def _safe_time(minute: str, hour: str) -> str:    # ◄ đổi giờ/phút CRON thành "HH:MM" cho schtasks
    """Chuẩn hoá giờ/phút → 'HH:MM' cho schtasks /ST (nếu '*' thì 00)."""
    def clamp(text: str, upper: int) -> int:    # ◄ hàm con ép số vào khoảng 0..upper
        try:
            value = int(text)    # ◄ đổi sang số nguyên
        except ValueError as exc:    # ◄ không phải số
            # ◄ báo lỗi tiếng Việt
            raise ValueError(f"Giá trị giờ/phút của CRON không hợp lệ: {text}") from exc
        return min(max(value, 0), upper)    # ◄ giới hạn trong 0..upper

    # Nếu hour là "*", chọn 00. Ngược lại ép về 0..23.
    hours = 0 if hour == "*" else clamp(hour, 23)    # ◄ giờ "*" thì lấy 0; còn lại tối đa 23
    # minute là "*" hoặc kiểu mỗi-N-phút (“*/N”) thì chọn 00; còn lại ép về 0..59.
    minutes = 0 if minute == "*" or minute.startswith("*/") else clamp(minute, 59)    # ◄ phút "*" hoặc "*/N" thì lấy 0; còn lại tối đa 59
    return f"{hours:02d}:{minutes:02d}"    # ◄ định dạng 2 chữ số
```

### Dòng 286–306 — `cron_to_schtasks_args` (1): mỗi N phút

```python
def cron_to_schtasks_args(expr: str) -> Dict[str, str]:    # ◄ nhận chuỗi CRON, trả từ điển mô tả lịch: type, st (giờ bắt đầu), mo, dlist, dom...
    """
    Ánh xạ CRON (5 trường) sang tham số schtasks:
      - Mỗi N phút:  */N * * * *  → /SC DAILY /ST 00:01 /RI N /DU 24:00
      - Hằng ngày   :   M H * * *  → /SC DAILY  /ST H:M
      - Hằng tuần   :   M H * * D  → /SC WEEKLY /D Dlist /ST H:M
      - Hàng tháng  :   M H DOM * * → /SC MONTHLY /D DOM /ST H:M (chỉ 1 ngày)
    Ném ValueError với thông báo tiếng Việt nếu mẫu CRON không được hỗ trợ.
    """
    minute, hour, dom, mon, dow = _parse_cron(expr)    # ◄ tách 5 trường

    # Mỗi N phút: chỉ hỗ trợ mẫu đúng “*/N * * * *”.
    # ◄ mẫu "*/N * * * *": mỗi N phút
    if minute.startswith("*/") and hour == "*" and dom == "*" and mon == "*" and dow == "*":
        try:    # ◄ bắt lỗi chuyển số
            every = int(minute[2:])    # ◄ lấy N sau "*/"
            if every <= 0:    # ◄ N phải dương
                raise ValueError    # ◄ ném để vào except
        except ValueError as exc:
            # ◄ thông báo lỗi
            raise ValueError("CRON không hợp lệ: '*/N * * * *' yêu cầu N > 0.") from exc
        # Bắt đầu 00:01 để tránh trùng mốc 00:00 của các lịch khác.
        # ◄ lịch MINUTE: bắt đầu 00:01, lặp mỗi N phút; "du" là thời lượng 24 giờ cho tương thích kiểu schtasks cũ
        return {"type": "MINUTE", "st": "00:01", "mo": str(every), "du": "24:00"}
```

### Dòng 308–335 — `cron_to_schtasks_args` (2): hằng tuần, hằng ngày, hằng tháng

```python
    # Hằng tuần: có chỉ định DOW; không chỉ định DOM, MON; có HOUR cố định; MINUTE không phải “*/N”.
    day_names = _dow_to_names(dow)    # ◄ tên các thứ
    # ◄ lịch hàng tuần: có thứ, ngày-tháng và tháng là "*", giờ cố định, phút không phải "*/N"
    if day_names and dom == "*" and mon == "*" and hour != "*" and not minute.startswith("*/"):
        # ◄ trả loại WEEKLY với danh sách thứ nối bằng dấu phẩy
        return {"type": "WEEKLY", "st": _safe_time(minute, hour), "dlist": ",".join(day_names)}

    # Hằng ngày: không chỉ định DOM, MON, DOW (hoặc “?”), giờ cố định, phút không phải “*/N”.
    # ◄ lịch hàng ngày
    if dom == "*" and mon == "*" and dow in ("*", "?") and hour != "*" and not minute.startswith("*/"):
        return {"type": "DAILY", "st": _safe_time(minute, hour)}    # ◄ trả loại DAILY

    # Hàng tháng (DOM = 1..31)
    if mon == "*" and dow in ("*", "?") and hour != "*" and dom not in ("*", "?"):    # ◄ lịch hàng tháng: có ngày trong tháng
        if "," in dom or "-" in dom:    # ◄ không hỗ trợ nhiều ngày
            # ◄ thông báo lỗi
            raise ValueError("CRON hàng tháng chỉ hỗ trợ 1 ngày cố định (vd: '0 2 1 * *').")
        try:
            day_number = int(dom)    # ◄ đổi ngày sang số
            if not 1 <= day_number <= 31:    # ◄ phải trong 1..31
                raise ValueError    # ◄ ném để vào except
        except ValueError as exc:
            raise ValueError("Giá trị ngày-tháng (DOM) không hợp lệ 1..31.") from exc    # ◄ thông báo lỗi
        # ◄ trả loại MONTHLY
        return {"type": "MONTHLY", "st": _safe_time(minute, hour), "dom": str(day_number)}

    # Các mẫu CRON phức tạp hơn (đồng thời ràng buộc DOM + DOW, bước ở giờ, “L”, “#”, v.v.) chưa hỗ trợ.
    raise ValueError("CRON chưa hỗ trợ ánh xạ sang schtasks (mẫu quá phức tạp).")    # ◄ mẫu không hỗ trợ


# =============================================================================
# Định nghĩa tác vụ Task Scheduler dạng XML
# =============================================================================
```

Ví dụ: `"0 0 * * 0"` -> `{"type": "WEEKLY", "st": "00:00", "dlist": "SUN"}`; `"*/15 * * * *"` -> `{"type": "MINUTE", "st": "00:01", "mo": "15", "du": "24:00"}`; `"30 0 * * 1-6"` -> WEEKLY với `dlist` `"MON,TUE,WED,THU,FRI,SAT"`. `_save_schedule` (dòng 1014) gọi hàm này để từ chối CRON không đổi được trước khi lưu.

### Dòng 337–340 — Bảng tên thứ và tháng cho XML

```python
# ◄ tên thứ viết tắt -> tên đầy đủ dùng làm thẻ XML
_WEEKDAY_XML = {"MON": "Monday", "TUE": "Tuesday", "WED": "Wednesday", "THU": "Thursday",
                "FRI": "Friday", "SAT": "Saturday", "SUN": "Sunday"}
# ◄ 12 tên tháng; tác vụ hàng tháng phải liệt kê đủ cả 12 tháng
_MONTHS_XML = ("January", "February", "March", "April", "May", "June", "July", "August",
               "September", "October", "November", "December")
```

### Dòng 343–378 — `build_task_xml` (1): chọn trigger theo loại lịch

```python
def build_task_xml(cron_expr: str, command: str, arguments: str, user: str, *,    # ◄ dựng XML định nghĩa tác vụ từ CRON
                   description: str = "", now: Optional[datetime] = None,
                   wake_to_run: Optional[bool] = None) -> str:
    # ◄ Hàm nhận biểu thức CRON, chương trình, tham số, tài khoản chạy; trả chuỗi XML
    """
    Dựng tệp XML định nghĩa một tác vụ Task Scheduler từ biểu thức CRON.

    Vì sao dùng XML thay cho `schtasks /Create /TR "<lệnh>"`:
      - /TR giới hạn 261 ký tự cho CẢ chương trình lẫn tham số; trong XML chúng là hai trường riêng,
        tham số dài tới hàng nghìn ký tự.
      - Lịch "mỗi N phút" của schtasks (/SC DAILY /ST 00:01 /RI N /DU 24:00) chỉ bắt đầu chuỗi lặp của
        một ngày khi lượt 00:01 của ngày đó được kích hoạt. Máy ngủ/tắt lúc nửa đêm là cả ngày hôm đó
        KHÔNG có bản sao lưu LOG nào. Ở đây dùng một trigger lặp vô thời hạn nên không phụ thuộc nửa đêm.
      - Bật StartWhenAvailable (lượt bị lỡ do máy ngủ/tắt chạy bù khi máy thức dậy), cho phép chạy khi
        dùng pin, không chạy chồng hai lượt, giới hạn thời gian chạy.
    Tệp KHÔNG chứa mật khẩu: tài khoản chạy tác vụ được nhập qua /RU /RP lúc tạo.
    """
    schedule = cron_to_schtasks_args(cron_expr)    # ◄ đổi CRON sang mô tả lịch
    start = f"{(now or datetime.now()).date().isoformat()}T{schedule['st']}:00"    # ◄ thời điểm bắt đầu: hôm nay + giờ lịch (định dạng ISO)
    if schedule["type"] == "MINUTE":    # ◄ lịch mỗi N phút
        # ◄ TimeTrigger lặp vô thời hạn mỗi N phút (không phụ thuộc mốc nửa đêm)
        trigger = (f"<TimeTrigger><Repetition><Interval>PT{int(schedule['mo'])}M</Interval>"
                   f"<StopAtDurationEnd>false</StopAtDurationEnd></Repetition>"
                   f"<StartBoundary>{start}</StartBoundary><Enabled>true</Enabled></TimeTrigger>")
    elif schedule["type"] == "DAILY":    # ◄ hàng ngày
        # ◄ CalendarTrigger theo ngày
        trigger = (f"<CalendarTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled>"
                   f"<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger>")
    elif schedule["type"] == "WEEKLY":    # ◄ hàng tuần
        # ◄ mỗi thứ là một thẻ rỗng (<Monday />...)
        days = "".join(f"<{_WEEKDAY_XML[name]} />" for name in schedule["dlist"].split(","))
        # ◄ CalendarTrigger theo tuần
        trigger = (f"<CalendarTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled>"
                   f"<ScheduleByWeek><DaysOfWeek>{days}</DaysOfWeek><WeeksInterval>1</WeeksInterval>"
                   f"</ScheduleByWeek></CalendarTrigger>")
    elif schedule["type"] == "MONTHLY":    # ◄ hàng tháng
        months = "".join(f"<{month} />" for month in _MONTHS_XML)    # ◄ đủ 12 tháng
        # ◄ CalendarTrigger theo tháng
        trigger = (f"<CalendarTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled>"
                   f"<ScheduleByMonth><DaysOfMonth><Day>{int(schedule['dom'])}</Day></DaysOfMonth>"
                   f"<Months>{months}</Months></ScheduleByMonth></CalendarTrigger>")
    else:    # ◄ loại không biết
```

### Dòng 379–408 — `build_task_xml` (2): ghép tài liệu XML

```python
        raise ValueError("Không hỗ trợ loại CRON này.")
    if len(arguments) > TASK_ARGUMENTS_MAX_LENGTH:    # ◄ tham số quá dài
        raise ValueError("Tham số của tác vụ quá dài.")
    wake = TASK_WAKE_TO_RUN if wake_to_run is None else wake_to_run    # ◄ wake_to_run không truyền thì dùng hằng TASK_WAKE_TO_RUN
    return (    # ◄ trả chuỗi XML ghép từ nhiều đoạn
        '<?xml version="1.0" encoding="UTF-16"?>\n'    # ◄ tiêu đề XML, khai báo UTF-16 (tệp sẽ được ghi bằng utf-16)
        '<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">\n'
        # ◄ mô tả tác vụ, đã thoát ký tự đặc biệt
        f"  <RegistrationInfo><Description>{xml_escape(description)}</Description></RegistrationInfo>\n"
        f"  <Triggers>{trigger}</Triggers>\n"    # ◄ các trigger
        '  <Principals><Principal id="Author">'
        # ◄ tài khoản chạy; LogonType=Password nghĩa là chạy dù người dùng có đăng nhập hay không
        f"<UserId>{xml_escape(user)}</UserId><LogonType>Password</LogonType>"
        "<RunLevel>HighestAvailable</RunLevel></Principal></Principals>\n"    # ◄ RunLevel HighestAvailable: chạy với quyền cao nhất của tài khoản
        "  <Settings>"
        "<MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>"    # ◄ không chạy chồng hai lượt (bỏ lượt mới nếu lượt cũ chưa xong)
        "<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>"    # ◄ vẫn chạy khi dùng pin
        "<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>"
        "<AllowHardTerminate>true</AllowHardTerminate>"
        "<StartWhenAvailable>true</StartWhenAvailable>"    # ◄ StartWhenAvailable: lượt lỡ do máy tắt/ngủ chạy bù khi máy lên
        "<RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>"
        "<IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>"
        "<AllowStartOnDemand>true</AllowStartOnDemand>"
        "<Enabled>true</Enabled><Hidden>false</Hidden><RunOnlyIfIdle>false</RunOnlyIfIdle>"
        f"<WakeToRun>{'true' if wake else 'false'}</WakeToRun>"    # ◄ WakeToRun theo hằng
        f"<ExecutionTimeLimit>{TASK_EXECUTION_TIME_LIMIT}</ExecutionTimeLimit>"    # ◄ giới hạn thời gian chạy
        "<Priority>7</Priority></Settings>\n"
        '  <Actions Context="Author"><Exec>'    # ◄ hành động: chương trình và tham số
        # ◄ lệnh và tham số đã thoát ký tự XML
        f"<Command>{xml_escape(command)}</Command><Arguments>{xml_escape(arguments)}</Arguments>"
        "</Exec></Actions>\n"
        "</Task>\n"
    )
```

XML **không chứa mật khẩu**: tài khoản chạy tác vụ được cấp qua `schtasks /Create ... /RU /RP` ở `_task_creation_lines`. Lý do dùng XML thay `/TR` nằm trong docstring (dòng 339-351).

### Dòng 411–419 — `_MachineProtector`

```python
class _MachineProtector(DPAPIProtector):    # ◄ lớp con của DPAPIProtector dùng phạm vi MÁY
    # ◄ Docstring giải thích: mọi tài khoản trên máy giải mã được
    """DPAPI phạm vi MÁY: mọi tài khoản trên máy này giải mã được (quyền đọc tệp do icacls giới hạn)."""
    ENTROPY = SQL_CREDENTIAL_ENTROPY    # ◄ entropy khớp với script PS1
    FLAGS = 0x1 | 0x4       # UI_FORBIDDEN | LOCAL_MACHINE    # ◄ cờ: 0x1 = không hiện hộp thoại, 0x4 = bảo vệ theo máy (CRYPTPROTECT_LOCAL_MACHINE)


# =============================================================================
# Ghép dòng lệnh Windows an toàn
# =============================================================================
```

Cờ `LOCAL_MACHINE` cần thiết vì tác vụ có thể chạy bằng tài khoản Windows khác với người đang mở phần mềm; mã hóa theo tài khoản người dùng sẽ khiến script không giải mã được.

### Dòng 421–439 — `escape_for_cmd`

```python
def escape_for_cmd(command_line: str, *, batch_file: bool) -> str:    # ◄ thoát ký tự đặc biệt của cmd.exe trong một dòng lệnh
    """
    Thoát các ký tự đặc biệt của cmd.exe trong một dòng lệnh đã ghép bằng subprocess.list2cmdline.
    - Ngoài vùng nháy kép: & | < > ^ ( ) phải có dấu ^ đứng trước.
    - Trong tệp .cmd: % phải viết thành %% (kể cả trong vùng nháy kép).
    """
    result: List[str] = []    # ◄ danh sách ký tự kết quả
    in_quotes = False    # ◄ cờ đang ở trong dấu nháy kép
    for character in command_line:    # ◄ duyệt từng ký tự
        if character == '"':    # ◄ gặp nháy kép
            in_quotes = not in_quotes    # ◄ đảo cờ
            result.append(character)    # ◄ giữ nguyên ký tự
        elif character == "%" and batch_file:    # ◄ % trong tệp .cmd phải thành %%
            result.append("%%")
        elif not in_quotes and character in "&|<>^()":    # ◄ ngoài nháy kép, các ký tự & | < > ^ ( ) thêm ^ phía trước
            result.append("^" + character)    # ◄ thêm dấu ^
        else:
            result.append(character)    # ◄ ký tự thường
    return "".join(result)    # ◄ ghép lại
```

### Dòng 442–453 — `normalize_windows_directory`

```python
def normalize_windows_directory(path: str) -> str:    # ◄ chuẩn hóa thư mục: dùng \, bỏ \ thừa, luôn có \ ở cuối
    """
    Chuẩn hoá đường dẫn thư mục Windows: đổi '/' -> '\\', gộp các '\\' thừa, thêm '\\' cuối.
    Giữ nguyên hai dấu '\\' đầu của đường dẫn mạng (UNC: \\\\server\\share).
    """
    text = (path or "").strip().replace("/", "\\")    # ◄ đổi / sang \ và bỏ khoảng trắng
    if not text:    # ◄ rỗng
        return ""    # ◄ trả ""
    is_unc = text.startswith("\\\\")    # ◄ có phải đường dẫn mạng (UNC) bắt đầu bằng \\
    body = re.sub(r"\\{2,}", r"\\", text.lstrip("\\") if is_unc else text)    # ◄ gộp nhiều \ liên tiếp thành một (UNC thì bỏ hết \ đầu rồi thêm lại)
    text = ("\\\\" + body) if is_unc else body    # ◄ UNC thì thêm đúng hai \ đầu
    return text if text.endswith("\\") else text + "\\"    # ◄ bảo đảm kết thúc bằng \
```

Ví dụ: `"E:/SQL_Backup"` -> `"E:\SQL_Backup\"`; `"\\\\srv\\\\share"` -> `"\\srv\share\"`. Giá trị này được ghép trực tiếp với `{database}\{subdir}` ở `backup_manual_in_thread`, nên dấu `\` cuối là bắt buộc.

### Dòng 456–483 — Lớp `ScheduleFrame`: hằng nhãn và trạng thái ban đầu

```python
class ScheduleFrame(BackupFrame):    # ◄ khung Lịch Backup
    """
    Khung “Kịch bản Backup”:
      - Chọn DB, thư mục backup
      - Lịch CRON (tham khảo → ánh xạ schtasks)
      - Tạo script PS1 (ghi lịch sử)
      - Tạo/Xoá Task (run whether user is logged on or not) → bắt buộc nhập RU/RP
      - Hiển thị lệnh để copy
      - Backup thủ công
    """

    # ◄ Nhãn của nút gạt chọn cách lập lịch
    # Nhãn của nút gạt chọn cách lập lịch sao lưu
    MODE_WINDOWS = "Task Scheduler (Windows)"    # ◄ nhãn cách 1: Task Scheduler của Windows
    MODE_AGENT = "SQL Server Agent"    # ◄ nhãn cách 2: SQL Server Agent

    def __init__(self, parent, owner_page):    # ◄ nhận khung cha và trang DatabasePage chủ
        super().__init__(parent, owner_page)    # ◄ lớp cha dựng khung, gắn self.owner

        self.current_db: Optional[str] = None   # Tên DB đang chọn    # ◄ tên CSDL đang chọn (None nếu chưa có)
        # ◄ bảo đảm cấu hình có nhánh "per_db" (cấu hình riêng từng CSDL)
        self.owner.settings.setdefault("per_db", {})  # Đảm bảo có nhánh cấu hình theo DB.

        # Tình trạng SQL Server Agent của máy chủ đang kết nối (None = chưa kiểm tra / chưa kết nối)
        self._agent_status = None    # ◄ tình trạng SQL Server Agent của máy chủ (None = chưa kiểm tra)
        # ◄ số thứ tự lượt kiểm tra Agent; kết quả của lượt cũ bị bỏ qua
        self._agent_check_token = 0     # Bỏ qua kết quả kiểm tra cũ khi kết nối thay đổi liên tiếp

        # Layout tổng thể: hàng 6 chiếm trọng số (log), cột 0 giãn
        self.grid_rowconfigure(6, weight=1)    # ◄ hàng 6 (hộp log) giãn theo chiều cao
        self.grid_columnconfigure(0, weight=1)    # ◄ cột 0 giãn ngang
```

### Dòng 485–514 — `__init__`: tiêu đề, nút gạt, dựng các cụm giao diện

```python
        # Tiêu đề
        # ◄ tiêu đề trang; ".grid" ở dòng dưới đặt vào hàng 0 bên trái
        ctk.CTkLabel(self, text="Kịch bản Backup", font=ctk.CTkFont(size=18, weight="bold"))\
            .grid(row=0, column=0, padx=16, pady=(16, 8), sticky="w")

        # Nút gạt chọn cách lập lịch, đặt bên phải tiêu đề. Chỉ hiện khi máy chủ có SQL Server Agent
        # (máy chủ Express chỉ có một cách là Task Scheduler nên không cần chọn).
        self.scheduler_mode = ctk.CTkSegmentedButton(    # ◄ nút gạt hai trạng thái ở bên phải tiêu đề (CTkSegmentedButton)
            self, values=[self.MODE_WINDOWS, self.MODE_AGENT], command=self._show_scheduler_mode)
        self.scheduler_mode.grid(row=0, column=0, padx=16, pady=(16, 8), sticky="e")    # ◄ cùng hàng 0 nhưng căn phải
        self.scheduler_mode.set(self.MODE_WINDOWS)    # ◄ mặc định chọn Task Scheduler
        # ◄ cờ: người dùng đã tự chọn thì không tự chuyển khung nữa
        self._mode_chosen_by_user = False   # Người dùng đã tự chọn thì không tự chuyển nữa

        # Dựng các cụm UI chính
        self._build_db_selector(row=1)    # ◄ dựng cụm chọn CSDL (hàng 1)
        self._build_storage(row=2)    # ◄ dựng cụm thư mục lưu trữ (hàng 2)
        self._build_schedule(row=3)    # ◄ dựng cụm CRON (hàng 3)
        self._build_manual_backup(row=4)    # ◄ dựng cụm sao lưu thủ công (hàng 4)
        # Hai khung lập lịch dùng CHUNG hàng 5, mỗi lúc chỉ hiện một khung (theo nút gạt ở trên)
        self._build_task_scheduler(row=5)    # ◄ dựng khung Task Scheduler (hàng 5)
        self._build_agent_jobs(row=5)    # ◄ dựng khung SQL Server Agent cũng ở hàng 5
        # ◄ ẩn nút gạt cho tới khi biết máy chủ có Agent
        hide_grid_widget(self.scheduler_mode)   # Ẩn cho tới khi biết máy chủ có Agent

        # Hộp log trạng thái dưới cùng (chiếm toàn bộ chiều cao còn lại)
        self.status_box = LogBox(self, width=1, height=1, wrap="word",    # ◄ hộp log chỉ đọc; nội dung ghi từ mọi luồng đều an toàn
                                 font=ctk.CTkFont(family="Consolas", size=11))
        self.status_box.grid(row=6, column=0, padx=16, pady=(6, 16), sticky="nsew")    # ◄ chiếm hàng 6, giãn bốn phía
        # ◄ dòng hướng dẫn đầu tiên
        self._log("• Chọn CSDL, nhập thư mục đích, cấu hình CRON, tạo PS1, lập lịch bằng schtasks, hoặc backup thủ công.")

        # Khởi tạo lựa chọn DB đầu tiên (nếu có)
        self._init_db_selection()    # ◄ chọn CSDL đầu tiên và nạp form
```

Hai khung Task Scheduler và Agent **dùng chung hàng 5**: mỗi lúc chỉ một khung được `grid`, khung kia bị `hide_grid_widget` (xem `src/gui/dpi.py`, hàm này nhớ vị trí để `show_grid_widget` đặt lại đúng chỗ).

### Dòng 516–536 — `_build_db_selector`: chọn CSDL

```python
    # ------------------------ Khối UI: chọn DB ------------------------

    def _build_db_selector(self, row: int):    # ◄ dựng khung chọn CSDL
        """
        Frame chứa combobox lựa chọn DB để backup
        """
        wrap = ctk.CTkFrame(self)    # ◄ khung viền
        wrap.grid(row=row, column=0, padx=16, pady=8, sticky="ew")    # ◄ đặt vào hàng `row` của khung chính
        wrap.grid_columnconfigure(1, weight=1)    # ◄ cột 1 (combobox) giãn

        # ◄ nhãn
        ctk.CTkLabel(wrap, text="Chọn CSDL:").grid(row=0, column=0, padx=(12, 8), pady=8, sticky="e")

        # Combobox chọn DB (danh sách DB “đã chọn” từ owner) – thay đổi gọi _on_change_db
        # ◄ combobox chỉ đọc, giá trị lấy từ danh sách CSDL đã chọn ở trang Kết nối
        self.cbo_db = ctk.CTkComboBox(wrap, values=self._database_choices() or [""], width=260,
                                      # ◄ đổi lựa chọn thì nạp lại form của CSDL đó; lambda bỏ tham số giá trị truyền vào
                                      state="readonly", command=lambda _value: self._on_change_db())
        self.cbo_db.grid(row=0, column=1, padx=8, pady=8, sticky="w")
        self.cbo_db.set("")    # ◄ chưa chọn gì

        # Nút tải lại danh sách DB (nếu bên owner thay đổi)
        # ◄ nút tải lại danh sách (khi trang khác thêm/bớt CSDL)
        ctk.CTkButton(wrap, text="↻ Tải danh sách CSDL", command=self._reload_db_list)\
            .grid(row=0, column=2, padx=8, pady=8, sticky="w")
```

### Dòng 538–562 — `_build_storage`: thư mục lưu trữ

```python
    # --------------------- Khối UI: thư mục lưu trữ ---------------------

    def _build_storage(self, row: int):    # ◄ dựng khung thư mục lưu trữ
        """
        Frame cấu hình thư mục lưu trữ các tệp backup
        """
        wrap = ctk.CTkFrame(self)    # ◄ khung viền
        wrap.grid(row=row, column=0, padx=16, pady=8, sticky="ew")
        wrap.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(wrap, text="Thư mục lưu trữ (trên máy SQL Server):")\    # ◄ nhãn chú rõ thư mục nằm trên MÁY SQL SERVER
            .grid(row=0, column=0, padx=(12, 8), pady=8, sticky="e")
        self.ent_dir = ctk.CTkEntry(wrap, width=460,    # ◄ ô nhập đường dẫn thư mục
                                    # ◄ gợi ý định dạng, gồm cả đường dẫn mạng UNC
                                    placeholder_text=r"VD: E:\SQL_Backup\ hoặc \\server\share\backup")
        self.ent_dir.grid(row=0, column=1, padx=8, pady=8, sticky="w")

        ctk.CTkButton(wrap, text="Chọn thư mục", command=self._choose_local_dir)\    # ◄ nút mở hộp thoại chọn thư mục cục bộ
            .grid(row=0, column=2, padx=8, pady=8, sticky="w")

        # ◄ nút thử quyền ghi của SQL Server vào thư mục này
        self.btn_test_dir = ctk.CTkButton(wrap, text="Kiểm tra quyền ghi từ SQL Server",
                                          command=self._test_write_perm_model)
        self.btn_test_dir.grid(row=1, column=1, padx=8, pady=(0, 8), sticky="w")    # ◄ đặt ở hàng 1, dưới ô nhập

        # Khi rời ô nhập, tự lưu config vào per_db[current_db]["backup_dir"]
        # ◄ rời ô nhập thì tự lưu thư mục vào cấu hình của CSDL hiện tại
        self.ent_dir.bind("<FocusOut>", lambda _event: self._persist_for_current_db())
```

### Dòng 564–601 — `_build_schedule`: ba ô CRON

```python
    # --------------------- Khối UI: lịch (CRON tham khảo) ---------------------

    def _build_schedule(self, row: int):    # ◄ dựng khung lịch CRON
        """
        Frame cấu hình lịch backup theo chuỗi CRON
        """
        wrap = ctk.CTkFrame(self)    # ◄ khung viền
        wrap.grid(row=row, column=0, padx=16, pady=8, sticky="ew")
        wrap.grid_columnconfigure(1, weight=1)    # ◄ cột 1 giãn
        wrap.grid_columnconfigure(2, weight=1)    # ◄ cột 2 (ghi chú) giãn

        # 3 ô cron: full/diff/log
        # ◄ nhãn lịch FULL
        ctk.CTkLabel(wrap, text="Lịch FULL (CRON):").grid(row=0, column=0, padx=(12, 8), pady=6, sticky="e")
        self.ent_full = ctk.CTkEntry(wrap, width=320)    # ◄ ô nhập CRON của FULL
        self.ent_full.grid(row=0, column=1, padx=8, pady=6, sticky="w")

        # ◄ nhãn và ô DIFF
        ctk.CTkLabel(wrap, text="Lịch DIFF (CRON):").grid(row=1, column=0, padx=(12, 8), pady=6, sticky="e")
        self.ent_diff = ctk.CTkEntry(wrap, width=320)
        self.ent_diff.grid(row=1, column=1, padx=8, pady=6, sticky="w")

        # ◄ nhãn và ô LOG
        ctk.CTkLabel(wrap, text="Lịch LOG (CRON):").grid(row=2, column=0, padx=(12, 8), pady=6, sticky="e")
        self.ent_log = ctk.CTkEntry(wrap, width=320)
        self.ent_log.grid(row=2, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkButton(wrap, text="💾 Lưu lịch", command=self._save_schedule)\    # ◄ nút lưu lịch (kiểm tra CRON rồi ghi cấu hình)
            .grid(row=3, column=1, padx=8, pady=(6, 8), sticky="w")

        # Ghi chú ví dụ CRON
        cron_note = (    # ◄ ghi chú ví dụ CRON, nhiều dòng
            "CRON 5 trường: phút giờ ngày-tháng tháng thứ\n"
            "Ví dụ:\n"
            "      0 0 * * 0      → Chủ nhật 00:00 (FULL)\n"
            "      30 0 * * 1-6   → T2–T7 00:30 (DIFF)\n"
            "      */15 * * * *   → Mỗi 15 phút (LOG)\n"
            "      0 2 1 * *      → Mùng 1 hàng tháng vào lúc 02:00"
        )
        ctk.CTkLabel(wrap, text=cron_note, justify="left", anchor="nw")\    # ◄ nhãn ghi chú đặt ở cột 2 trải 4 hàng
            .grid(row=0, column=2, rowspan=4, padx=12, pady=6, sticky="nsew")
```

### Dòng 603–623 — `_build_manual_backup`

```python
    # --------------------- Khối UI: backup thủ công ---------------------

    def _build_manual_backup(self, row: int):    # ◄ dựng khung sao lưu thủ công
        """
        Frame chức năng backup thủ công
        """
        wrap = ctk.CTkFrame(self)    # ◄ khung viền
        wrap.grid(row=row, column=0, padx=16, pady=8, sticky="ew")

        ctk.CTkLabel(wrap, text="Backup thủ công:", font=ctk.CTkFont(weight="bold"))\    # ◄ nhãn khung
            .grid(row=0, column=0, padx=12, pady=(10, 6), sticky="w")

        # Chọn chế độ để backup
        ctk.CTkLabel(wrap, text="Kiểu:").grid(row=1, column=0, padx=(12, 8), pady=6, sticky="e")
        # ◄ combobox chọn loại FULL, DIFF hoặc LOG
        self.cbo_type = ctk.CTkComboBox(wrap, values=["FULL", "DIFF", "LOG"], width=120, state="readonly")
        self.cbo_type.grid(row=1, column=1, padx=8, pady=6, sticky="w")
        self.cbo_type.set("FULL")    # ◄ mặc định FULL

        # Nút chạy backup
        # ◄ nút chạy
        self.btn_manual = ctk.CTkButton(wrap, text="Chạy backup", command=self._run_manual_backup)
        self.btn_manual.grid(row=1, column=2, padx=8, pady=6, sticky="w")
```

### Dòng 625–664 — `_build_task_scheduler` (1): khung, instance, số stripe, nơi lưu PS1

```python
    # --------------------- Khối UI: Task Scheduler ---------------------

    def _build_task_scheduler(self, row: int):    # ◄ dựng khung Task Scheduler
        """
        Frame thiết lập cấu hình tự động backup cùng với Task Scheduler
        """
        wrap = ctk.CTkFrame(self)    # ◄ khung viền
        # Giữ tham chiếu để nút gạt "Task Scheduler | SQL Server Agent" ẩn/hiện khung này
        self.task_frame = wrap    # ◄ giữ tham chiếu để nút gạt ẩn/hiện
        wrap.grid(row=row, column=0, padx=16, pady=8, sticky="ew")    # ◄ đặt vào hàng 5
        wrap.grid_columnconfigure(1, weight=1)    # ◄ cột 1 giãn
        wrap.grid_columnconfigure(3, weight=1)    # ◄ cột 3 giãn

        # ◄ nhãn tiêu đề khung
        ctk.CTkLabel(wrap, text="Task Scheduler (Windows)", font=ctk.CTkFont(weight="bold"))\
            .grid(row=0, column=0, padx=12, pady=(10, 6), sticky="w")

        # Thông số chính: Instance, số file stripe, vị trí lưu PS1
        # ◄ nhãn và ô SQL Instance
        ctk.CTkLabel(wrap, text="SQL Instance:").grid(row=1, column=0, padx=(12, 8), pady=6, sticky="e")
        self.ent_instance = ctk.CTkEntry(wrap, width=240)    # ◄ ô nhập tên instance
        self.ent_instance.grid(row=1, column=1, padx=8, pady=6, sticky="w")

        # ◄ số tệp stripe
        ctk.CTkLabel(wrap, text="Số strips (file):").grid(row=1, column=2, padx=(12, 8), pady=6, sticky="e")
        self.spn_stripes = ctk.CTkEntry(wrap, width=80)    # ◄ ô nhập (dùng CTkEntry vì không có spinbox)
        self.spn_stripes.grid(row=1, column=3, padx=8, pady=6, sticky="w")

        # ◄ nhãn nơi lưu script
        ctk.CTkLabel(wrap, text="Lưu script powershell vào:").grid(row=2, column=0, padx=(12, 8), pady=6, sticky="e")
        # ◄ ô nhập đường dẫn PS1
        self.ent_ps1 = ctk.CTkEntry(wrap, width=420, placeholder_text=r"VD: C:\Scripts\Backup-Db.ps1")
        self.ent_ps1.grid(row=2, column=1, columnspan=2, padx=8, pady=6, sticky="w")
        # ◄ nút chọn nơi lưu bằng hộp thoại "Save as"
        ctk.CTkButton(wrap, text="Thay đổi vị trí lưu", command=self._choose_ps1_path)\
            .grid(row=2, column=3, padx=8, pady=6, sticky="w")

        # Run whether user... (mặc định True, không cho tắt)
        self.chk_run_always_var = ctk.BooleanVar(value=True)    # ◄ biến Tk BooleanVar cho ô tích; mặc định bật
        checkbox = ctk.CTkCheckBox(    # ◄ ô tích "Run whether user is logged on or not"
            wrap,
            text="Run whether user is logged on or not (chạy nền, cần User/Password)",
            variable=self.chk_run_always_var
        )
        checkbox.grid(row=3, column=0, columnspan=2, padx=8, pady=(0, 8), sticky="w")    # ◄ đặt ô tích
        checkbox.configure(state="disabled")  # Không cho tắt    # ◄ khóa lại: không cho tắt (tác vụ luôn chạy nền)
```

### Dòng 666–699 — `_build_task_scheduler` (2): tài khoản và nút thao tác

```python
        # User/Pass của Windows (bắt buộc khi dùng run whether...)
        # ◄ nhãn và ô tên tài khoản Windows chạy tác vụ
        ctk.CTkLabel(wrap, text="User (DOMAIN\\User hoặc User):").grid(row=4, column=0, padx=(12, 8), pady=6, sticky="e")
        self.ent_user = ctk.CTkEntry(wrap, width=240)    # ◄ ô nhập user
        self.ent_user.grid(row=4, column=1, padx=8, pady=6, sticky="w")

        # ◄ nhãn và ô mật khẩu Windows
        ctk.CTkLabel(wrap, text="Password:").grid(row=4, column=2, padx=(12, 8), pady=6, sticky="e")
        self.ent_pass = ctk.CTkEntry(wrap, width=180, show="*")    # ◄ show="*" che ký tự
        self.ent_pass.grid(row=4, column=3, padx=8, pady=6, sticky="w")

        # SQL Auth (tuỳ chọn) – dùng khi tài khoản Windows KHÔNG có quyền trên SQL
        # ◄ nhãn tài khoản SQL (dùng khi tài khoản Windows không có quyền trên SQL)
        ctk.CTkLabel(wrap, text="SQL User (khi tài khoản windows ko có quyền đăng nhập SQL Server):")\
            .grid(row=5, column=0, padx=(12, 8), pady=6, sticky="e")
        self.ent_sql_user = ctk.CTkEntry(wrap, width=240)    # ◄ ô nhập SQL user
        self.ent_sql_user.grid(row=5, column=1, padx=8, pady=6, sticky="w")

        # ◄ nhãn và ô mật khẩu SQL
        ctk.CTkLabel(wrap, text="SQL Pass:").grid(row=5, column=2, padx=(12, 8), pady=6, sticky="e")
        self.ent_sql_pass = ctk.CTkEntry(wrap, width=180, show="*")    # ◄ show="*" che ký tự
        self.ent_sql_pass.grid(row=5, column=3, padx=8, pady=6, sticky="w")

        # Nút thao tác
        button_row = 6    # ◄ số hàng của dãy nút đầu
        ctk.CTkButton(wrap, text="✍️ Tạo file script", command=self._generate_ps1)\    # ◄ tạo tệp script PS1
            .grid(row=button_row, column=1, padx=8, pady=(8, 8), sticky="w")
        # ◄ kiểm tra task đã tồn tại chưa
        self.btn_check_tasks = ctk.CTkButton(wrap, text="🔍 Kiểm tra task", command=self._check_tasks)
        self.btn_check_tasks.grid(row=button_row, column=2, padx=8, pady=(8, 8), sticky="w")
        # ◄ hiển thị các lệnh để người dùng tự copy chạy
        ctk.CTkButton(wrap, text="📋 Hiển thị lệnh tạo (copy chạy Admin)", command=self._show_commands)\
            .grid(row=button_row, column=3, padx=8, pady=(8, 8), sticky="w")

        # ◄ tạo task (xin quyền Administrator)
        ctk.CTkButton(wrap, text="🛡️ Tạo schtasks (yêu cầu quyền Admin)", command=self._create_tasks_elevated)\
            .grid(row=button_row + 1, column=1, padx=8, pady=(0, 8), sticky="w")
        # ◄ xóa task (xin quyền Administrator)
        ctk.CTkButton(wrap, text="🗑️ Xóa task (yêu cầu quyền Admin)", command=self._delete_tasks_elevated)\
            .grid(row=button_row + 1, column=2, padx=8, pady=(0, 8), sticky="w")

    # ------------------ Khối UI: lịch bằng SQL Server Agent ------------------
```

### Dòng 701–744 — `_build_agent_jobs`: khung SQL Server Agent

```python
    def _build_agent_jobs(self, row: int):    # ◄ dựng khung Agent
        """
        Khung "Lịch bằng SQL Server Agent": cách lập lịch thay cho Task Scheduler, dành cho máy chủ có
        SQL Server Agent. Khung nằm CÙNG chỗ với khung Task Scheduler và được dựng sẵn nhưng ẨN;
        người dùng chuyển qua lại bằng nút gạt ở tiêu đề. Nút gạt chỉ hiện khi đã kết nối tới máy
        chủ CÓ Agent (bản Express không có Agent nên không bao giờ hiện).
        Job dùng chung các ô đã nhập phía trên: CSDL, thư mục lưu trữ, 3 dòng CRON. Số tệp (strips)
        lấy từ ô "Số strips" của khung Task Scheduler.
        """
        self.agent_frame = ctk.CTkFrame(self)    # ◄ khung (thuộc tính để ẩn/hiện)
        self.agent_frame.grid(row=row, column=0, padx=16, pady=8, sticky="ew")    # ◄ đặt hàng `row` (cùng hàng 5 với khung Task Scheduler)
        self.agent_frame.grid_columnconfigure(4, weight=1)    # ◄ cột 4 giãn

        # ◄ nhãn tiêu đề
        ctk.CTkLabel(self.agent_frame, text="Lịch bằng SQL Server Agent (thay cho Task Scheduler)",
                     font=ctk.CTkFont(weight="bold"))\
            .grid(row=0, column=0, columnspan=5, padx=12, pady=(10, 2), sticky="w")
        # Dòng trạng thái Agent: đang chạy / đang dừng (cập nhật mỗi lần kiểm tra)
        # ◄ dòng trạng thái Agent
        self.lbl_agent = ctk.CTkLabel(self.agent_frame, text="", anchor="w", justify="left")
        # ◄ trải 5 cột
        self.lbl_agent.grid(row=1, column=0, columnspan=5, padx=12, pady=(0, 4), sticky="ew")

        # Số tệp mỗi bản sao lưu: cùng giá trị với ô "Số strips" của khung Task Scheduler (hai ô
        # được đồng bộ khi chuyển khung và khi đổi CSDL)
        ctk.CTkLabel(self.agent_frame, text="Số tệp (strips):")\    # ◄ nhãn số tệp
            .grid(row=2, column=0, padx=(12, 8), pady=(4, 4), sticky="w")
        self.ent_agent_stripes = ctk.CTkEntry(self.agent_frame, width=80)    # ◄ ô số tệp riêng của khung Agent (đồng bộ với ô ở khung Task Scheduler)
        self.ent_agent_stripes.grid(row=2, column=1, padx=8, pady=(4, 4), sticky="w")

        # ◄ nút tạo job
        self.btn_agent_create = ctk.CTkButton(self.agent_frame, text="🧩 Tạo job SQL Agent",
                                              command=self._create_agent_jobs)
        self.btn_agent_create.grid(row=3, column=0, padx=(12, 8), pady=(4, 10), sticky="w")
        self.btn_agent_check = ctk.CTkButton(self.agent_frame, text="🔍 Kiểm tra job",    # ◄ nút kiểm tra job
                                             command=self._check_agent_jobs)
        self.btn_agent_check.grid(row=3, column=1, padx=8, pady=(4, 10), sticky="w")
        # ◄ nút xóa job, màu đỏ
        self.btn_agent_delete = ctk.CTkButton(self.agent_frame, text="🗑️ Xóa job SQL Agent",
                                              fg_color="#b91c1c", hover_color="#991b1b",
                                              command=self._delete_agent_jobs)
        self.btn_agent_delete.grid(row=3, column=2, padx=8, pady=(4, 10), sticky="w")
        ctk.CTkLabel(self.agent_frame, text_color="gray60", anchor="w",    # ◄ ghi chú: không cần tài khoản Windows hay PS1
                     text="Không cần User/Password Windows hay script PS1. Thư mục lưu trữ là thư mục "
                          "trên MÁY SQL SERVER.")\
            .grid(row=3, column=3, columnspan=2, padx=8, pady=(4, 10), sticky="w")

        # Ẩn cho tới khi biết máy chủ có Agent
        hide_grid_widget(self.agent_frame)    # ◄ ẩn khung cho tới khi biết có Agent
```

### Dòng 746–782 — `_show_scheduler_mode`, `_set_agent_available`, `_set_agent_buttons`

```python
    def _show_scheduler_mode(self, mode: str, *, by_user: bool = True):    # ◄ hàm lệnh của nút gạt; mode là nhãn đang chọn
        """
        Hiện khung lập lịch tương ứng với lựa chọn trên nút gạt:
          MODE_WINDOWS -> khung Task Scheduler (tác vụ Windows chạy script PS1)
          MODE_AGENT   -> khung SQL Server Agent (job chạy bên trong SQL Server)
        by_user=False: phần mềm tự chuyển (ví dụ vừa phát hiện máy chủ có Agent).
        """
        if by_user:    # ◄ người dùng tự chọn
            self._mode_chosen_by_user = True    # ◄ ghi nhớ để không tự chuyển nữa
        # ◄ khung sắp hiện và khung sắp ẩn
        shown, hidden = ((self.agent_frame, self.task_frame) if mode == self.MODE_AGENT
                         else (self.task_frame, self.agent_frame))
        # Đồng bộ ô "số tệp" giữa hai khung: khung sắp hiện nhận giá trị của khung sắp ẩn
        if mode == self.MODE_AGENT:    # ◄ chuyển sang Agent
            self._set_entry(self.ent_agent_stripes, self.spn_stripes.get().strip())    # ◄ ô số tệp của Agent nhận giá trị ô chung
        else:
            self._set_entry(self.spn_stripes, self.ent_agent_stripes.get().strip()    # ◄ chuyển sang Task Scheduler
                            or self.spn_stripes.get().strip())    # ◄ lấy giá trị ô Agent; trống thì giữ giá trị cũ
        hide_grid_widget(hidden)    # ◄ ẩn khung kia
        show_grid_widget(shown)    # ◄ hiện khung này
        self.scheduler_mode.set(mode)    # ◄ đặt lại trạng thái nút gạt (vì có thể gọi từ mã)

    def _set_agent_available(self, available: bool):    # ◄ máy chủ có/không có Agent
        """Máy chủ có/không có Agent: hiện/ẩn nút gạt; không có thì luôn quay về Task Scheduler."""
        if available:    # ◄ có Agent
            show_grid_widget(self.scheduler_mode)    # ◄ hiện nút gạt
            if not self._mode_chosen_by_user:    # ◄ nếu người dùng chưa tự chọn
                # Máy chủ có Agent: mặc định mở khung Agent (cách được khuyên dùng)
                self._show_scheduler_mode(self.MODE_AGENT, by_user=False)    # ◄ mặc định mở khung Agent
        else:
            hide_grid_widget(self.scheduler_mode)    # ◄ không có Agent thì ẩn nút gạt
            self._show_scheduler_mode(self.MODE_WINDOWS, by_user=False)    # ◄ và quay về Task Scheduler

    def _set_agent_buttons(self, enabled: bool):    # ◄ khóa/mở ba nút của khung Agent
        """Khóa/mở 3 nút của khung Agent (khóa trong lúc đang chạy để không bấm chồng lượt)."""
        state = "normal" if enabled else "disabled"    # ◄ trạng thái nút
        # ◄ duyệt ba nút
        for button in (self.btn_agent_create, self.btn_agent_check, self.btn_agent_delete):
            button.configure(state=state)    # ◄ đặt trạng thái
```

`by_user=False` là lệnh chuyển do phần mềm tự quyết (vừa phát hiện Agent); khi đó `_mode_chosen_by_user` không bị đặt, để lần phát hiện sau vẫn có thể tự chuyển.

### Dòng 784–819 — Tiện ích: `_log`, `_set_entry`, `_db_settings`, `_read_stripes`

```python
    # ============================ Utils ============================

    def _log(self, text: str, clear: bool = False):    # ◄ ghi một đoạn vào hộp log
        """Ghi thêm một đoạn vào khung trạng thái (clear=True: xóa nội dung cũ trước). Gọi được từ mọi luồng."""
        if clear:    # ◄ clear=True thì xóa nội dung cũ
            self.status_box.clear()    # ◄ xóa
        self.status_box.write(text)    # ◄ ghi thêm; LogBox tự chuyển về luồng giao diện nên gọi được từ luồng nền

    def _database_choices(self) -> List[str]:    # ◄ danh sách CSDL đã chọn, sắp xếp A-Z
        return sorted(self.owner.selected_databases)    # ◄ lấy từ trang chủ

    @staticmethod    # ◄ decorator staticmethod: hàm không dùng self
    def _set_entry(entry: ctk.CTkEntry, value: Any):    # ◄ đặt giá trị cho ô nhập
        entry.delete(0, "end")    # ◄ xóa nội dung cũ
        if value not in (None, ""):    # ◄ chỉ chèn khi có giá trị
            entry.insert(0, str(value))    # ◄ đổi sang chuỗi

    def _db_settings(self, database: str) -> Dict[str, Any]:    # ◄ lấy (hoặc tạo) cấu hình riêng của CSDL
        """Cấu hình riêng của một CSDL (tạo với giá trị mặc định nếu chưa có)."""
        per_db = self.owner.settings.setdefault("per_db", {})    # ◄ nhánh per_db
        db_cfg: Dict[str, Any] = per_db.setdefault(database, {})    # ◄ nhánh của CSDL này
        db_cfg.setdefault("backup_dir", None)    # ◄ thư mục lưu trữ mặc định None
        if not isinstance(db_cfg.get("schedule"), dict):    # ◄ lịch không phải từ điển
            db_cfg["schedule"] = dict(DEFAULT_SCHEDULE)    # ◄ đặt lịch mặc định
        if not isinstance(db_cfg.get("scheduler"), dict):    # ◄ cấu hình Task Scheduler không phải từ điển
            db_cfg["scheduler"] = {    # ◄ đặt mặc định
                "instance": DEFAULT_INSTANCE, "stripes": DEFAULT_STRIPES, "ps1_path": DEFAULT_PS1_PATH,
                "run_always": True, "user": "", "pass": "", "sql_user": "", "sql_pass": ""
            }
        return db_cfg    # ◄ trả cấu hình

    def _read_stripes(self, fallback: int) -> int:    # ◄ đọc số stripe từ ô nhập, ép vào khoảng 1..64
        try:
            return max(1, min(64, int(self.spn_stripes.get().strip() or fallback)))    # ◄ trống thì dùng giá trị dự phòng
        except ValueError:    # ◄ không phải số
            return fallback    # ◄ trả dự phòng
```

Cấu trúc cấu hình cho mỗi CSDL: `backup_dir`, `schedule` (`full`/`diff`/`log` là chuỗi CRON), `scheduler` (`instance`, `stripes`, `ps1_path`, `run_always`, `user`, `pass`, `sql_user`, `sql_pass`). `utils/app_config.py` mã hóa các trường mật khẩu bằng DPAPI khi ghi tệp.

### Dòng 821–850 — Chọn CSDL: `on_show`, `on_connection_changed`, `on_databases_changed`, `_init_db_selection`

```python
    # ============================ DB selection ============================

    def on_show(self):    # ◄ hook: mục này vừa được hiện
        """Mục Lịch Backup được mở: cập nhật danh sách CSDL (có thể vừa được thêm ở mục Kết nối)."""
        self._reload_db_list(keep_form=True)    # ◄ cập nhật danh sách CSDL, giữ dữ liệu đang nhập dở
        # Lần đầu mở (hoặc sau khi đổi kết nối): kiểm tra máy chủ có SQL Server Agent không
        if self._agent_status is None:    # ◄ chưa kiểm tra Agent
            self._refresh_agent_availability()    # ◄ kiểm tra ở luồng nền

    def on_connection_changed(self):    # ◄ hook: người dùng kết nối lại
        """Người dùng vừa kết nối (lại) ở mục Kết nối: máy chủ có thể khác -> kiểm tra Agent lại."""
        self._agent_status = None    # ◄ máy chủ có thể khác nên xóa kết quả cũ
        if self.winfo_ismapped():    # ◄ trang đang hiện
            self._refresh_agent_availability()    # ◄ kiểm tra Agent ngay
        else:
            self._set_agent_available(False)    # ◄ trang đang ẩn thì tạm ẩn nút gạt; lần mở sau sẽ kiểm tra (on_show)

    def on_databases_changed(self):    # ◄ hook: danh sách CSDL đã chọn thay đổi
        if self.winfo_ismapped():    # ◄ đang hiện thì nạp lại danh sách
            self._reload_db_list(keep_form=True)

    def _init_db_selection(self):    # ◄ khởi tạo giá trị cho combobox lúc dựng trang
        """
        Khởi tạo giá trị cho combobox
        """
        values = self._database_choices()    # ◄ danh sách hiện có
        # Nếu có DB mà ComboBox đang trống → set DB đầu tiên, rồi nạp form.
        if values and not self.cbo_db.get():    # ◄ có CSDL mà combobox đang trống
            self.cbo_db.set(values[0])    # ◄ chọn CSDL đầu
        self._on_change_db()    # ◄ nạp form
```

### Dòng 852–882 — `_reload_db_list` và đầu `_on_change_db`

```python
    def _reload_db_list(self, keep_form: bool = False):    # ◄ tải lại danh sách CSDL
        """
        Tải lại danh sách DB và điền thông tin vào các trường nếu có dữ liệu.
        keep_form=True: không nạp lại form nếu CSDL đang chọn vẫn còn trong danh sách
        (tránh ghi đè những gì người dùng đang nhập dở).
        """
        values = self._database_choices()    # ◄ danh sách mới
        self.cbo_db.configure(values=values or [""])    # ◄ cập nhật các lựa chọn của combobox (chuỗi rỗng khi không có gì)
        if not values:    # ◄ không có CSDL nào
            # Nếu không có giá trị thì xóa các thông tin
            self.cbo_db.set("")    # ◄ xóa lựa chọn
            self.current_db = None    # ◄ không còn CSDL hiện tại
            self._clear_form()    # ◄ xóa form
            return    # ◄ thoát
        if self.cbo_db.get() not in values:    # ◄ lựa chọn hiện tại không còn trong danh sách
            self.cbo_db.set(values[0])    # ◄ chọn CSDL đầu
            self._on_change_db()    # ◄ nạp form
        elif not keep_form or self.current_db != self.cbo_db.get():    # ◄ đổi hẳn CSDL, hoặc không giữ form thì nạp lại
            self._on_change_db()

    def _on_change_db(self):    # ◄ nạp cấu hình đã lưu của CSDL đang chọn
        """
        Nạp cấu hình đã lưu cho DB hiện tại (nếu có).
        """
        self.current_db = self.cbo_db.get().strip() or None    # ◄ lấy tên CSDL từ combobox
        # Nếu không có DB thì xóa sạch thông tin điền sẵn
        if not self.current_db:    # ◄ không có CSDL
            self._clear_form()    # ◄ xóa form
            return    # ◄ thoát

        db_cfg = self._db_settings(self.current_db)    # ◄ lấy cấu hình (tạo mặc định nếu chưa có)
```

### Dòng 884–908 — `_on_change_db`: nạp cấu hình vào các ô

```python
        # Storage
        self._set_entry(self.ent_dir, db_cfg.get("backup_dir"))    # ◄ thư mục lưu trữ

        # Schedule
        schedule = db_cfg["schedule"]    # ◄ lịch
        # ◄ ô FULL
        self._set_entry(self.ent_full, schedule.get("full", DEFAULT_SCHEDULE["full"]))
        # ◄ ô DIFF
        self._set_entry(self.ent_diff, schedule.get("diff", DEFAULT_SCHEDULE["diff"]))
        self._set_entry(self.ent_log, schedule.get("log", DEFAULT_SCHEDULE["log"]))    # ◄ ô LOG

        # Scheduler
        scheduler = db_cfg["scheduler"]    # ◄ cấu hình Task Scheduler
        # ◄ instance
        self._set_entry(self.ent_instance, scheduler.get("instance", DEFAULT_INSTANCE))
        self._set_entry(self.spn_stripes, scheduler.get("stripes", DEFAULT_STRIPES))    # ◄ số stripe
        self._set_entry(self.ent_ps1, scheduler.get("ps1_path", DEFAULT_PS1_PATH))    # ◄ đường dẫn PS1

        # 'Run whether...' mặc định True và bị khoá (đã set ở UI)
        self.chk_run_always_var.set(True)    # ◄ ô tích luôn bật

        # RU/RP bắt buộc; SQL Auth tuỳ chọn
        self._set_entry(self.ent_user, scheduler.get("user", ""))    # ◄ tài khoản Windows
        self._set_entry(self.ent_pass, scheduler.get("pass", ""))    # ◄ mật khẩu Windows
        self._set_entry(self.ent_sql_user, scheduler.get("sql_user", ""))    # ◄ tài khoản SQL
        self._set_entry(self.ent_sql_pass, scheduler.get("sql_pass", ""))    # ◄ mật khẩu SQL
        # Ô số tệp của khung SQL Server Agent hiển thị cùng giá trị
        # ◄ ô số tệp của khung Agent cùng giá trị
        self._set_entry(self.ent_agent_stripes, scheduler.get("stripes", DEFAULT_STRIPES))
```

### Dòng 910–932 — `_clear_form` và `_persist_for_current_db`

```python
    def _clear_form(self):    # ◄ xóa form khi chưa có CSDL
        """
        Xoá nội dung UI khi chưa có DB.
        """
        # ◄ duyệt tất cả ô nhập
        for entry in (self.ent_dir, self.ent_full, self.ent_diff, self.ent_log, self.ent_instance,
                      self.spn_stripes, self.ent_ps1, self.ent_user, self.ent_pass,
                      self.ent_sql_user, self.ent_sql_pass):
            entry.delete(0, "end")    # ◄ xóa từng ô
        self.chk_run_always_var.set(True)    # ◄ đặt lại ô tích

    def _persist_for_current_db(self):    # ◄ lưu thư mục đích cho CSDL hiện tại
        """
        Lưu thư mục đích cho DB hiện tại khi người dùng nhập xong.
        """
        if not self.current_db or not self.is_alive:    # ◄ không có CSDL hoặc trang đã hủy thì thoát
            return
        path = self.ent_dir.get().strip() or None    # ◄ lấy đường dẫn; rỗng thành None
        db_cfg = self._db_settings(self.current_db)    # ◄ cấu hình của CSDL
        if db_cfg.get("backup_dir") == path:    # ◄ không đổi gì
            return      # Không đổi gì thì không ghi tệp, không ghi log    # ◄ không ghi
        db_cfg["backup_dir"] = path    # ◄ ghi vào cấu hình
        if self.owner.save_config(silent=True):    # ◄ lưu tệp cấu hình (im lặng, không hộp thoại)
            self._log(f"• Đã lưu thư mục lưu trữ cho [{self.current_db}]")    # ◄ ghi log nếu lưu được
```

Mật khẩu Windows và mật khẩu SQL nằm trong ô nhập ở dạng rõ chữ (có che bằng `*`) và được nạp lại từ cấu hình ở dòng 897 và 899. Chúng chỉ được mã hóa khi ghi ra đĩa, nên người đang mở phần mềm vẫn xem được trong bộ nhớ.

### Dòng 934–969 — Chọn thư mục và `_test_write_perm_model`

```python
    # ============================ Storage actions ============================

    def _choose_local_dir(self):    # ◄ chọn thư mục cục bộ bằng hộp thoại
        """
        Chọn thư mục cục bộ (máy đang chạy UI). LƯU Ý: SQL Server service mới là bên ghi file ra máy.
        """
        # ◄ hộp thoại chọn thư mục của Tk, gắn vào cửa sổ chính (parent) để không bị lạc phía sau
        path = filedialog.askdirectory(title="Chọn thư mục (cục bộ)", parent=self.winfo_toplevel())
        if path:    # ◄ có chọn (hủy thì trả chuỗi rỗng)
            self._set_entry(self.ent_dir, normalize_windows_directory(path))    # ◄ chuẩn hóa dấu \ và thêm \ cuối rồi điền vào ô
            self._persist_for_current_db()    # ◄ lưu ngay vào cấu hình

    def _test_write_perm_model(self):    # ◄ kiểm tra quyền ghi của SQL Server vào thư mục đích
        """
        Kiểm tra quyền ghi của SQL Server vào thư mục đích bằng cách backup DB 'model' (nhẹ).
        - Không phụ thuộc DB đang chọn (tránh gây tải trên DB lớn).
        - Dùng COPY_ONLY để file nhỏ, không ảnh hưởng chuỗi backup chính.
        - Có thử xp_dirtree để 'nhìn' thư mục (không quyết định quyền ghi).
        - Thử xoá file test bằng xp_cmdshell (nếu tắt thì bỏ qua, chỉ log).
        """
        if not self.require_connection():    # ◄ chưa kết nối thì nhắc và thoát
            return

        # Thư mục đích trên MÁY CHẠY SQL, không phải máy UI
        target_dir = normalize_windows_directory(self.ent_dir.get())    # ◄ chuẩn hóa thư mục đích
        if not target_dir:    # ◄ ô trống
            self.show_warning("Thiếu thông tin",    # ◄ nhắc nhập
                              "Nhập thư mục đích backup (ví dụ: E:\\SQL_Backup\\ hoặc \\\\server\\share\\path\\).")
            return

        self._log("=== KIỂM TRA QUYỀN GHI BẰNG DB 'model' (nhẹ) ===", clear=True)    # ◄ ghi log; clear=True xóa log cũ
        self.btn_test_dir.configure(state="disabled")    # ◄ khóa nút để khỏi bấm chồng
        self.run_async(self.check_backup_folder, target_dir,    # ◄ chạy check_backup_folder ở luồng nền
                       on_error=lambda error: self._log(    # ◄ lỗi thì ghi vào log (không hộp thoại)
                           f"[THẤT BẠI] Không xác minh được quyền ghi bằng 'model': {error}"),
                       on_done=lambda: self.btn_test_dir.configure(state="normal"),    # ◄ luôn mở lại nút
                       loading=True, name="CheckBackupFolder")    # ◄ loading=True: hiện màn hình chờ trong lúc chạy
```

**Đường dẫn là của MÁY SQL SERVER**, không phải máy đang chạy phần mềm. Hộp thoại "Chọn thư mục" ở dòng 933 chỉ duyệt ổ đĩa cục bộ; nếu SQL Server chạy ở máy khác, người dùng phải gõ đường dẫn thủ công (UNC hoặc ổ đĩa của máy đó).

### Dòng 971–984 — `check_backup_folder` (1): mở kết nối và thử xp_dirtree

```python
    def check_backup_folder(self, target_dir: str) -> bool:    # ◄ chạy ở luồng nền; trả True nếu ghi được
        """
        Luồng nền: kiểm tra SQL Server có ghi được vào thư mục chứa tệp backup hay không.
        Trả True nếu ghi được.
        """
        with self.sql.connect(query_timeout=300) as conn:    # ◄ mở kết nối ngắn hạn (timeout 300 giây); khối with tự đóng kết nối
            cursor = conn.cursor()    # ◄ con trỏ truy vấn
            try:    # ◄ khối try/finally để luôn đóng con trỏ
                # 1) xp_dirtree chỉ để "nhìn" thư mục, lỗi thì bỏ qua
                try:    # ◄ thử xp_dirtree (liệt kê thư mục) chỉ để quan sát
                    cursor.execute("EXEC master..xp_dirtree ?, 1, 1", (target_dir,))    # ◄ tham số hóa (?) nên đường dẫn có nháy đơn vẫn an toàn
                    cursor.fetchall()    # ◄ đọc hết kết quả
                except Exception as error:  # pylint: disable=broad-except    # ◄ lỗi chỉ ghi chú ý
                    self._log(f"[CHÚ Ý] xp_dirtree lỗi (bỏ qua bước này): {error}")
```

### Dòng 986–1019 — `check_backup_folder` (2): sao lưu `model`, xóa tệp thử, kết luận

```python
                # 2) Sinh đường dẫn file test (tên có PID để tránh trùng)
                # ◄ tên tệp thử có mã tiến trình và giờ để không trùng
                test_path = f"{target_dir}model_PERM_TEST_{os.getpid()}_{int(time.time())}.bak"

                # 3) Backup DB 'model' → file test (nhanh, nhỏ). Đây là bước QUYẾT ĐỊNH kết luận.
                #    COPY_ONLY: không ghi nhận vào chuỗi full/diff hiện hữu
                try:    # ◄ bước quyết định: BACKUP CSDL model ra tệp thử
                    cursor.execute(
                        """
                        BACKUP DATABASE [model]    # ◄ COPY_ONLY: không ảnh hưởng chuỗi FULL/DIFF; INIT ghi đè; CHECKSUM kiểm tra
                        TO DISK = ?
                        WITH COPY_ONLY, INIT, SKIP, CHECKSUM, STATS = 1;
                        """,
                        (test_path,)
                    )
                    drain_result_sets(cursor)    # ◄ đọc hết result set (BACKUP trả kết quả theo giai đoạn, không đọc hết thì lệnh bị hủy)
                except Exception as error:  # pylint: disable=broad-except    # ◄ lỗi khi backup
                    # ◄ kết luận thất bại
                    self._log(f"[THẤT BẠI] SQL Server KHÔNG ghi được vào thư mục: {error}")
                    return False    # ◄ trả False

                # 4) Thử xoá file test (nếu xp_cmdshell bật)
                try:
                    escaped = test_path.replace('"', '""')    # ◄ thoát dấu " trong đường dẫn để ghép vào lệnh del
                    # ◄ xóa tệp thử bằng xp_cmdshell (nếu được bật)
                    cursor.execute("EXEC master..xp_cmdshell ?", (f'del "{escaped}"',))
                    cursor.fetchall()    # ◄ đọc kết quả
                except Exception:  # pylint: disable=broad-except    # ◄ nếu xp_cmdshell tắt hoặc xóa lỗi
                    # Không sao nếu xp_cmdshell tắt — chỉ nhắc admin xoá tay
                    # ◄ nhắc người dùng xóa tay
                    self._log(f"[CHÚ Ý] xp_cmdshell tắt/không xoá được. Hãy xoá tay file test nếu cần:\n   {test_path}")

                # ◄ kết luận thành công
                self._log("[KẾT LUẬN] SQL Server CÓ thể ghi vào thư mục (test bằng database 'model').")
                return True    # ◄ trả True
            finally:
                cursor.close()    # ◄ luôn đóng con trỏ

    # ============================= Schedule (CRON) =============================
```

Chỉ dùng CSDL `model` (rất nhỏ) nên thử nhanh và không tải lên CSDL lớn. Tệp thử `model_PERM_TEST_<pid>_<giây>.bak` vẫn nằm lại thư mục nếu `xp_cmdshell` bị tắt (mặc định tắt); thông báo ở dòng 1005 nhắc xóa tay. Giá trị trả về (True/False) không được dùng bởi `run_async` ở dòng 958 vì không truyền `on_success`; kết luận hiển thị qua `self._log` ngay trong hàm.

### Dòng 1021–1046 — `_save_schedule`: lưu ba dòng CRON

```python
    def _save_schedule(self):    # ◄ lưu lịch
        """
        Lưu 3 dòng CRON (tham khảo) – phục vụ biến sang schtasks.
        """
        if not self.current_db:    # ◄ chưa chọn CSDL
            self.show_warning("Chưa chọn CSDL", "Chọn CSDL trước.")    # ◄ nhắc
            return    # ◄ thoát
        # Lấy thông tin lịch backup 3 trường: FULL, DIFF, LOG
        full = self.ent_full.get().strip()    # ◄ đọc ô FULL
        diff = self.ent_diff.get().strip()    # ◄ đọc ô DIFF
        log = self.ent_log.get().strip()    # ◄ đọc ô LOG

        # Kiểm tra từng CRON: đúng 5 trường VÀ ánh xạ được sang schtasks
        for expression, name in ((full, "FULL"), (diff, "DIFF"), (log, "LOG")):    # ◄ kiểm tra từng CRON
            try:
                cron_to_schtasks_args(expression)    # ◄ thử đổi sang tham số schtasks; sai thì ném ValueError
            except ValueError as error:    # ◄ CRON sai
                self.show_warning("CRON không hợp lệ", f"Lịch {name}: {error}")    # ◄ hộp thoại cảnh báo chỉ rõ lịch nào sai
                return    # ◄ dừng, không lưu gì

        # Nếu hợp lệ thì lưu vào tệp cấu hình
        # ◄ ghi vào cấu hình của CSDL
        self._db_settings(self.current_db)["schedule"] = {"full": full, "diff": diff, "log": log}
        if self.owner.save_config(silent=True):    # ◄ lưu tệp
            # ◄ báo đã lưu
            self.show_info("Đã lưu", f"Đã lưu lịch (tham khảo) cho [{self.current_db}].")

    # ============================== Manual backup ==============================
```

### Dòng 1048–1075 — `_run_manual_backup`: bấm "Chạy backup"

```python
    def _run_manual_backup(self):    # ◄ chạy sao lưu tay
        """
        Chạy BACKUP trực tiếp (FULL/DIFF/LOG) thủ công
        """
        if not self.require_connection():    # ◄ phải đã kết nối
            return
        database = self.current_db    # ◄ CSDL đang chọn
        if not database:    # ◄ chưa chọn
            self.show_warning("Chưa chọn CSDL", "Chọn CSDL trước khi backup.")    # ◄ nhắc
            return    # ◄ thoát

        backup_dir = normalize_windows_directory(self.ent_dir.get()) \    # ◄ thư mục: ưu tiên ô nhập, rồi cấu hình đã lưu
            # ◄ lấy từ cấu hình
            or normalize_windows_directory(self._db_settings(database).get("backup_dir") or "")
        if not backup_dir:    # ◄ không có
            # ◄ nhắc
            self.show_warning("Thiếu thông tin", "Chưa có thư mục lưu trữ cho CSDL này.")
            return    # ◄ thoát

        # Lấy loại backup từ combobox: FULL DIFF hoặc LOG
        backup_type = self.cbo_type.get().strip().upper()    # ◄ loại sao lưu: FULL, DIFF, LOG
        stripes = self._read_stripes(MANUAL_BACKUP_FALLBACK_STRIPES)    # ◄ số stripe từ ô nhập; sai thì dùng 4
        timestamp = self.owner.timestamp_str()    # ◄ dấu thời gian dạng YYYYMMDD_HHMMSS

        self._log(f"=== BACKUP THỦ CÔNG [{database}] {backup_type} ===", clear=True)    # ◄ ghi log; xóa nội dung cũ
        self.btn_manual.configure(state="disabled")    # ◄ khóa nút
        # ◄ chạy sao lưu ở luồng nền
        self.run_async(self.backup_manual_in_thread, database, backup_type, backup_dir, stripes, timestamp,
                       on_error=self._on_manual_backup_error,    # ◄ lỗi thì hiện gợi ý
                       on_done=lambda: self.btn_manual.configure(state="normal"),    # ◄ mở lại nút
                       loading=True, name="ManualBackup")    # ◄ màn hình chờ
```

### Dòng 1077–1112 — `_on_manual_backup_error` và `_render_sql_for_log`

```python
    def _on_manual_backup_error(self, error: BaseException):    # ◄ xử lý lỗi sao lưu thủ công
        # Gợi ý nhanh nếu là lỗi đường dẫn/quyền
        message = str(error)    # ◄ nội dung lỗi
        if "Operating system error 3" in message:    # ◄ lỗi hệ điều hành 3 = đường dẫn không tồn tại
            hint = (
                "\n[HƯỚNG DẪN] Đường dẫn không tồn tại từ MÁY SQL.\n"
                "• Kiểm tra lại base path (ví dụ E:\\SQL_Backup\\) trên máy chạy dịch vụ SQL Server.\n"
                "• Bảo đảm các thư mục trung gian đã được tạo và đúng chính tả (ổ đĩa tồn tại).\n"
            )
        elif "Operating system error 5" in message:    # ◄ lỗi hệ điều hành 5 = bị từ chối truy cập
            hint = (
                "\n[HƯỚNG DẪN] Access is denied.\n"
                "• Cấp quyền ghi cho tài khoản dịch vụ SQL Server (ví dụ NT SERVICE\\MSSQL$SQLEXPRESS hoặc tài khoản domain) lên thư mục đích.\n"
                "• Nếu backup qua UNC (\\\\server\\share\\...), cấp quyền share + NTFS cho tài khoản dịch vụ.\n"
            )
        else:    # ◄ lỗi khác không có gợi ý
            hint = ""
        self._log(f"[LỖI] {message}{hint}")    # ◄ ghi lỗi và gợi ý vào log

    @staticmethod    # ◄ decorator staticmethod
    def _render_sql_for_log(sql: str, params: tuple) -> str:    # ◄ dựng bản SQL có giá trị thật để ghi log (chỉ để đọc)
        """
        Tạo bản SQL có thể copy-paste trong SSMS từ câu lệnh parameterized (dùng ?).
        Mặc định coi mọi tham số là chuỗi (đường dẫn). Nếu có số -> không bọc N''.
        """
        def to_tsql_literal(value):    # ◄ đổi một giá trị Python thành hằng T-SQL
            if value is None:    # ◄ None
                return "NULL"    # ◄ NULL
            if isinstance(value, (int, float)):    # ◄ số
                return str(value)    # ◄ giữ nguyên
            # escape single quote: ' -> '' ; ưu tiên N'...' để an toàn unicode
            return "N'" + str(value).replace("'", "''") + "'"    # ◄ chuỗi: N'...' có nhân đôi dấu nháy đơn

        values = iter(params or ())    # ◄ bộ lặp lấy lần lượt từng tham số
        # ◄ thay mỗi dấu ? bằng hằng tương ứng
        return "".join(to_tsql_literal(next(values, None)) if character == "?" else character
                       for character in sql)
```

`_render_sql_for_log` chỉ phục vụ nhật ký (`logger.info` ở dòng 1187); lệnh thật gửi tới SQL Server vẫn dùng tham số `?` nên không bị chèn mã. Hàm không tách dấu `?` nằm bên trong chuỗi, nhưng câu lệnh sao lưu ở đây không chứa dấu `?` nào khác ngoài tham số.

### Dòng 1114–1153 — `backup_manual_in_thread` (1): chuẩn bị tên và kiểm tra điều kiện LOG

```python
    # ◄ chạy trong luồng nền
    def backup_manual_in_thread(self, database: str, type_backup: str, backup_dir: str,
                                strip_file: int, timestamp: str) -> None:
        """
        Thực hiện backup thủ công trong một luồng riêng.
        - Chỉ nhận 1 base path (máy SQL phải nhìn thấy & có quyền).
        - FULL/DIFF: nhiều stripes trong cùng thư mục.
        - LOG: kiểm tra recovery model + yêu cầu có FULL backup trước.
        """
        # Type + phần mở rộng + tên hiển thị
        backup_type = (type_backup or "FULL").upper()    # ◄ loại sao lưu (mặc định FULL)
        if backup_type == "LOG":    # ◄ LOG
            subdir, extension = "Log", "trn"    # ◄ thư mục con Log, đuôi .trn
        elif backup_type == "DIFF":    # ◄ DIFF
            subdir, extension = "Diff", "dif"    # ◄ thư mục con Diff, đuôi .dif
        else:    # ◄ còn lại
            backup_type, subdir, extension = "FULL", "Full", "bak"    # ◄ FULL: thư mục Full, đuôi .bak

        # Timestamp & thư mục ngày
        date_part, _, time_part = timestamp.partition("_")    # ◄ tách "YYYYMMDD_HHMMSS" thành ngày và giờ
        # Thư mục đích: <base>\<DB>\<Subdir>\<YYYYMMDD>\
        # ◄ thư mục đích <gốc>\<CSDL>\<Loại>\<ngày>\
        folder = normalize_windows_directory(f"{backup_dir}{database}\\{subdir}\\{date_part}")
        quoted_db = quote_identifier(database)    # ◄ tên CSDL bọc []
        backup_name = f"{database} {subdir} {timestamp}".replace("'", "''")    # ◄ tên của bản sao lưu (NAME=...), nhân đôi dấu nháy đơn

        # query_timeout=0: backup có thể chạy rất lâu
        with self.sql.connect(query_timeout=0) as conn:    # ◄ kết nối không giới hạn thời gian (query_timeout=0) vì sao lưu có thể rất lâu
            cursor = conn.cursor()    # ◄ con trỏ
            try:    # ◄ try/finally để đóng con trỏ
                # LOG: kiểm tra điều kiện
                if backup_type == "LOG":    # ◄ LOG cần kiểm tra điều kiện
                    # ◄ đọc recovery model của CSDL
                    cursor.execute("SELECT recovery_model_desc FROM sys.databases WHERE name = ?", (database,))
                    row = cursor.fetchone()
                    if not row:    # ◄ không thấy CSDL
                        self._log(f"[LỖI] Không tìm thấy DB '{database}'.")    # ◄ báo lỗi
                        return    # ◄ thoát
                    if (row[0] or "").upper() not in ("FULL", "BULK_LOGGED"):    # ◄ chỉ FULL hoặc BULK_LOGGED mới sao lưu LOG được
                        self._log(    # ◄ hướng dẫn chuyển sang FULL
                            "[HƯỚNG DẪN] DB đang 'SIMPLE'. Hãy chuyển sang FULL/BULK_LOGGED và chạy 1 FULL BACKUP trước.\n"
                            f"  ALTER DATABASE {quoted_db} SET RECOVERY FULL;")
                        return    # ◄ thoát
```

### Dòng 1155–1199 — `backup_manual_in_thread` (2): tạo thư mục, dựng và chạy lệnh BACKUP

```python
                    cursor.execute("""    # ◄ tìm bản FULL gần nhất trong lịch sử msdb
                        SELECT TOP 1 backup_finish_date
                        FROM msdb.dbo.backupset
                        WHERE database_name = ? AND type = 'D'
                        ORDER BY backup_finish_date DESC
                    """, (database,))
                    if not cursor.fetchone():    # ◄ chưa có bản FULL thì không sao lưu LOG được
                        # ◄ hướng dẫn
                        self._log("[HƯỚNG DẪN] Chưa có FULL backup trước đó. Hãy chạy FULL trước khi backup LOG.")
                        return    # ◄ thoát

                # Tạo thư mục ở máy SQL (xp_create_subdir tự tạo cả các cấp trung gian, không cần xp_cmdshell)
                try:    # ◄ tạo thư mục đích ở máy SQL
                    cursor.execute("EXEC master..xp_create_subdir ?", (folder,))    # ◄ xp_create_subdir tạo cả thư mục trung gian
                    drain_result_sets(cursor)    # ◄ đọc hết kết quả
                except Exception as error:  # pylint: disable=broad-except    # ◄ lỗi tạo thư mục
                    # Không tạo được (không quyền...) thì để BACKUP báo lỗi cụ thể
                    logger.debug("xp_create_subdir lỗi (bỏ qua): %s", error)    # ◄ bỏ qua; BACKUP sẽ báo lỗi cụ thể

                # Targets nhiều stripes trong CÙNG thư mục
                stripes = max(1, int(strip_file or 1))    # ◄ số stripe ít nhất 1
                # ◄ danh sách tệp đích
                targets = [f"{folder}{database}_{backup_type}_{time_part}_{index}.{extension}"
                           for index in range(1, stripes + 1)]

                self._log(f"→ [{database}] [{backup_type}] STRIPES={stripes}")    # ◄ ghi log số stripe
                self._log("\n".join(f"   • {path}" for path in targets))    # ◄ ghi từng đường dẫn

                # Xây lệnh BACKUP
                disks_sql = ", ".join(["DISK = ?"] * len(targets))    # ◄ "DISK = ?, DISK = ?, ..."
                # ◄ tùy chọn: ghi đè (INIT), kiểm tra tổng (CHECKSUM), báo tiến độ mỗi 5%, tối ưu bộ đệm
                options = "INIT, CHECKSUM, STATS = 5, MAXTRANSFERSIZE = 4194304, BUFFERCOUNT = 64"
                if backup_type == "LOG":    # ◄ LOG
                    tsql = f"BACKUP LOG {quoted_db} TO {disks_sql} WITH {options};"    # ◄ lệnh BACKUP LOG
                elif backup_type == "DIFF":    # ◄ DIFF
                    tsql = (f"BACKUP DATABASE {quoted_db} TO {disks_sql} "    # ◄ BACKUP DATABASE ... WITH DIFFERENTIAL
                            f"WITH DIFFERENTIAL, {options}, NAME = N'{backup_name}';")
                else:
                    tsql = (f"BACKUP DATABASE {quoted_db} TO {disks_sql} "    # ◄ FULL
                            f"WITH {options}, NAME = N'{backup_name}';")

                # Ghi bản T-SQL đã render vào log của ứng dụng để kiểm tra/copy-paste khi cần
                # ◄ ghi lệnh đã thay giá trị vào nhật ký ứng dụng
                logger.info("Backup thủ công: %s", self._render_sql_for_log(tsql, tuple(targets)))

                cursor.execute(tsql, tuple(targets))    # ◄ chạy lệnh; đường dẫn truyền bằng tham số
                # Lệnh backup chạy theo từng giai đoạn: phải đọc hết các result set, nếu không kết nối
                # đóng lại giữa chừng và không có tệp backup nào được sinh ra (dù không báo lỗi).
                drain_result_sets(cursor)    # ◄ đọc hết các result set (nếu không BACKUP bị hủy mà không báo lỗi)
```

Tên CSDL được bọc bằng `quote_identifier` (`src/services/sql_server_session.py`) nên CSDL có tên chứa `]` vẫn an toàn; `backup_name` thì nhân đôi dấu nháy đơn vì nằm trong `N'...'` (dòng 1129). `MAXTRANSFERSIZE = 4194304` (4 MB) và `BUFFERCOUNT = 64` tăng tốc ghi nhưng dùng nhiều bộ nhớ SQL Server hơn (khoảng 256 MB trở lên cho mỗi lệnh).

### Dòng 1201–1226 — `backup_manual_in_thread` (3): xác minh tệp đã được tạo

```python
                # ----- XÁC MINH sau khi backup: file phải tồn tại -----
                missing = []    # ◄ danh sách tệp không thấy
                for path in targets:    # ◄ duyệt từng tệp
                    try:
                        # ◄ xp_fileexist trả 3 cột; cột đầu cho biết tệp có tồn tại không
                        # master..xp_fileexist trả 3 cột (File Exists, File is a Directory, Parent Directory Exists)
                        cursor.execute("EXEC master..xp_fileexist ?", (path,))    # ◄ gọi
                        row = cursor.fetchone()    # ◄ đọc dòng đầu
                        if row is not None and not int(row[0] or 0):    # ◄ cột đầu bằng 0 là không tồn tại
                            missing.append(path)    # ◄ thêm vào danh sách thiếu
                    except Exception:  # pylint: disable=broad-except    # ◄ lỗi (ví dụ thiếu quyền xp_fileexist)
                        # Nếu xp_fileexist không khả dụng, bỏ qua kiểm tra chi tiết
                        pass    # ◄ bỏ qua kiểm tra chi tiết

                if missing:    # ◄ có tệp thiếu
                    # Gợi ý nguyên nhân phổ biến
                    self._log(    # ◄ ghi cảnh báo kèm nguyên nhân thường gặp
                        "[CẢNH BÁO] BACKUP đã chạy nhưng không thấy file được tạo:\n"
                        + "\n".join(f"   • {path}" for path in missing)
                        + "\n\n• Kiểm tra quyền ghi của tài khoản dịch vụ SQL Server vào thư mục trên MÁY SQL."
                        "\n• Đảm bảo ổ đĩa/đường dẫn tồn tại và không bị phần mềm bảo vệ chặn ghi."
                        "\n• Nếu dùng antivirus/EDR, thử tạm thời exclude thư mục backup."
                    )
                else:    # ◄ mọi tệp đều thấy
                    self._log("   ✓ Hoàn tất. Đã xác minh thấy các file backup.")    # ◄ ghi hoàn tất
            finally:    # ◄ luôn đóng con trỏ
                cursor.close()    # ◄ đóng con trỏ
```

**Tóm tắt luồng sao lưu thủ công.** `_run_manual_backup` (luồng giao diện) đọc ô nhập và khóa nút -> `run_async` -> `backup_manual_in_thread` (luồng nền) mở kết nối riêng, kiểm tra điều kiện, chạy `BACKUP`, đọc hết result set, hỏi `xp_fileexist` -> mọi bước ghi qua `_log` (an toàn từ luồng nền). Lỗi ném lên được `run_async` chuyển về `_on_manual_backup_error`.

### Dòng 1228–1266 — `_refresh_agent_availability`: hỏi máy chủ có SQL Server Agent không

```python
    # ============================ SQL Server Agent ============================

    def _refresh_agent_availability(self):    # ◄ kiểm tra Agent ở luồng nền rồi hiện/ẩn nút gạt
        """
        Hỏi máy chủ đang kết nối có SQL Server Agent không (chạy ở luồng nền), rồi:
          - có Agent  -> hiện nút gạt "Task Scheduler | SQL Server Agent" và trạng thái Agent
                         (đang chạy / đang dừng) trong khung Agent;
          - không có  -> ẩn nút gạt, chỉ dùng Task Scheduler (ví dụ bản Express, Azure SQL Database).
        Chưa kết nối thì ẩn nút gạt, không gửi truy vấn nào.
        """
        if not self.sql.is_configured:    # ◄ chưa kết nối
            self._agent_status = None    # ◄ xóa kết quả cũ
            self._set_agent_available(False)    # ◄ ẩn nút gạt
            return    # ◄ không gửi truy vấn

        self._agent_check_token += 1    # ◄ tăng số thứ tự lượt kiểm tra
        token = self._agent_check_token    # ◄ token của lượt này

        def loaded(overview):    # ◄ callback thành công (luồng giao diện); `overview` là kết quả load_server_overview
            if token != self._agent_check_token:    # ◄ có lượt kiểm tra mới hơn
                # ◄ bỏ kết quả cũ
                return      # Đã có lượt kiểm tra mới hơn (người dùng vừa đổi kết nối)
            self._agent_status = overview.agent    # ◄ lưu tình trạng Agent
            if not overview.agent.available:    # ◄ máy chủ không có Agent (Express, Azure SQL...)
                self._set_agent_available(False)    # ◄ ẩn nút gạt
                return    # ◄ thoát
            # Agent đang dừng: vẫn cho tạo job nhưng nhắc rằng job chưa chạy được
            # ◄ màu cam khi Agent đang dừng, màu thường khi đang chạy (tuple: sáng, tối)
            color = ("#b45309", "#f59e0b") if overview.agent.running is False else ("gray20", "gray80")
            # ◄ ghi dòng trạng thái Agent vào khung
            self.lbl_agent.configure(text=f"Máy chủ {overview.server_name}: SQL Server Agent "
                                          f"{overview.agent.summary}", text_color=color)
            self._set_agent_available(True)    # ◄ hiện nút gạt

        def failed(error: BaseException):    # ◄ callback lỗi
            # Không xác định được thì ẩn khung (không làm phiền bằng hộp thoại)
            if token == self._agent_check_token:    # ◄ chỉ xử lý nếu còn là lượt mới nhất
                logger.info("Không kiểm tra được SQL Server Agent: %s", error)    # ◄ ghi log mức info (không làm phiền người dùng)
                self._set_agent_available(False)    # ◄ ẩn nút gạt

        # ◄ chạy load_server_overview ở luồng nền
        self.run_async(load_server_overview, self.sql, on_success=loaded, on_error=failed,
                       name="CheckSqlAgent")
```

### Dòng 1268–1300 — `_collect_agent_job_input`: đọc và kiểm tra ô nhập

```python
    def _collect_agent_job_input(self) -> Optional[Dict[str, Any]]:    # ◄ đọc các ô nhập cần cho job Agent
        """
        Đọc và kiểm tra các ô nhập dùng cho job Agent (luồng giao diện).
        Trả về dict {database, base_path, stripes, schedules} hoặc None nếu thiếu/sai (đã báo lỗi).
        """
        if not self.require_connection():    # ◄ phải đã kết nối
            return None    # ◄ thoát
        if not self.current_db:    # ◄ phải có CSDL
            self.show_warning("Chưa chọn CSDL", "Chọn CSDL trước.")    # ◄ nhắc
            return None    # ◄ thoát
        base_path = self._backup_dir_for_current_db()    # ◄ lấy thư mục (ưu tiên ô nhập)
        if not base_path:    # ◄ không có
            # ◄ nhắc
            self.show_warning("Thiếu thông tin", "Nhập thư mục lưu trữ (trên máy SQL Server) trước.")
            return None    # ◄ thoát
        # Số tệp nhập ở khung Agent -> ghi về ô "Số strips" chung rồi lưu cấu hình (lần sau mở vẫn còn)
        self._set_entry(self.spn_stripes, self.ent_agent_stripes.get().strip())    # ◄ số tệp nhập ở khung Agent chép về ô chung
        stripes = self._read_stripes(DEFAULT_STRIPES)    # ◄ đọc lại và ép trong 1..64
        self._persist_scheduler_fields()    # ◄ lưu cấu hình Task Scheduler (gồm số stripe)

        # Dịch từng dòng CRON sang lịch của Agent; dòng nào sai thì báo rõ dòng đó
        schedules: Dict[str, sql_agent_jobs.AgentSchedule] = {}    # ◄ từ điển loại -> lịch Agent
        # ◄ duyệt FULL, DIFF, LOG
        for backup_type, entry in (("FULL", self.ent_full), ("DIFF", self.ent_diff), ("LOG", self.ent_log)):
            try:
                # ◄ đổi CRON sang AgentSchedule (dùng cùng bộ phân tích CRON với Task Scheduler)
                schedules[backup_type] = sql_agent_jobs.cron_to_agent_schedule(entry.get().strip())
            except ValueError as error:    # ◄ CRON sai
                self.show_error("CRON chưa hợp lệ", f"Lịch {backup_type}: {error}")    # ◄ báo lỗi nêu rõ dòng nào
                return None    # ◄ thoát

        # (CSDL ở recovery SIMPLE không sao lưu LOG được: create_backup_jobs tự bỏ qua job LOG)
        return {"database": self.current_db,    # ◄ gói dữ liệu cho bước tạo job
                # ◄ thư mục bỏ dấu \ cuối (job tự thêm lại khi ghép)
                "base_path": normalize_windows_directory(base_path).rstrip("\\") or base_path,
                "stripes": stripes,    # ◄ số tệp
                "schedules": schedules}    # ◄ các lịch
```

`sql_agent_jobs.cron_to_agent_schedule` (`src/services/sql_agent_jobs.py`) nạp trễ hàm `cron_to_schtasks_args` từ chính tệp này để tránh vòng import; vì vậy nếu đổi tên hàm này phải sửa cả bên đó.

### Dòng 1302–1325 — `_create_agent_jobs` (1): hộp thoại xác nhận

```python
    def _create_agent_jobs(self):    # ◄ bấm "Tạo job SQL Agent"
        """Bấm "🧩 Tạo job SQL Agent": hỏi xác nhận rồi tạo 3 job FULL/DIFF/LOG ở luồng nền."""
        values = self._collect_agent_job_input()    # ◄ đọc và kiểm tra các ô
        if values is None:    # ◄ sai thì thoát
            return
        database, schedules = values["database"], values["schedules"]    # ◄ lấy CSDL và các lịch
        names = sql_agent_jobs.job_names(database)    # ◄ tên 3 job BK_FULL_<CSDL>, ...

        # Hộp thoại xác nhận liệt kê đúng những gì sẽ được tạo
        lines = [f"  • {names[backup_type]}: {schedule.description}"    # ◄ mỗi dòng "• tên job: mô tả lịch"
                 for backup_type, schedule in schedules.items()]
        warning = ""    # ◄ cảnh báo thêm nếu Agent dừng
        if self._agent_status is not None and self._agent_status.running is False:    # ◄ Agent đang dừng
            # ◄ nội dung cảnh báo
            warning = "\n\n⚠ SQL Server Agent đang DỪNG: job chỉ chạy sau khi dịch vụ được bật lại."
        if not self.ask_ok_cancel(    # ◄ hộp thoại xác nhận; Hủy thì thoát
                "Tạo job SQL Server Agent",
                f"Tạo các job sao lưu cho CSDL [{database}] (job cũ cùng tên sẽ được thay thế):\n"
                + "\n".join(lines)
                + f"\n\nThư mục lưu trữ (trên máy SQL Server): {values['base_path']}"
                  f"\nSố tệp mỗi bản sao lưu: {values['stripes']}"
                + warning
                + "\n\nNếu CSDL này đã có tác vụ Windows Task Scheduler (BK_*), hãy xóa chúng sau "
                  "khi tạo job để không sao lưu hai lần."):
            return    # ◄ thoát nếu không đồng ý
```

### Dòng 1327–1351 — `_create_agent_jobs` (2): tạo job ở luồng nền

```python
        self._log(f"=== Tạo job SQL Server Agent cho [{database}] ===", clear=True)    # ◄ ghi log; xóa log cũ
        self._set_agent_buttons(False)    # ◄ khóa 3 nút

        def created(result: sql_agent_jobs.JobCreationResult):    # ◄ callback thành công
            for name in result.created:    # ◄ job đã tạo
                self._log(f"[OK] Đã tạo job {name}")    # ◄ ghi từng job
            for name, reason in result.skipped.items():    # ◄ job bị bỏ qua (ví dụ LOG khi CSDL ở SIMPLE)
                self._log(f"[BỎ QUA] {name}: {reason}")    # ◄ ghi lý do
            # ◄ nhắc nơi xem lịch sử
            self._log("• Xem lịch sử chạy ở mục Giám sát > Lịch sử job, hoặc bấm '🔍 Kiểm tra job'.")
            message = "Đã tạo:\n" + "\n".join(result.created)    # ◄ nội dung hộp thoại
            if result.skipped:    # ◄ có job bị bỏ qua
                message += "\n\nBỏ qua:\n" + "\n".join(f"{name}: {reason}"
                                                       for name, reason in result.skipped.items())
            self.show_info("Đã tạo job", message)    # ◄ hộp thoại kết quả

        def failed(error: BaseException):    # ◄ callback lỗi
            # Lỗi thường gặp: tài khoản đang kết nối không phải sysadmin
            self._log(f"[LỖI] Không tạo được job:\n{describe_sql_error(error)}")    # ◄ ghi log lỗi tiếng Việt
            self.show_error("Không tạo được job", describe_sql_error(error))    # ◄ hộp thoại lỗi

        # ◄ tạo job ở luồng nền (màn hình chờ)
        self.run_async(sql_agent_jobs.create_backup_jobs, self.sql, database, values["base_path"],
                       values["stripes"], schedules,
                       on_success=created, on_error=failed,
                       on_done=lambda: self._set_agent_buttons(True),
                       loading=True, name="CreateAgentJobs")    # ◄ loading=True
```

Lỗi thường gặp là tài khoản đang kết nối không phải `sysadmin` (xem `describe_sql_error`). Hộp thoại xác nhận nhắc xóa task Windows `BK_*` cũ để không sao lưu hai lần: tác vụ Task Scheduler và job Agent dùng cùng tiền tố tên `BK_<LOẠI>_<CSDL>`, nhưng là hai hệ lập lịch độc lập.

### Dòng 1353–1379 — `_check_agent_jobs`

```python
    def _check_agent_jobs(self):    # ◄ bấm "Kiểm tra job"
        """Bấm "🔍 Kiểm tra job": hiện tình trạng 3 job của CSDL đang chọn (lịch, lần chạy, kết quả)."""
        if not self.require_connection():    # ◄ phải đã kết nối
            return
        if not self.current_db:    # ◄ phải có CSDL
            self.show_warning("Chưa chọn CSDL", "Chọn CSDL trước.")
            return
        database = self.current_db    # ◄ CSDL đang chọn
        names = sql_agent_jobs.job_names(database)    # ◄ tên 3 job
        self._log(f"=== Job SQL Server Agent của [{database}] ===", clear=True)    # ◄ ghi log
        self._set_agent_buttons(False)    # ◄ khóa nút

        def loaded(jobs):    # ◄ callback thành công; `jobs` là dict loại -> AgentJob hoặc None
            for backup_type, job in jobs.items():    # ◄ duyệt từng loại
                if job is None:    # ◄ chưa có job
                    self._log(f"{names[backup_type]}: CHƯA CÓ")    # ◄ ghi "CHƯA CÓ"
                    continue    # ◄ sang loại khác
                # ◄ ghi tên, trạng thái bật/tắt, mô tả lịch
                self._log(f"{job.name}: {'BẬT' if job.enabled else 'TẮT'} | lịch: {job.schedule_text}\n"
                          # ◄ lần chạy gần nhất và kết quả
                          f"   lần chạy gần nhất: {format_moment(job.last_run) or '(chưa chạy)'} "
                          f"{job.last_outcome}\n"
                          # ◄ lần chạy kế tiếp
                          f"   lần chạy kế tiếp: {format_moment(job.next_run) or '-'}")

        self.run_async(sql_agent_jobs.find_backup_jobs, self.sql, database,    # ◄ đọc job từ msdb ở luồng nền
                       on_success=loaded,
                       # ◄ lỗi thì ghi vào log
                       on_error=lambda error: self._log(f"[LỖI] {describe_sql_error(error)}"),
                       on_done=lambda: self._set_agent_buttons(True),
                       name="CheckAgentJobs")
```

### Dòng 1381–1407 — `_delete_agent_jobs`

```python
    def _delete_agent_jobs(self):    # ◄ bấm "Xóa job SQL Agent"
        """Bấm "🗑️ Xóa job SQL Agent": xóa 3 job của CSDL đang chọn (hỏi xác nhận trước)."""
        if not self.require_connection():    # ◄ phải đã kết nối
            return
        if not self.current_db:    # ◄ phải có CSDL
            self.show_warning("Chưa chọn CSDL", "Chọn CSDL trước.")
            return
        database = self.current_db    # ◄ CSDL đang chọn
        if not self.ask_ok_cancel("Xóa job SQL Server Agent",    # ◄ hỏi xác nhận
                                  f"Xóa các job sao lưu tự động (FULL/DIFF/LOG) của CSDL [{database}]?\n"
                                  "Các tệp backup đã tạo không bị xóa."):
            return    # ◄ thoát nếu hủy
        self._log(f"=== Xóa job SQL Server Agent của [{database}] ===", clear=True)    # ◄ ghi log
        self._set_agent_buttons(False)    # ◄ khóa nút

        def deleted(job_list: List[str]):    # ◄ callback thành công; job_list là danh sách tên job đã xóa
            if job_list:    # ◄ có job
                for name in job_list:
                    self._log(f"[OK] Đã xóa job {name}")    # ◄ ghi từng job đã xóa
            else:
                self._log("Không có job nào để xóa.")    # ◄ không có job nào

        self.run_async(sql_agent_jobs.delete_backup_jobs, self.sql, database,    # ◄ xóa ở luồng nền
                       on_success=deleted,
                       # ◄ lỗi thì ghi vào log
                       on_error=lambda error: self._log(f"[LỖI] {describe_sql_error(error)}"),
                       on_done=lambda: self._set_agent_buttons(True),
                       name="DeleteAgentJobs")
```

**Tóm tắt luồng với SQL Server Agent.** `on_show` -> `_refresh_agent_availability` (luồng nền: `load_server_overview`) -> `_set_agent_available(True)` hiện nút gạt và mở khung Agent. Bấm tạo job: `_collect_agent_job_input` (kiểm tra, lưu cấu hình) -> hộp thoại xác nhận -> `sql_agent_jobs.create_backup_jobs` ở luồng nền -> báo kết quả. Kiểm tra và xóa dùng `find_backup_jobs`, `delete_backup_jobs`.

### Dòng 1409–1445 — Chọn PS1 và lưu cấu hình Task Scheduler

```python
    # ============================ Task Scheduler ============================

    def _choose_ps1_path(self):    # ◄ chọn nơi lưu script PS1
        """Chọn nơi lưu script PS1."""
        path = filedialog.asksaveasfilename(    # ◄ hộp thoại "Lưu thành"
            # ◄ gắn vào cửa sổ chính; đuôi mặc định .ps1
            title="Lưu file PowerShell", defaultextension=".ps1", parent=self.winfo_toplevel(),
            filetypes=[("PowerShell Script", "*.ps1"), ("All Files", "*.*")]    # ◄ bộ lọc loại tệp
        )
        if path:    # ◄ có chọn
            self._set_entry(self.ent_ps1, path.replace("/", "\\"))    # ◄ điền vào ô, đổi / thành \
            self._persist_scheduler_fields()    # ◄ lưu cấu hình

    def _persist_scheduler_fields(self) -> bool:    # ◄ lưu các ô Task Scheduler vào cấu hình CSDL hiện tại
        """Lưu các trường Task Scheduler vào config DB hiện tại. Trả True nếu ghi được tệp."""
        if not self.current_db:    # ◄ chưa có CSDL
            return False    # ◄ trả False
        scheduler = self._db_settings(self.current_db)["scheduler"]    # ◄ nhánh scheduler
        scheduler["instance"] = self.ent_instance.get().strip() or DEFAULT_INSTANCE    # ◄ instance; trống thì mặc định
        scheduler["stripes"] = self._read_stripes(1)    # ◄ số stripe
        scheduler["ps1_path"] = self.ent_ps1.get().strip() or DEFAULT_PS1_PATH    # ◄ đường dẫn PS1
        scheduler["run_always"] = True  # cố định theo yêu cầu    # ◄ luôn chạy nền
        scheduler["user"] = self.ent_user.get().strip()    # ◄ tài khoản Windows
        # Mật khẩu giữ nguyên từng ký tự; khi ghi ra tệp sẽ được mã hóa bằng DPAPI (utils/app_config.py)
        scheduler["pass"] = self.ent_pass.get()    # ◄ mật khẩu giữ nguyên ký tự
        scheduler["sql_user"] = self.ent_sql_user.get().strip()    # ◄ tài khoản SQL
        scheduler["sql_pass"] = self.ent_sql_pass.get()    # ◄ mật khẩu SQL
        return self.owner.save_config(silent=True)    # ◄ ghi tệp; trả True nếu ghi được

    def _backup_dir_for_current_db(self) -> Optional[str]:    # ◄ thư mục backup của CSDL đang chọn
        """Thư mục backup của CSDL đang chọn (ưu tiên ô nhập, sau đó tới cấu hình đã lưu)."""
        if not self.current_db:    # ◄ chưa có CSDL
            return None    # ◄ trả None
        typed = self.ent_dir.get().strip()    # ◄ giá trị ô nhập
        if typed:    # ◄ có nhập
            self._persist_for_current_db()    # ◄ lưu luôn vào cấu hình
            return typed    # ◄ trả giá trị vừa nhập
        return self._db_settings(self.current_db).get("backup_dir")    # ◄ không nhập thì lấy giá trị đã lưu
```

### Dòng 1447–1480 — `_generate_ps1`: ghi tệp script

```python
    def _generate_ps1(self):    # ◄ tạo tệp script PowerShell
        """
        Sinh script PowerShell:
        - Có ghi log (BasePath\\_TaskLogs\\DB.log)
        - Hỗ trợ SqlUser/SqlPass (nếu tài khoản Windows không có quyền SQL)
        - Xử lý lỗi: ghi FAIL vào log và ném ngoại lệ (để Task thấy LastRun != 0)
        - Một tệp script dùng chung cho mọi CSDL (tên CSDL truyền qua tham số -Database)
        """
        if not self.current_db:    # ◄ chưa chọn CSDL
            self.show_warning("Chưa chọn CSDL", "Chọn CSDL trước.")    # ◄ nhắc
            return    # ◄ thoát
        backup_dir = self._backup_dir_for_current_db()    # ◄ thư mục sao lưu
        if not backup_dir:    # ◄ không có
            # ◄ nhắc
            self.show_warning("Thiếu thông tin", "Chưa có thư mục lưu trữ cho CSDL này.")
            return    # ◄ thoát

        ps1_path = self.ent_ps1.get().strip() or DEFAULT_PS1_PATH    # ◄ đường dẫn PS1
        # ◄ đường dẫn log hiển thị cho người dùng
        log_path = os.path.join(backup_dir.rstrip("\\/"), "_TaskLogs", f"{self.current_db}.log")
        self._persist_scheduler_fields()    # ◄ lưu các ô

        try:    # ◄ ghi tệp
            directory = os.path.dirname(ps1_path)    # ◄ thư mục cha
            if directory:    # ◄ có
                os.makedirs(directory, exist_ok=True)    # ◄ tạo nếu chưa có
            # utf-8-sig: Windows PowerShell 5.1 cần BOM để đọc đúng tệp UTF-8
            with open(ps1_path, "w", encoding="utf-8-sig", newline="\r\n") as stream:    # ◄ utf-8-sig: có BOM; newline="\r\n" ghi kết thúc dòng kiểu Windows
                stream.write(_PS1_CONTENT)    # ◄ ghi nội dung script
        except OSError as error:    # ◄ lỗi ghi tệp
            self.show_error("Lỗi", f"Không lưu được PS1: {error}")    # ◄ báo lỗi
            return    # ◄ thoát

        # ◄ ghi log
        self._log(f"[OK] Đã ghi PS1: {ps1_path}\n• Log: {log_path}\n• Hỗ trợ SqlUser/SqlPass (nếu cần).",
                  clear=True)
        # ◄ báo thành công
        self.show_info("Tạo PS1", f"Đã tạo script:\n{ps1_path}\nScript hỗ trợ SQL Auth tuỳ chọn.")
```

Chỉ có **một** tệp `.ps1` dùng chung cho mọi CSDL (tên CSDL, thư mục, loại sao lưu truyền qua tham số của task). Vì vậy tạo lại script ở bất kỳ CSDL nào cũng ghi đè script mà các CSDL khác đang dùng; chỉ nên thay đổi nội dung khi sửa `_PS1_CONTENT`.

### Dòng 1482–1494 — `_task_names`, `_cmd_line`, `_credential_target`

```python
    def _task_names(self) -> Dict[str, str]:    # ◄ tên 3 task theo CSDL
        """Tên 3 task chuẩn hoá theo DB."""
        database = self.current_db or "DB"    # ◄ CSDL hoặc "DB" nếu chưa chọn
        # ◄ BK_FULL_<CSDL>, BK_DIFF_<CSDL>, BK_LOG_<CSDL>
        return {"FULL": f"BK_FULL_{database}", "DIFF": f"BK_DIFF_{database}", "LOG": f"BK_LOG_{database}"}

    @staticmethod    # ◄ staticmethod
    def _cmd_line(arguments: List[str]) -> str:    # ◄ ghép danh sách tham số thành một dòng lệnh cho tệp .cmd
        """Một dòng lệnh cho tệp .cmd (thoát ký tự đặc biệt của cmd.exe)."""
        # ◄ list2cmdline quote đúng kiểu Windows rồi thoát ký tự đặc biệt của cmd
        return escape_for_cmd(subprocess.list2cmdline(arguments), batch_file=True)

    def _credential_target(self, ps1_path: str) -> str:    # ◄ nơi lưu tệp tài khoản SQL
        """Nơi lưu tệp tài khoản SQL của CSDL đang chọn (script PS1 tự tìm ở đúng chỗ này)."""
        # ◄ <thư mục script>\cred\<CSDL>.sqlcred (script PS1 tìm đúng chỗ này)
        return os.path.join(os.path.dirname(ps1_path) or ".", "cred", f"{self.current_db}.sqlcred")
```

### Dòng 1496–1540 — `_task_creation_lines` (1): kiểm tra đầu vào

```python
    def _task_creation_lines(self) -> Optional[List[str]]:    # ◄ chuẩn bị mọi thứ và trả các dòng lệnh để tạo task
        """
        Chuẩn bị mọi thứ để tạo 3 tác vụ FULL/DIFF/LOG của CSDL đang chọn và trả về các dòng lệnh
        (chạy bằng quyền Administrator):
          - Tệp XML định nghĩa tác vụ: <thư mục script>\\tasks\\BK_<LOẠI>_<DB>.xml (không chứa mật khẩu).
            Tạo tác vụ bằng /XML thay cho /TR nên không còn giới hạn 261 ký tự của dòng lệnh.
          - schtasks /Create /XML ... /RU /RP (mật khẩu Windows chỉ nằm trong tệp .cmd tạm, tự xóa).
          - Tài khoản SQL (nếu có): ghi vào tệp mã hóa DPAPI phạm vi máy, giới hạn quyền đọc bằng icacls.
        """
        if not self.current_db:    # ◄ chưa có CSDL
            self.show_warning("Chưa chọn CSDL", "Chọn CSDL trước.")    # ◄ nhắc
            return None    # ◄ thoát
        backup_dir = self._backup_dir_for_current_db()    # ◄ thư mục sao lưu
        if not backup_dir:    # ◄ không có
            # ◄ nhắc
            self.show_warning("Thiếu thông tin", "Chưa có thư mục lưu trữ cho CSDL này.")
            return None    # ◄ thoát

        # Lấy thông tin MỚI NHẤT từ các ô nhập và lưu lại
        self._persist_scheduler_fields()    # ◄ lưu giá trị ô nhập mới nhất
        db_cfg = self._db_settings(self.current_db)    # ◄ cấu hình CSDL
        schedule = db_cfg["schedule"]    # ◄ lịch CRON
        scheduler = db_cfg["scheduler"]    # ◄ cấu hình Task Scheduler
        user, password = scheduler.get("user", ""), scheduler.get("pass", "")    # ◄ tài khoản và mật khẩu Windows
        if not user or not password:    # ◄ thiếu
            # ◄ báo lỗi
            self.show_error("Thiếu thông tin", "Cần nhập User/Password (Windows) để tạo task chạy nền.")
            return None    # ◄ thoát

        ps1_path = scheduler.get("ps1_path") or DEFAULT_PS1_PATH    # ◄ đường dẫn PS1
        if not os.path.isfile(ps1_path):    # ◄ tệp không tồn tại
            self.show_error("Thiếu script PS1",    # ◄ báo lỗi
                            f"Không tìm thấy file PS1:\n{ps1_path}\nHãy tạo bằng '✍️ Tạo file script' trước.")
            return None    # ◄ thoát
        if not self._ensure_current_ps1(ps1_path):    # ◄ bảo đảm PS1 là phiên bản mới
            return None    # ◄ thất bại thì thoát

        base = normalize_windows_directory(backup_dir) or backup_dir    # ◄ thư mục gốc đã chuẩn hóa
        if not re.fullmatch(r"[A-Za-z]:\\", base):    # ◄ trừ trường hợp đường dẫn là gốc ổ đĩa (D:\)
            # ◄ bỏ dấu \ cuối
            base = base.rstrip("\\")    # Giữ "D:\" (bỏ "\" thì "D:" là thư mục hiện hành của ổ D)
        # ◄ tham số chung của powershell.exe
        common = ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
                  "-File", ps1_path,
                  "-Instance", scheduler.get("instance") or DEFAULT_INSTANCE,    # ◄ tên instance
                  "-Database", self.current_db,    # ◄ CSDL
                  "-BasePath", base,    # ◄ thư mục gốc
                  "-Stripes", str(scheduler.get("stripes") or 1),    # ◄ số stripe
                  # ◄ tệp log
                  "-LogPath", os.path.join(base, "_TaskLogs", f"{self.current_db}.log")]
```

### Dòng 1542–1570 — `_task_creation_lines` (2): ghi XML và dựng lệnh schtasks

```python
        task_folder = os.path.join(os.path.dirname(ps1_path) or ".", "tasks")    # ◄ thư mục chứa tệp XML (cạnh script)
        names = self._task_names()    # ◄ tên 3 task
        lines: List[str] = []    # ◄ các dòng lệnh kết quả
        try:    # ◄ ghi tệp
            os.makedirs(task_folder, exist_ok=True)    # ◄ tạo thư mục
            # ◄ duyệt FULL, DIFF, LOG
            for key, cron_key, type_name in (("FULL", "full", "Full"), ("DIFF", "diff", "Diff"),
                                             ("LOG", "log", "Log")):
                arguments = subprocess.list2cmdline(common + ["-Type", type_name])    # ◄ tham số của powershell.exe cho loại này, đã quote
                # ◄ dựng XML từ CRON
                xml = build_task_xml(schedule.get(cron_key, ""), "powershell.exe", arguments, user,
                                     # ◄ mô tả tác vụ
                                     description=f"Sao lưu {type_name.upper()} CSDL {self.current_db} "
                                                 f"(tạo bởi phần mềm)")
                xml_path = os.path.join(task_folder, f"{names[key]}.xml")    # ◄ đường dẫn tệp XML
                # Task Scheduler đọc tệp XML dạng UTF-16 (có BOM)
                # ◄ Task Scheduler đọc tệp XML UTF-16
                with open(xml_path, "w", encoding="utf-16", newline="\r\n") as stream:
                    stream.write(xml)    # ◄ ghi
                # ◄ lệnh schtasks /Create từ XML; mật khẩu Windows nằm trong dòng lệnh này
                lines.append(self._cmd_line(["schtasks", "/Create", "/TN", names[key], "/XML", xml_path,
                                             "/RU", user, "/RP", password, "/F"]))
        except ValueError as error:    # ◄ CRON sai
            self.show_error("CRON/Thông tin chưa hợp lệ", str(error))    # ◄ báo lỗi
            return None    # ◄ thoát
        except OSError as error:    # ◄ lỗi ghi tệp
            # ◄ báo lỗi
            self.show_error("Lỗi", f"Không ghi được tệp định nghĩa tác vụ vào {task_folder}:\n{error}")
            return None    # ◄ thoát

        # ◄ lệnh ghi tệp tài khoản SQL (nếu có)
        credential_lines = self._credential_lines(ps1_path, user, scheduler.get("sql_user", ""),
                                                  scheduler.get("sql_pass", ""))
        if credential_lines is None:    # ◄ lỗi
            return None    # ◄ thoát
        return credential_lines + lines    # ◄ lệnh tài khoản SQL chạy trước, rồi các lệnh tạo task
```

Mật khẩu Windows chỉ nằm trong tệp `.cmd` tạm (xem `_run_elevated_batch`) và trong màn hình "Hiển thị lệnh"; tệp XML không chứa mật khẩu. `/RU` `/RP` cho phép tạo tác vụ chạy "dù người dùng có đăng nhập hay không".

### Dòng 1572–1584 — `_ensure_current_ps1`

```python
    def _ensure_current_ps1(self, ps1_path: str) -> bool:    # ◄ cập nhật script PS1 cũ lên phiên bản mới
        """Script PS1 do bản cũ tạo không đọc được tệp tài khoản SQL: tự cập nhật sang phiên bản mới."""
        try:    # ◄ đọc đầu tệp
            # ◄ đọc 400 ký tự đầu (bỏ BOM nhờ utf-8-sig)
            with open(ps1_path, "r", encoding="utf-8-sig", errors="replace") as stream:
                if PS1_VERSION_MARKER in stream.read(400):    # ◄ có dấu phiên bản đúng
                    return True    # ◄ không cần cập nhật
            with open(ps1_path, "w", encoding="utf-8-sig", newline="\r\n") as stream:    # ◄ ghi đè bản mới
                stream.write(_PS1_CONTENT)    # ◄ ghi
        except OSError as error:    # ◄ lỗi ghi
            # ◄ báo
            self.show_error("Lỗi", f"Không cập nhật được script PS1:\n{ps1_path}\n{error}")
            return False    # ◄ thoát
        self._log(f"• Đã cập nhật script PS1 lên phiên bản mới: {ps1_path}")    # ◄ ghi log
        return True    # ◄ thành công
```

### Dòng 1586–1615 — `_credential_lines`

```python
    def _credential_lines(self, ps1_path: str, run_as: str, sql_user: str,    # ◄ các dòng lệnh ghi/xóa tệp tài khoản SQL
                          sql_pass: str) -> Optional[List[str]]:
        """
        Các dòng lệnh ghi/xóa tệp tài khoản SQL của CSDL đang chọn.
        Mật khẩu được mã hóa bằng DPAPI PHẠM VI MÁY (tác vụ có thể chạy bằng tài khoản Windows khác
        với người đang dùng phần mềm), rồi icacls chỉ cho tài khoản chạy tác vụ, Administrators và
        SYSTEM đọc tệp. Tệp được ghi tạm rồi chuyển vào chỗ trong cửa sổ Administrator, vì tệp cũ đã
        bị khóa quyền nên tài khoản thường không ghi đè được.
        """
        target = self._credential_target(ps1_path)    # ◄ nơi lưu tệp
        if not sql_user or not sql_pass:    # ◄ không dùng tài khoản SQL
            # Không dùng tài khoản SQL: xóa tệp cũ (nếu có) để script đăng nhập bằng tài khoản Windows
            # ◄ xóa tệp cũ nếu có
            return [escape_for_cmd(f'if exist "{target}" del /F /Q "{target}"', batch_file=True)]
        try:    # ◄ dùng tài khoản SQL
            protected = _MachineProtector().protect(sql_pass.encode("utf-8"))    # ◄ mã hóa mật khẩu bằng DPAPI phạm vi máy
            # ◄ JSON gồm user và password (base64 của dữ liệu đã mã hóa)
            payload = json.dumps({"user": sql_user, "password": base64.b64encode(protected).decode("ascii")})
            # ◄ tạo tệp tạm (delete=False để lệnh move lấy sau)
            with tempfile.NamedTemporaryFile("w", prefix="sqlcred_", suffix=".tmp", delete=False,
                                             encoding="utf-8") as stream:
                stream.write(payload)    # ◄ ghi
                temporary = stream.name    # ◄ lấy đường dẫn tệp tạm
        except (StoreError, OSError) as error:    # ◄ lỗi mã hóa hoặc ghi tệp
            self.show_error("Lỗi", f"Không mã hóa được mật khẩu SQL: {error}")    # ◄ báo lỗi
            return None    # ◄ thoát
        folder = os.path.dirname(target)    # ◄ thư mục đích của tệp tài khoản
        return [
            # ◄ tạo thư mục nếu chưa có (chạy trong cửa sổ Administrator)
            escape_for_cmd(f'if not exist "{folder}" mkdir "{folder}"', batch_file=True),
            self._cmd_line(["move", "/Y", temporary, target]),    # ◄ chuyển tệp tạm tới đích (ghi đè)
            # ◄ icacls: bỏ kế thừa quyền, chỉ cho tài khoản chạy tác vụ đọc, cùng Administrators và SYSTEM toàn quyền
            self._cmd_line(["icacls", target, "/inheritance:r", "/grant:r", f"{run_as}:R",
                            "*S-1-5-32-544:F", "*S-1-5-18:F"]),
        ]
```

`*S-1-5-32-544` là SID của nhóm Administrators và `*S-1-5-18` là SYSTEM, viết theo SID để chạy được trên Windows mọi ngôn ngữ. Tệp tạm `sqlcred_*.tmp` nằm ở thư mục TEMP của người dùng đang mở phần mềm với mật khẩu đã mã hóa theo máy; nó chỉ bị xóa nếu lệnh `move` chạy.

### Dòng 1617–1647 — `_check_tasks`

```python
    def _check_tasks(self):    # ◄ kiểm tra 3 task có tồn tại không
        """Kiểm tra 3 task của CSDL hiện tại đã tồn tại trong Task Scheduler chưa (luồng nền)."""
        names = self._task_names()    # ◄ tên 3 task
        self._log("=== Kiểm tra Task Scheduler ===", clear=True)    # ◄ ghi log
        self.btn_check_tasks.configure(state="disabled")    # ◄ khóa nút

        def work() -> Dict[str, Optional[bool]]:    # ◄ hàm chạy ở luồng nền
            result: Dict[str, Optional[bool]] = {}    # ◄ kết quả: True, False hoặc None
            for label in ("FULL", "DIFF", "LOG"):    # ◄ duyệt
                try:    # ◄ thử
                    process = subprocess.run(    # ◄ chạy schtasks /Query
                        ["schtasks", "/Query", "/TN", names[label]],
                        capture_output=True, text=True, shell=False, check=False,    # ◄ không dùng shell, không ném lỗi theo mã thoát
                        timeout=30, creationflags=_CREATE_NO_WINDOW)    # ◄ tối đa 30 giây, không bật cửa sổ console
                    result[label] = process.returncode == 0    # ◄ mã 0 là task tồn tại
                except (OSError, subprocess.SubprocessError) as error:    # ◄ lỗi chạy chương trình
                    # ◄ ghi cảnh báo
                    logger.warning("Không truy vấn được task %s: %s", names[label], error)
                    result[label] = None    # ◄ không xác định
            return result    # ◄ trả kết quả

        def finished(result: Dict[str, Optional[bool]]):    # ◄ callback thành công
            for label in ("FULL", "DIFF", "LOG"):    # ◄ duyệt
                # ◄ đổi sang chữ
                state = {True: "ĐÃ TỒN TẠI", False: "CHƯA CÓ", None: "KHÔNG KIỂM TRA ĐƯỢC"}[result[label]]
                self._log(f"{label}: {names[label]} -> {state}")    # ◄ ghi từng dòng
            self.show_info("Kiểm tra task",    # ◄ hộp thoại hoàn tất
                           "Đã hoàn tất quá trình kiểm tra.\nXem kết quả trong khung trạng thái bên dưới.")

        self.run_async(work, on_success=finished,    # ◄ chạy ở luồng nền
                       # ◄ lỗi thì ghi log
                       on_error=lambda error: self._log(f"[LỖI] Không kiểm tra được task: {error}"),
                       # ◄ mở lại nút
                       on_done=lambda: self.btn_check_tasks.configure(state="normal"),
                       name="CheckTasks")
```

### Dòng 1649–1682 — `_run_elevated_batch`: chạy tệp .cmd bằng quyền Administrator

```python
    def _run_elevated_batch(self, prefix: str, lines: List[str], success_title: str,    # ◄ ghi lệnh vào tệp .cmd tạm rồi chạy nâng quyền
                            success_message: str):
        """
        Ghi các lệnh vào một tệp .cmd tạm rồi chạy bằng quyền Administrator (UAC).
        Tệp tạm có thể chứa mật khẩu nên tự xóa chính nó sau khi chạy xong.
        """
        try:    # ◄ ghi tệp
            # ◄ tệp tạm không tự xóa; ghi văn bản, không đổi \n
            with tempfile.NamedTemporaryFile(prefix=prefix, suffix=".cmd", delete=False, mode="w",
                                             encoding="utf-8", newline="") as stream:
                batch_path = stream.name    # ◄ đường dẫn tệp
                stream.write("@echo on\r\n")    # ◄ bật hiển thị lệnh
                # Đọc tệp theo UTF-8 để đường dẫn/tên có dấu tiếng Việt không bị sai mã
                stream.write("chcp 65001 > nul\r\n")    # ◄ đổi code page sang UTF-8
                for line in lines:    # ◄ các lệnh
                    stream.write(line + "\r\n")    # ◄ ghi từng dòng
                stream.write(BATCH_SELF_DELETE_LINE + "\r\n")    # ◄ dòng cuối: tự xóa tệp TRƯỚC, rồi mới in "Done" và chờ phím (hằng ở dòng 67)
        except OSError as error:    # ◄ lỗi ghi
            self.show_error("Lỗi", f"Không tạo được file batch: {error}")    # ◄ báo lỗi
            return    # ◄ thoát

        self._log(f"→ Mở Administrator và chạy: {batch_path}")    # ◄ ghi log
        try:    # ◄ thử xin quyền
            # ◄ ShellExecuteW với động từ "runas" mở UAC; trả mã > 32 nếu thành công
            result = ctypes.windll.shell32.ShellExecuteW(None, "runas", "cmd.exe", f'/c "{batch_path}"', None, 1)
        except (AttributeError, OSError) as error:    # ◄ lỗi gọi
            self._remove_file(batch_path)    # ◄ xóa tệp
            self.show_error("Lỗi", f"Không thể chạy nâng quyền: {error}")    # ◄ báo lỗi
            return    # ◄ thoát
        if result <= 32:    # ◄ người dùng từ chối UAC hoặc lỗi
            # Người dùng từ chối UAC hoặc lỗi: xóa tệp ngay vì nó sẽ không tự xóa được
            self._remove_file(batch_path)    # ◄ xóa tệp ngay
            self.show_error("Không thể nâng quyền",    # ◄ báo lỗi kèm mã
                            f"Mã lỗi ShellExecute: {result}\nHãy thử lại và chọn Yes ở hộp thoại xin quyền Administrator.")
        else:    # ◄ thành công
            self.show_info(success_title, success_message)    # ◄ báo đã mở cửa sổ
```

`ShellExecuteW(None, "runas", "cmd.exe", ...)` là cách Windows hiện hộp thoại UAC (Điều khiển tài khoản người dùng). Hàm trả ngay khi cửa sổ Administrator mở, **không** chờ lệnh chạy xong, nên thông báo "Đang tạo task" ở dòng 1679 chưa nói gì về kết quả thực; người dùng chỉ biết qua nút "🔍 Kiểm tra task". `(goto) 2>nul & del "%~f0"` (trong hằng `BATCH_SELF_DELETE_LINE`, dòng 67) là mẹo cho tệp batch tự xóa khi đang chạy; lệnh xóa đứng trước lệnh chờ phím nên đóng cửa sổ bằng nút X cũng không để lại tệp.

### Dòng 1684–1720 — `_remove_file`, `_create_tasks_elevated`, `_delete_tasks_elevated`

```python
    @staticmethod    # ◄ staticmethod
    def _remove_file(path: str):    # ◄ xóa tệp, nuốt lỗi
        try:
            os.remove(path)    # ◄ xóa
        except OSError:    # ◄ lỗi hệ điều hành
            pass

    def _create_tasks_elevated(self):    # ◄ bấm "Tạo schtasks"
        """
        Tạo 3 task FULL/DIFF/LOG từ tệp XML (xem _task_creation_lines):
        - Gộp lệnh vào 1 .cmd tạm (tự xóa sau khi chạy vì có mật khẩu Windows)
        - Mở cmd.exe 'Run as Administrator' để thực thi (UAC)
        """
        lines = self._task_creation_lines()    # ◄ dựng các dòng lệnh
        if not lines:    # ◄ rỗng nghĩa là có lỗi đã báo
            return    # ◄ thoát
        self._run_elevated_batch("create_tasks_", lines, "Đang tạo task",    # ◄ chạy nâng quyền
                                 "Cửa sổ Administrator đã mở để tạo task.")

    def _delete_tasks_elevated(self):    # ◄ bấm "Xóa task"
        """Xoá 3 task tương ứng DB hiện tại (nâng quyền Admin)."""
        if not self.current_db:    # ◄ chưa chọn CSDL
            self.show_warning("Chưa chọn CSDL", "Chọn CSDL trước.")    # ◄ nhắc
            return    # ◄ thoát
        names = self._task_names()    # ◄ tên task
        if not self.ask_ok_cancel("Xóa task",    # ◄ hỏi xác nhận
                                  "Xóa 3 tác vụ sao lưu tự động (FULL/DIFF/LOG) của CSDL "
                                  f"[{self.current_db}] khỏi Task Scheduler?"):
            return    # ◄ thoát nếu hủy
        # ◄ schtasks /Delete cho cả 3 task
        lines = [escape_for_cmd(subprocess.list2cmdline(["schtasks", "/Delete", "/TN", name, "/F"]),
                                batch_file=True)
                 for name in (names["FULL"], names["DIFF"], names["LOG"])]
        ps1_path = self.ent_ps1.get().strip() or DEFAULT_PS1_PATH    # ◄ đường dẫn PS1
        target = self._credential_target(ps1_path)    # ◄ tệp tài khoản SQL
        # ◄ xóa luôn tệp tài khoản
        lines.append(escape_for_cmd(f'if exist "{target}" del /F /Q "{target}"', batch_file=True))
        self._run_elevated_batch("delete_tasks_", lines, "Đang xoá task",    # ◄ chạy nâng quyền
                                 "Cửa sổ Administrator đã mở để xoá task.")
```

### Dòng 1722–1734 — `_show_commands`

```python
    def _show_commands(self):    # ◄ hiển thị lệnh để người dùng tự copy
        """Hiển thị các lệnh tạo task để copy (tự chạy trong Command Prompt Admin)."""
        lines = self._task_creation_lines()    # ◄ dựng lệnh
        if not lines:    # ◄ có lỗi thì thoát
            return
        # ◄ ghi tiêu đề
        self._log("=== Lệnh tạo task (copy & chạy trong Command Prompt - Run as Administrator) ===", clear=True)
        for line in lines:    # ◄ từng dòng
            # Dòng đã được thoát cho tệp .cmd; gõ trực tiếp vào cmd thì "%%" phải là "%"
            self._log(line.replace("%%", "%"))    # ◄ bỏ %% (viết cho tệp .cmd) thành % khi gõ trực tiếp
        self.show_info("Lệnh đã sẵn sàng",    # ◄ thông báo
                       "Các lệnh đã hiển thị trong ô trạng thái phía dưới.\n"
                       "Hãy mở Command Prompt (cmd) 'Run as Administrator' và copy chạy.\n\n"
                       "Lưu ý: lệnh có chứa mật khẩu Windows, không gửi cho người khác.")
```

**Tóm tắt luồng Task Scheduler.** "✍️ Tạo file script" -> `_generate_ps1` ghi `_PS1_CONTENT`. "🛡️ Tạo schtasks" -> `_task_creation_lines` (kiểm tra ô nhập, `_ensure_current_ps1`, ghi XML cho ba loại bằng `build_task_xml`, dựng lệnh `schtasks /Create /XML`, thêm lệnh ghi tệp tài khoản SQL) -> `_run_elevated_batch` ghi `.cmd` tạm và mở UAC. "🔍 Kiểm tra task" chạy `schtasks /Query` ở luồng nền. "🗑️ Xóa task" dựng `schtasks /Delete` và xóa tệp tài khoản. Nút "📋 Hiển thị lệnh" chỉ in lại các dòng đã dựng.

**Lưu ý khi sửa tệp này**
- Tên task `BK_<LOẠI>_<CSDL>` và tên job Agent trùng tiền tố; đổi một bên thì `_task_names` và `sql_agent_jobs.job_names` phải đổi theo.
- `SQL_CREDENTIAL_ENTROPY` (dòng 59) phải trùng chuỗi trong script PS1 (dòng 96); đổi một nơi là script không giải mã được tệp tài khoản.
- Sửa `_PS1_CONTENT` thì tăng số phiên bản trong `PS1_VERSION_MARKER` (dòng 64) để `_ensure_current_ps1` tự ghi đè script cũ.
- Mọi hàm `_...` chạy ở luồng nền (`check_backup_folder`, `backup_manual_in_thread`) chỉ được chạm giao diện qua `self._log`, `self.ui(...)` hoặc callback của `run_async`.

