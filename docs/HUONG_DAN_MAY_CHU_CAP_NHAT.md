# Hướng dẫn từng bước: đưa bản cập nhật tới máy người dùng

Làm theo tài liệu này là chạy được cập nhật tự động, bằng một trong hai cách:

- **Cách A: thư mục chung** trên máy chủ Windows (`\\MAYCHU\releases`).
- **Cách B: máy chủ nhỏ** qua HTTP, mã nguồn ở [`update_server/`](../update_server/).

Các mục 1 và 2 làm một lần cho mỗi phần mềm. Mục 5 làm mỗi khi ra bản mới. Ví dụ dùng tên `DucQuan`; phần mềm
khác thì thay bằng `app_name` của nó. Mọi lệnh gõ trong PowerShell.

## Chọn cách nào

| | A. Thư mục chung | B. Máy chủ nhỏ |
|---|---|---|
| Cần gì | Một thư mục chia sẻ mà mọi máy đọc được | Một máy luôn bật, có Python |
| Phải trông chừng | Không | Có: chương trình phải luôn chạy |
| Phân quyền | Theo tài khoản Windows | Ai vào được mạng đều tải được |
| Hợp với | Công ty có miền (domain) hoặc máy chủ tệp sẵn có | Máy không vào miền, hoặc khác mạng nên không mở được thư mục chung |

**Nên chọn A nếu người dùng mở được thư mục chung mà không bị hỏi mật khẩu.** Đổi cách về sau vẫn được (mục 7).

---

## 1. Khóa ký: để làm gì, tạo thế nào

### 1.1 Khóa dùng để làm gì

Máy người dùng tự tải và tự chạy bản mới. Nếu không có gì để kiểm tra, ai ghi được tệp vào nơi phát hành cũng cài
được phần mềm của họ lên mọi máy. Khóa ký chặn việc đó. Nó gồm hai nửa, giống con dấu và mẫu dấu:

| Tệp trong `update_app\keys\` | Là gì | Ở đâu |
|---|---|---|
| `private_key.pem` | **Khóa bí mật** (con dấu), dùng để ký bản mới | Chỉ ở máy phát hành và bản sao lưu |
| `public_key.txt` | **Khóa công khai** (mẫu dấu), dùng để kiểm tra chữ ký | Nằm sẵn trong mọi máy đã cài; ai xem cũng không sao |

Khi phát hành, công cụ ghi mã băm SHA-256 của gói vào `latest.json` rồi ký tệp đó bằng khóa bí mật. Máy người dùng
kiểm chữ ký bằng khóa công khai, rồi mới tải và so mã băm. Sửa một byte ở đâu cũng bị từ chối.

### 1.2 Tạo khóa

Chuẩn bị môi trường trước (mục 2.1), rồi trong thư mục `update_app`:

```powershell
.venv_update\Scripts\python tools\keygen.py --passphrase
```

Lệnh hỏi một mật khẩu để bảo vệ tệp khóa; mỗi lần phát hành sẽ phải nhập lại. Làm ngay sau đó:

1. Chép cả thư mục `update_app\keys` và mật khẩu ra nơi an toàn (USB cất tủ, trình quản lý mật khẩu).
2. Không đưa thư mục này lên git, không gửi qua chat hay email. `.gitignore` đã chặn sẵn việc đưa lên git.

**Mỗi phần mềm chỉ tạo khóa một lần** và dùng cho mọi phiên bản về sau. Không tạo khóa theo từng phiên bản hay từng máy.

### 1.3 Mỗi phần mềm một khóa, hay dùng chung

**Nên mỗi phần mềm một khóa.** Mỗi dự án đã có thư mục `update_app\keys` riêng nên không tốn thêm công.

| | Mỗi phần mềm một khóa | Dùng chung một khóa |
|---|---|---|
| Lộ khóa | Chỉ phần mềm đó bị ảnh hưởng | Mọi phần mềm đều bị giả mạo được |
| Mất khóa | Chỉ phải cài lại phần mềm đó | Phải cài lại mọi phần mềm trên mọi máy |
| Giao phần mềm cho người khác | Giao đúng khóa của nó | Người đó ký được cả phần mềm còn lại |
| Phải giữ | Nhiều tệp khóa | Một tệp khóa |

Dùng chung vẫn chạy được về kỹ thuật, và không bị cài nhầm phần mềm này sang phần mềm kia, vì chữ ký bao gồm cả
`app_name`. Cái giá là một sự cố với khóa sẽ lan ra tất cả.

### 1.4 Đã có khóa từ trước chưa

Mở `data\update_information.json`. Nếu `public_key` có giá trị mà `update_app\keys` không có trên máy này thì khóa
đang nằm ở máy phát hành cũ:

- **Tìm được:** chép cả thư mục `keys` sang. `public_key.txt` phải giống hệt `public_key` trong tệp cấu hình.
- **Không tìm được, chưa máy nào cài phần mềm:** sửa `public_key` thành `""` rồi tạo khóa mới (mục 1.2).
- **Không tìm được, đã có máy cài:** xem mục 1.5.

### 1.5 Mất khóa, lộ khóa hoặc muốn đổi khóa

Máy đã cài chỉ tin khóa cũ và không có cách đổi từ xa. Phải làm lần lượt:

1. Tạo khóa mới: `tools\keygen.py --passphrase --force` (ghi đè khóa cũ), rồi sửa `public_key` thành `""`.
2. Đóng gói lại trình cài đặt và phát hành một bản mới (mục 2.4 và 5).
3. Chạy `DucQuan-Setup.exe` **một lần trên từng máy**. Từ đó trở đi lại tự động.

Nếu khóa bị **lộ**, hãy đổi quyền ghi của nơi phát hành trước, vì người giữ khóa chỉ gây hại được khi ghi được vào đó
(hoặc giả được máy chủ).

---

## 2. Chuẩn bị một lần trên máy phát hành

### 2.1 Môi trường Python

```powershell
cd <thư mục dự án>\update_app
py -3 -m venv .venv_update
.venv_update\Scripts\python -m pip install -r requirements.txt
```

Cần Python 3.12 trở lên. Không cần kích hoạt môi trường mỗi lần: `build_exe.py` và `run_publish.py` tự dùng nó.

### 2.2 Tạo hoặc chép khóa ký

Làm mục 1.2 (hoặc 1.4 nếu đã có khóa).

### 2.3 Điền nơi phát hành

Có **hai** địa chỉ cho **cùng một** thư mục, vì nhìn từ hai phía:

| Điền vào | Trường | Nhìn từ |
|---|---|---|
| `data\update_information.json` | `server` | máy **người dùng** (nơi đọc) |
| `update_app\publish_settings.json` | `release_root` | máy **phát hành** (nơi ghi) |

Giá trị cụ thể nằm ở mục 3 (cách A) hoặc mục 4 (cách B). Trong JSON, mỗi dấu `\` phải viết thành `\\`, hoặc dùng `/`.
`app_name` phải trùng `APP_NAME_SYSTEM` trong `src/utils/constants.py`.

### 2.4 Đóng gói hai công cụ đi kèm

Làm **sau khi** đã có khóa và đã điền `server`: nhấp đúp `update_app\build_exe.py`, hoặc:

```powershell
python build_exe.py
```

| Tệp tạo ra trong `update_app\dist` | Việc của nó | Làm lại khi |
|---|---|---|
| `Updater.exe` | Đi kèm phần mềm, tự tải và cài bản mới | sửa mã trong `update_app\updater\` |
| `DucQuan-Setup.exe` | Cài phần mềm lên máy mới | sửa mã trong `updater\`, hoặc đổi `server` / `app_name` / `exe_name` / khóa |

Quên đóng gói lại `DucQuan-Setup.exe` sau khi đổi cấu hình thì lệnh phát hành sẽ dừng và nhắc.

---

## 3. Cách A: thư mục chung trên máy chủ

Ví dụ máy chủ tên `MAYCHU`, thư mục thật `D:\releases`.

**Bước 1. Tạo và chia sẻ thư mục** (trên máy chủ, tài khoản quản trị):

1. Tạo `D:\releases`.
2. Chuột phải → *Properties* → *Sharing* → *Advanced Sharing* → tích *Share this folder*, tên chia sẻ `releases`.
3. *Permissions*: người dùng (`Domain Users`) chỉ **Read**; tài khoản phát hành **Change**.
4. Thẻ *Security*: người dùng **Read & execute**; tài khoản phát hành **Modify**.

Windows lấy quyền **chặt hơn** giữa bước 3 và 4, nên phải đặt cả hai. Đừng cho người dùng quyền ghi.

**Bước 2. Thử từ một máy người dùng:** mở `\\MAYCHU\releases` trong Explorer. Thư mục phải mở ra **không hỏi mật khẩu**.
Nếu bị hỏi hoặc bị từ chối (hay gặp khi máy không vào miền), cập nhật ngầm sẽ không chạy được: dùng cách B.

**Bước 3. Điền cấu hình** trên máy phát hành:

`data\update_information.json`

```json
{
    "Update_app": {
        "server": "\\\\MAYCHU\\releases",
        "app_name": "DucQuan",
        "current_version": "0.0.20",
        "exe_name": "DucQuan.exe",
        "public_key": ""
    }
}
```

`update_app\publish_settings.json`

```json
{
    "build_dir": "../output",
    "release_root": "//MAYCHU/releases",
    "notes": ""
}
```

Dùng đường dẫn `\\MAYCHU\...`, đừng dùng ổ mạng như `Z:\`: ổ mạng không có trên mọi máy.

**Bước 4.** Đóng gói công cụ (mục 2.4), rồi phát hành (mục 5).

---

## 4. Cách B: máy chủ nhỏ qua HTTP

`update_server\server.py` chỉ cho **tải xuống**, không nhận tệp gửi lên, và chỉ trả các tệp do công cụ phát hành tạo.
Nó chỉ dùng thư viện có sẵn của Python nên không phải cài thêm gì.

### 4.1 Chạy thử ngay trên máy của bạn

```powershell
cd <thư mục dự án>\update_server
python server.py --host 127.0.0.1
```

Mở <http://127.0.0.1:3838> trên trình duyệt: thấy trang "Phần mềm đang phát hành" là được. Dừng bằng `Ctrl+C`.

### 4.2 Đặt lên máy chủ

**Bước 1.** Cài Python 3.9 trở lên trên máy chủ, chọn *Install for all users*. Chép **cả thư mục** `update_server` sang, ví dụ
`D:\update_server`.

**Bước 2.** Sửa `server_settings.json` nếu cần:

| Trường | Ý nghĩa |
|---|---|
| `host` | `0.0.0.0` để mọi máy trong mạng vào được |
| `port` | Cổng, mặc định `3838` |
| `root` | Thư mục chứa bản phát hành. Mặc định `releases` nằm cạnh `server.py`; có thể ghi `D:/releases` |

**Bước 3.** Mở cổng trên tường lửa (PowerShell chạy bằng quyền quản trị):

```powershell
New-NetFirewallRule -DisplayName "May chu cap nhat" -Direction Inbound -Protocol TCP -LocalPort 3838 -Action Allow -Profile Domain,Private
```

**Bước 4.** Chạy `python server.py`. Màn hình in ra địa chỉ cần điền, ví dụ `http://192.168.1.50:3838`. Từ **máy khác**, mở
`http://192.168.1.50:3838/health`: thấy `"status": "ok"` là được.

**Bước 5.** Nhờ quản trị mạng giữ cố định IP của máy chủ, hoặc dùng tên máy (`http://MAYCHU:3838`). IP đổi thì mọi máy
mất cập nhật.

### 4.3 Tự chạy khi máy chủ khởi động

Lấy đường dẫn Python: `python -c "import sys; print(sys.executable)"`. Mở **Task Scheduler** → *Create Task*:

| Thẻ | Đặt |
|---|---|
| General | Tên `May chu cap nhat`; chọn *Run whether user is logged on or not* |
| Triggers | *New* → *At startup* |
| Actions | *Program*: đường dẫn `python.exe` vừa lấy; *Arguments*: `"D:\update_server\server.py"` |
| Conditions | Bỏ tích *Start the task only if the computer is on AC power* |
| Settings | **Bỏ tích** *Stop the task if it runs longer than 3 days*; tích *If the task fails, restart every* 1 phút |

Bỏ qua dòng "3 days" thì máy chủ sẽ tự tắt sau 3 ngày. Tạo xong bấm *Run*, rồi mở lại `/health` để kiểm tra. Nhật ký nằm ở
`update_server\logs\server.log`: máy nào tải gì, lúc nào.

### 4.4 Điền cấu hình trên máy phát hành

`server` trong `data\update_information.json`:

```json
"server": "http://192.168.1.50:3838"
```

`release_root` trong `update_app\publish_settings.json` phải là chính thư mục `root` của máy chủ:

| Máy phát hành | `release_root` |
|---|---|
| Cũng là máy chủ | `"D:/update_server/releases"` |
| Là máy khác | Chia sẻ thư mục đó **chỉ cho tài khoản phát hành** (như mục 3, bước 1), rồi điền `"//MAYCHU/update_releases"` |

Sau đó đóng gói công cụ (mục 2.4) và phát hành (mục 5).

---

## 5. Mỗi lần ra phiên bản mới

1. **Build phần mềm chính** ra thư mục `output` bằng auto-py-to-exe với `assets\pyinstaller\exe_config.json`. Lần đầu trên một
   máy, sửa các đường dẫn `D:/Project/Window_App_Template/...` trong tệp đó cho đúng thư mục dự án.
2. **Nhấp đúp `update_app\run_publish.py`**, nhập ghi chú, gõ `y`, nhập mật khẩu khóa. Số phiên bản tự tăng.
   Muốn gõ lệnh:

   ```powershell
   python run_publish.py --version 1.2.0 --notes "Sửa lỗi đăng nhập"
   python run_publish.py --force-restart        # bản vá khẩn: phần mềm đang mở tự khởi động lại sau 2 phút
   ```

3. **Kiểm tra** nơi phát hành có bản mới: mở `\\MAYCHU\releases\DucQuan\latest.json` (cách A) hoặc trang chủ của máy chủ (cách B).

Người dùng không phải làm gì. Máy đang mở phần mềm tải ngầm trong vòng khoảng 4 giờ, và cài khi người dùng **đóng hẳn** phần
mềm (chuột phải biểu tượng ở khay → *Đóng chương trình*; nút X chỉ thu nhỏ). Lần mở sau là bản mới.

## 6. Cài cho máy mới

- **Cách A:** mở `\\MAYCHU\releases\DucQuan`, nhấp đúp `DucQuan-Setup.exe`.
- **Cách B:** mở `http://192.168.1.50:3838`, bấm *Tải trình cài đặt*, rồi chạy tệp vừa tải.

Không cần quyền admin. Phần mềm được cài vào `%LOCALAPPDATA%\Programs\DucQuan` và có biểu tượng ở Desktop, Start Menu.
Windows có thể hiện "Windows protected your PC" vì exe chưa có chứng chỉ ký mã: bấm *More info* → *Run anyway*.

Lần cài đầu là lúc duy nhất máy chưa có khóa để tự kiểm tra, nên chỉ đưa Setup.exe cho người dùng từ nơi phát hành mà họ không
ghi được. Cách B dùng HTTP không mã hóa, vì vậy chỉ dùng trong mạng nội bộ.

**Thử trọn vòng trên một máy trước khi cho mọi người dùng:** cài bằng Setup.exe → phát hành thêm một bản → mở phần mềm, chờ
khoảng 5 phút → đóng hẳn → mở lại và xem số phiên bản.

## 7. Đổi nơi phát hành (kể cả chuyển A ↔ B)

1. Sửa `server` thành địa chỉ mới, chạy `python build_exe.py setup`.
2. Phát hành một bản **vào nơi cũ** (chưa đổi `release_root`). Các máy đang đọc nơi cũ nhận bản này rồi tự chuyển sang nơi mới.
3. Ngay sau đó chép nguyên thư mục `DucQuan` từ nơi cũ sang nơi mới, và đổi `release_root` sang nơi mới.
4. Giữ nơi cũ cho tới khi mọi máy đã cập nhật.

## 8. Xử lý lỗi

| Hiện tượng | Cách xử lý |
|---|---|
| `Chưa có môi trường ảo .venv_update` | Làm mục 2.1 |
| `Không thấy khóa ký ...` | Chép thư mục `keys` từ máy phát hành cũ, hoặc tạo khóa (mục 1) |
| `CẢNH BÁO: khóa đang ký khác 'public_key'...` | Đang dùng khóa khác khóa các máy đã cài: đọc mục 1.4 trước khi phát hành tiếp |
| `...-Setup.exe được đóng gói với cấu hình cũ` | `python build_exe.py setup` rồi phát hành lại |
| `Đã có gói ...zip` | Lần phát hành trước dừng giữa chừng: xóa đúng tệp zip đó rồi chạy lại |
| `Không mở được 0.0.0.0:3838` | Cổng đang bị chương trình khác dùng: tắt nó hoặc đổi `port` (đổi cả `server`) |
| Mở `/health` được trên máy chủ, máy khác thì không | Tường lửa (mục 4.2, bước 3), hoặc `host` đang là `127.0.0.1` |
| Trình cài đặt báo `đang chạy` | Đóng hẳn phần mềm ở khay hệ thống rồi chạy lại |
| `Chữ ký bản kê khai KHÔNG hợp lệ` | `latest.json` bị sửa tay, hoặc ký bằng khóa khác: phát hành lại bằng đúng khóa |
| Máy người dùng không cập nhật | Xem `%LOCALAPPDATA%\Programs\DucQuan\.updates\logs\updater.log` |

Bản mới bị lỗi: phát hành lại mã cũ với số phiên bản **cao hơn**. Chi tiết từng tùy chọn của lệnh phát hành ở
[HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md](HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md); cơ chế bên trong và thu hồi bản lỗi ở
[HUONG_DAN_CAP_NHAT_PHAN_MEM.md](HUONG_DAN_CAP_NHAT_PHAN_MEM.md).
