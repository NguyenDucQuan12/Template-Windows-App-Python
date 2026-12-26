# Hướng dẫn khóa bí mật: để người dùng dùng được dịch vụ mà không cần biết mật khẩu

Tài liệu này trả lời ba câu hỏi:

1. Làm sao để phần mềm tự kết nối SQL Server, tự gửi email (Gmail), tự gọi một dịch vụ khác, trong khi **người
   dùng cuối không biết và không phải nhập mật khẩu nào**?
2. Mỗi cách an toàn tới đâu, nên chọn cách nào?
3. Sau này có thêm một dịch vụ mới (API key, token, mật khẩu khác) thì **thêm một khóa bí mật mới** thế nào?

Mục lục

- [1. Điều cần hiểu trước: giấu trên máy người dùng không bao giờ là tuyệt đối](#1-điều-cần-hiểu-trước-giấu-trên-máy-người-dùng-không-bao-giờ-là-tuyệt-đối)
- [2. Bức tranh chung: bốn nguồn cấp khóa](#2-bức-tranh-chung-bốn-nguồn-cấp-khóa)
- [3. Chọn cách nào](#3-chọn-cách-nào)
- [4. Mật khẩu SQL Server](#4-mật-khẩu-sql-server)
- [5. Mật khẩu Gmail (gửi email)](#5-mật-khẩu-gmail-gửi-email)
- [6. Các khóa có sẵn khác: OTP và máy chủ thông báo](#6-các-khóa-có-sẵn-khác-otp-và-máy-chủ-thông-báo)
- [7. Thêm một khóa bí mật mới (từng bước, có ví dụ)](#7-thêm-một-khóa-bí-mật-mới-từng-bước-có-ví-dụ)
- [8. Cấp khóa cho từng máy thay vì nhúng vào exe](#8-cấp-khóa-cho-từng-máy-thay-vì-nhúng-vào-exe)
- [9. Kiểm tra, đổi khóa, thu hồi](#9-kiểm-tra-đổi-khóa-thu-hồi)
- [10. Xử lý sự cố](#10-xử-lý-sự-cố)
- [11. Tra nhanh](#11-tra-nhanh)

---

## 1. Điều cần hiểu trước: giấu trên máy người dùng không bao giờ là tuyệt đối

Phần mềm chạy trên máy người dùng phải **tự lấy được** mật khẩu thì mới dùng được dịch vụ. Cái gì phần mềm lấy
được thì một người có đủ quyền và đủ công sức trên chính máy đó cũng lấy được. Không có kỹ thuật nào trên máy
khách thay đổi được điều này. Việc ta làm được là:

| Mục tiêu | Đạt được bằng |
|---|---|
| Người dùng thường không thấy, không cần biết mật khẩu | Mọi cách trong tài liệu này |
| Mật khẩu không nằm trong git, không lộ khi gửi mã nguồn cho người khác | Tệp sinh ra nằm trong `.gitignore`; công cụ không ghi giá trị vào mã |
| Chép tệp cấu hình sang máy khác thì vô dụng | Kho của máy / của người dùng (mã hóa bằng Windows DPAPI) |
| Lộ thì thiệt hại nhỏ | **Tài khoản quyền tối thiểu** + đổi khóa được nhanh |
| Không có mật khẩu nào để lộ | Windows Authentication, relay SMTP nội bộ, hoặc đưa việc cần mật khẩu về máy chủ |

Vì vậy quy tắc số một của cả tài liệu:

> **Chỉ đưa xuống máy người dùng những khóa có quyền tối thiểu.** Tài khoản SQL chỉ được chạy thủ tục và đọc/ghi
> đúng mấy bảng mà phần mềm cần (không bao giờ là `sa` hay `db_owner`). Hộp thư chỉ để gửi. Tài khoản dịch vụ
> riêng cho phần mềm. Khi nghi bị lộ thì đổi khóa ở nơi cấp rồi phát hành bản mới.

Việc nào cần quyền lớn (quản trị CSDL, gửi thư thay mặt cả công ty, gọi API tính tiền) thì nên đặt ở **máy chủ**:
phần mềm gọi máy chủ bằng tài khoản người dùng đã đăng nhập, máy chủ mới là nơi giữ khóa thật. Dự án
`Notification_Server` và máy chủ Chatbot của bạn đang làm đúng kiểu này.

---

## 2. Bức tranh chung: bốn nguồn cấp khóa

Trong mã, mọi nơi cần một khóa chỉ gọi **một hàm**:

```python
from services.secret_store import get_secret

password = get_secret("PASSWORD_EMAIL_SENDER")   # không có ở nguồn nào -> trả ""
```

`get_secret()` ([src/services/secret_store.py](../src/services/secret_store.py)) tìm lần lượt ở bốn nguồn, gặp
nguồn đầu tiên có giá trị thì dừng:

```mermaid
flowchart TD
    A["get_secret('TEN_KHOA')"] --> B{"1. Biến môi trường<br/>hoặc tệp .env?"}
    B -- có --> R["Trả giá trị"]
    B -- không --> C{"2. Kho của NGƯỜI DÙNG<br/>%APPDATA%\...\data\secrets.json"}
    C -- có --> R
    C -- không --> D{"3. Kho của MÁY<br/>%PROGRAMDATA%\...\secrets.json"}
    D -- có --> R
    D -- không --> E{"4. Khóa NHÚNG trong exe<br/>core/_embedded_secrets.py"}
    E -- có --> R
    E -- không --> F["Trả '' (giá trị mặc định)"]
```

| # | Nguồn | Nằm ở đâu | Bảo vệ bằng | Ai tạo | Dùng khi |
|---|---|---|---|---|---|
| 1 | Biến môi trường / `.env` | Cạnh mã nguồn hoặc cạnh exe | Không (hoặc `dpapi:...` cho từng giá trị) | Lập trình viên | Lúc phát triển; máy chủ chạy dịch vụ |
| 2 | Kho của người dùng | `%APPDATA%\<app>\data\secrets.json` | DPAPI theo **tài khoản Windows** | Phần mềm, khi người dùng tự nhập khóa của riêng họ | Mỗi người một khóa riêng (token cá nhân) |
| 3 | Kho của máy | `%PROGRAMDATA%\<app>\secrets.json` | DPAPI theo **máy** + chỉ quản trị viên ghi được | Quản trị viên, một lệnh trên mỗi máy | Không muốn khóa nằm trong exe |
| 4 | Nhúng trong exe | `src/core/_embedded_secrets.py` (đóng gói vào exe) | Làm rối (mã hóa bằng khóa nằm ngay trong exe) | Lập trình viên, trước khi đóng gói | Người dùng tải exe về là dùng, không ai phải làm gì |

Thứ tự ưu tiên có chủ ý: nguồn **cụ thể hơn thắng** nguồn chung. Nhờ vậy một máy có thể dùng khóa riêng (nguồn
3) mà không phải đóng gói exe khác, và lập trình viên thử nghiệm bằng `.env` (nguồn 1) mà không đụng tới khóa đã
nhúng.

`<app>` là `APP_FOLDER_DATA` trong [src/utils/constants.py](../src/utils/constants.py) (mẫu: `DucQuan`).

**DPAPI là gì.** Dịch vụ mã hóa có sẵn của Windows. Dữ liệu mã hóa theo *tài khoản* chỉ giải mã được khi đăng
nhập đúng tài khoản Windows đó trên đúng máy đó; mã hóa theo *máy* thì mọi tài khoản trên máy đó giải mã được,
chép sang máy khác thì không. Phần mềm không phải giữ khóa giải mã nào.

### Cấu hình kết nối CSDL là trường hợp riêng

Kết nối SQL Server gồm nhiều thông số đi cùng nhau (máy chủ, tên CSDL, kiểu đăng nhập, tài khoản, mật khẩu, thời
gian chờ) và phải có **trước** khi mọi thứ khác chạy, nên nó có bộ đọc riêng
([src/services/db_config.py](../src/services/db_config.py)) với các nguồn tương ứng:

| Nguồn | Tệp | Công cụ tạo |
|---|---|---|
| `.env` | `DB_SERVER`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`... | Sửa tay (xem `.env.example`) |
| Của người dùng | `%APPDATA%\<app>\data\database.json` | Hộp thoại "Cấu hình kết nối cơ sở dữ liệu" trong phần mềm |
| Của máy | `%PROGRAMDATA%\<app>\database.json` | `<exe> --provision-db <tệp nguồn> [--lock]` |
| Nhúng trong exe | `src/core/_embedded_db.py` | [tools/embed_db_config.py](../tools/embed_db_config.py) |

Ý tưởng và mức an toàn của từng nguồn giống hệt bảng bốn nguồn ở trên.

---

## 3. Chọn cách nào

```mermaid
flowchart TD
    S["Phần mềm cần một mật khẩu / khóa"] --> Q1{"Có cách nào KHÔNG cần<br/>mật khẩu không?"}
    Q1 -- "SQL: máy thuộc domain" --> W["Windows Authentication<br/>(không có mật khẩu nào)"]
    Q1 -- "Email: có máy chủ thư nội bộ" --> RL["Relay SMTP nội bộ<br/>hoặc SQL Server Database Mail"]
    Q1 -- không --> Q2{"Chấp nhận khóa (đã làm rối)<br/>nằm trong exe?"}
    Q2 -- "có: muốn tải exe về là dùng" --> EM["Nhúng vào exe<br/>tools/embed_secrets.py<br/>tools/embed_db_config.py"]
    Q2 -- "không: IT cài từng máy được" --> MC["Cấp cho từng máy<br/>exe --provision-secrets<br/>exe --provision-db"]
    Q2 -- "khóa quá quan trọng" --> SV["Đưa việc đó về máy chủ<br/>(phần mềm gọi API)"]
```

| Cách | Người dùng phải làm gì | IT phải làm gì | Khóa nằm ở đâu | Lộ khi |
|---|---|---|---|---|
| Không cần mật khẩu (Windows auth, relay) | Không | Cấp quyền cho nhóm AD / cấu hình relay | Không ở đâu cả | Không có gì để lộ |
| Nhúng vào exe | Không | Không | Trong exe (làm rối) | Có người dịch ngược exe |
| Cấp cho từng máy | Không | Chạy một lệnh quyền quản trị trên mỗi máy | `%PROGRAMDATA%` (DPAPI máy) | Có chương trình/người có quyền chạy mã trên máy đó |
| Người dùng tự nhập | Nhập một lần | Không | `%APPDATA%` (DPAPI người dùng) | Tài khoản Windows đó bị chiếm |
| Đưa về máy chủ | Không | Vận hành máy chủ | Chỉ trên máy chủ | Máy chủ bị xâm nhập |

Gợi ý nhanh cho bối cảnh nội bộ công ty:

- **SQL Server**: máy thuộc domain → Windows Authentication. Không thuộc domain → tài khoản SQL quyền tối thiểu,
  nhúng vào exe (tiện nhất) hoặc cấp cho từng máy (kín hơn).
- **Email**: ưu tiên relay nội bộ hoặc Database Mail (xem [HUONG_DAN_GUI_EMAIL.md](HUONG_DAN_GUI_EMAIL.md)). Buộc
  phải dùng Gmail → hộp thư riêng chỉ để gửi + Mật khẩu ứng dụng, nhúng vào exe.

---

## 4. Mật khẩu SQL Server

### 4.1. Chuẩn bị tài khoản SQL quyền tối thiểu (làm một lần, bằng SSMS)

Tài khoản này sẽ nằm (ở dạng đã làm rối hoặc đã mã hóa) trên máy người dùng, nên chỉ cho nó đúng những quyền
phần mềm dùng tới: chạy thủ tục, và đọc/ghi ba bảng mà mã Python thao tác trực tiếp (tạo phiên đăng nhập, mã OTP,
đổi quyền — xem [HUONG_DAN_CO_SO_DU_LIEU.md, mục 5.3 và 7.3](HUONG_DAN_CO_SO_DU_LIEU.md#73-quyền-hẹp-hơn-mặc-định)):

```sql
-- Chạy bằng tài khoản quản trị. Đổi tên CSDL, tên đăng nhập và mật khẩu cho phù hợp.
USE [master];
CREATE LOGIN [app_ducquan] WITH PASSWORD = N'<mật khẩu dài, ngẫu nhiên>', CHECK_POLICY = ON;

USE [DucQuanApp];
CREATE USER [app_ducquan] FOR LOGIN [app_ducquan];
GRANT EXECUTE ON SCHEMA::dbo TO [app_ducquan];                                   -- chạy các thủ tục
GRANT SELECT, UPDATE ON dbo.Users TO [app_ducquan];                              -- khóa dòng tài khoản, đổi quyền
GRANT SELECT, INSERT, UPDATE, DELETE ON dbo.AuthSessions TO [app_ducquan];       -- phiên đăng nhập
GRANT SELECT, INSERT, UPDATE, DELETE ON dbo.UserOTP TO [app_ducquan];            -- mã OTP quên mật khẩu
-- Hai bảng tùy chọn: chỉ cấp nếu CSDL đã chạy script 07_ / 08_
GRANT SELECT, INSERT, UPDATE ON dbo.AuthSessionActivity TO [app_ducquan];        -- biết phiên nào đang mở phần mềm
GRANT SELECT, INSERT, UPDATE, DELETE ON dbo.UserNotifications TO [app_ducquan];  -- lưu thông báo của chuông
```

Chỉ cấp `EXECUTE` là **chưa đủ**: đăng nhập vẫn qua được bước kiểm tra mật khẩu nhưng không tạo được phiên, không
gửi được mã OTP và không đổi được quyền. Script có sẵn của mẫu,
[docs/database/30_create_login_and_user.sql](database/30_create_login_and_user.sql), cấp rộng hơn (đọc/ghi mọi bảng
qua `db_datareader` + `db_datawriter`) cho dễ bắt đầu; khi triển khai thật hãy thu hẹp lại như trên và thử trên CSDL
thử nghiệm trước. Nghiệp vụ mới của bạn nên đi hết qua thủ tục để không phải cấp thêm quyền trên bảng.
Không dùng `sa`, không cho `db_owner`.

### 4.2. Cách A — Windows Authentication (không có mật khẩu)

Dùng được khi máy người dùng và máy chủ SQL cùng domain. Cấp quyền cho một **nhóm AD** thay vì từng người:

```sql
USE [master];     CREATE LOGIN [CONGTY\NhomDungPhanMem] FROM WINDOWS;
USE [DucQuanApp]; CREATE USER  [CONGTY\NhomDungPhanMem] FOR LOGIN [CONGTY\NhomDungPhanMem];
GRANT EXECUTE ON SCHEMA::dbo TO [CONGTY\NhomDungPhanMem];
-- cùng ba dòng GRANT trên bảng Users, AuthSessions, UserOTP như ở mục 4.1, thay tên bằng [CONGTY\NhomDungPhanMem]
```

Rồi nhúng cấu hình **không có mật khẩu** vào exe: mở [tools/embed_db_config.py](../tools/embed_db_config.py), sửa
khối thông số và chạy tệp:

```python
ACTION = "create"
SERVER = "MAYCHU\\SQLEXPRESS"     # mỗi dấu "\" viết thành "\\"
DATABASE = "DucQuanApp"
AUTH_MODE = "windows"             # không hỏi mật khẩu, không có mật khẩu nào trong exe
LOCKED = True
```

### 4.3. Cách B — Nhúng tài khoản SQL vào exe (người dùng tải exe về là dùng)

1. Mở [tools/embed_db_config.py](../tools/embed_db_config.py), sửa khối `THÔNG SỐ` ở đầu tệp:

   ```python
   ACTION = "create"
   SERVER = "192.168.1.10,1433"
   DATABASE = "DucQuanApp"
   AUTH_MODE = "sql"
   USERNAME = "app_ducquan"          # tài khoản quyền tối thiểu ở mục 4.1
   LOCKED = True                     # True: người dùng không tự đổi được kết nối
   ```

   Mật khẩu **không** viết vào tệp. Tệp này đưa lên git được.

2. Chạy tệp: nhấp đúp, bấm nút Run trong VS Code, hoặc `python tools\embed_db_config.py`. Công cụ tự chuyển sang
   Python của `.venv_source`, hỏi mật khẩu (không hiện khi gõ), kiểm tra thông số giống hệt lúc phần mềm khởi
   động, rồi ghi `src/core/_embedded_db.py` (đã nằm trong `.gitignore`).

3. Đóng gói exe như bình thường. PyInstaller tự đưa tệp đó vào exe.

4. Phát hành. Người dùng mở phần mềm là tới thẳng màn hình đăng nhập, không có hộp thoại cấu hình nào.

Xem lại cấu hình đang nhúng (mật khẩu được che): đặt `ACTION = "show"` rồi chạy. Gỡ bỏ: `ACTION = "remove"`.

`LOCKED = True` nghĩa là phần mềm bỏ qua cấu hình người dùng tự nhập và các biến `DB_*` trong `.env`, đồng thời
ẩn liên kết "⚙ Cấu hình kết nối CSDL" ở màn hình đăng nhập. Trên **máy lập trình**, tệp nhúng có `LOCKED = True`
cũng khóa luôn `.env` của bạn: muốn thử với CSDL khác thì đặt `ACTION = "remove"`, hoặc tạo với `LOCKED = False`.

### 4.4. Cách C — Cấp cho từng máy (mật khẩu không nằm trong exe)

Xem [mục 8](#8-cấp-khóa-cho-từng-máy-thay-vì-nhúng-vào-exe): lệnh `<exe> --provision-db`.

---

## 5. Mật khẩu Gmail (gửi email)

Phần mềm gửi thư (mã OTP quên mật khẩu, kích hoạt tài khoản, báo cáo) qua
[src/services/email_service.py](../src/services/email_service.py). Ba thông tin cần có:

| Tên khóa | Ý nghĩa | Ví dụ |
|---|---|---|
| `EMAIL_SERVICES` | Nhà cung cấp | `gmail` (hoặc `outlook`, `internal`) |
| `EMAIL_SENDER` | Hộp thư gửi | `no-reply.congty@gmail.com` |
| `PASSWORD_EMAIL_SENDER` | Mật khẩu của hộp thư gửi | Gmail: **Mật khẩu ứng dụng** 16 ký tự |

### 5.1. Chuẩn bị hộp thư

1. Tạo một hộp thư Gmail **riêng chỉ để gửi**. Không dùng hộp thư của người thật.
2. Bật *Xác minh 2 bước* cho hộp thư đó.
3. Vào <https://myaccount.google.com/apppasswords>, tạo một **Mật khẩu ứng dụng**. Đây là chuỗi 16 ký tự chỉ
   dùng cho SMTP, thu hồi được bất cứ lúc nào mà không ảnh hưởng mật khẩu đăng nhập.

### 5.2. Lúc phát triển: để trong `.env`

```ini
EMAIL_SERVICES=gmail
EMAIL_SENDER=no-reply.congty@gmail.com
PASSWORD_EMAIL_SENDER=abcd efgh ijkl mnop
```

`.env` nằm trong `.gitignore`. Muốn kín hơn trên máy lập trình, thay giá trị bằng dạng đã mã hóa `dpapi:...`
(tạo bằng `python -m utils.secret_box`, chạy trong thư mục `src`).

### 5.3. Khi phát hành: nhúng vào exe

Bản exe phát cho người dùng không có `.env`. Để nó vẫn gửi được thư:

1. Mở [tools/embed_secrets.py](../tools/embed_secrets.py). Khối thông số mặc định đã có sẵn ba tên trên:

   ```python
   ACTION = "create"
   SECRET_NAMES = [
       "EMAIL_SERVICES",
       "EMAIL_SENDER",
       "PASSWORD_EMAIL_SENDER",
       "OTP_HMAC_KEY",
   ]
   USE_ENV_VALUES = True    # khóa nào đã có trong .env thì dùng luôn, chỉ hỏi những khóa còn thiếu
   ```

2. Chạy tệp. Công cụ in ra khóa nào lấy từ `.env`, hỏi những khóa còn thiếu (mật khẩu không hiện khi gõ), rồi
   ghi `src/core/_embedded_secrets.py`:

   ```text
   Nhập giá trị cho từng khóa:
     EMAIL_SERVICES: lấy từ biến môi trường / .env (5 ký tự)
     EMAIL_SENDER: lấy từ biến môi trường / .env (25 ký tự)
     PASSWORD_EMAIL_SENDER: lấy từ biến môi trường / .env (19 ký tự)
     OTP_HMAC_KEY: để trống -> bỏ qua (khóa không bắt buộc)

   Đã tạo ...\src\core\_embedded_secrets.py (đã mã hóa, nằm trong .gitignore).
   Các khóa đã nhúng: EMAIL_SENDER, EMAIL_SERVICES, PASSWORD_EMAIL_SENDER
   ```

3. Đóng gói exe, phát hành. Không phải sửa dòng mã nào: `email_service.py` tự đọc ba tên này từ kho khóa.

Thứ tự ưu tiên riêng của cấu hình email (nguồn trên thắng nguồn dưới):

1. Biến môi trường / `.env`
2. Tệp của máy `%APPDATA%\<app>\data\email.json` (máy nào cần hộp thư riêng thì đặt ở đây)
3. **Kho khóa bí mật** (kho người dùng → kho máy → nhúng trong exe)
4. Tệp mặc định đi kèm `data/email.json` (chỉ để thông tin không bí mật)

### 5.4. Hai cách không có mật khẩu trên máy người dùng

Trước khi nhúng mật khẩu Gmail, hãy cân nhắc hai cách trong [HUONG_DAN_GUI_EMAIL.md](HUONG_DAN_GUI_EMAIL.md):
**relay SMTP nội bộ** (máy chủ thư của công ty nhận thư từ mạng nội bộ, không cần mật khẩu) và **SQL Server
Database Mail** (phần mềm gọi một thủ tục, SQL Server gửi thư; mật khẩu hộp thư chỉ nằm trên máy chủ SQL).

---

## 6. Các khóa có sẵn khác: OTP và máy chủ thông báo

### `OTP_HMAC_KEY` — khóa băm mã OTP

Mã OTP không được lưu nguyên dạng trong CSDL mà lưu **mã băm có khóa** (HMAC). Khóa đó là `OTP_HMAC_KEY`.

- Phải **giống nhau trên mọi máy** dùng chung một CSDL (khác nhau thì OTP phát ở máy này không kiểm tra được ở máy
  kia). Nhúng vào exe là cách tự nhiên để mọi máy có cùng khóa.
- Chưa cấp ở đâu thì phần mềm dùng một khóa mặc định viết sẵn trong mã (ai đọc mã cũng biết) và ghi **một cảnh
  báo** vào log. Phần mềm vẫn chạy, nhưng lớp bảo vệ này coi như không có.
- Tạo một khóa ngẫu nhiên: `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Đưa vào `.env` rồi
  chạy `tools/embed_secrets.py`.
- Đổi khóa chỉ làm các mã OTP đang chờ (tối đa 15 phút) hết hiệu lực.

### `NOTIFICATION_*` — tài khoản dịch vụ của máy chủ thông báo

Chuông thông báo trên thanh trên cùng lấy thông báo từ dự án Notification Server bằng một tài khoản dịch vụ
(xem [HUONG_DAN_THONG_BAO.md](HUONG_DAN_THONG_BAO.md)):

| Tên khóa | Ý nghĩa |
|---|---|
| `NOTIFICATION_API_URL` | Địa chỉ API, ví dụ `http://192.168.1.50:8000` |
| `NOTIFICATION_WS_URL` | (tùy chọn) địa chỉ WebSocket cho thông báo tức thời |
| `NOTIFICATION_USERNAME` | Tài khoản dịch vụ |
| `NOTIFICATION_PASSWORD` | Mật khẩu của tài khoản dịch vụ |

Muốn nhúng: bỏ dấu `#` ở bốn dòng tương ứng trong `SECRET_NAMES` của `tools/embed_secrets.py` rồi chạy lại.

---

## 7. Thêm một khóa bí mật mới (từng bước, có ví dụ)

Ví dụ xuyên suốt: phần mềm cần gửi tin nhắn SMS qua cổng SMS của công ty. Cổng này cần một địa chỉ
(`SMS_API_URL`, không bí mật) và một khóa truy cập (`SMS_API_KEY`, bí mật).

```mermaid
flowchart LR
    A["1. Đặt tên<br/>SMS_API_KEY"] --> B["2. Viết mã dùng<br/>get_secret()"]
    B --> C["3. Khai báo trong<br/>.env.example"]
    C --> D["4. Thử trên máy<br/>lập trình bằng .env"]
    D --> E["5. Thêm tên vào<br/>SECRET_NAMES"]
    E --> F["6. Chạy<br/>tools/embed_secrets.py"]
    F --> G["7. Đóng gói,<br/>kiểm tra, phát hành"]
```

### Bước 1 — Đặt tên

Tên khóa chỉ gồm **chữ IN HOA, chữ số và gạch dưới**, bắt đầu bằng chữ (giống tên biến trong `.env`):
`SMS_API_KEY`, `SMS_API_URL`. Tên sai dạng bị `get_secret()` từ chối ngay (`SecretStoreError`), để lỗi gõ nhầm
lộ ra lúc phát triển chứ không phải trên máy người dùng.

Nên đặt tiền tố theo dịch vụ (`SMS_...`, `EMAIL_...`, `NOTIFICATION_...`) để nhìn tên là biết khóa của ai.

### Bước 2 — Viết mã dùng khóa

Tạo dịch vụ mới, ví dụ `src/services/sms_service.py`. Lấy khóa **ngay lúc cần dùng**, không lưu vào biến toàn
cục, không ghi vào log:

```python
"""Gửi tin nhắn SMS qua cổng SMS của công ty."""
import logging

import requests

from services.secret_store import get_secret

logger = logging.getLogger(__name__)


class SmsNotConfiguredError(RuntimeError):
    """Máy này chưa được cấp địa chỉ hoặc khóa của cổng SMS."""


def send_sms(phone: str, text: str, *, timeout: float = 10.0) -> None:
    """Gửi một tin nhắn. Gọi trong luồng nền (self.run_async), không gọi trên luồng giao diện."""
    url = get_secret("SMS_API_URL")
    key = get_secret("SMS_API_KEY")
    if not url or not key:
        raise SmsNotConfiguredError("Chưa cấu hình cổng SMS (thiếu SMS_API_URL hoặc SMS_API_KEY).")

    response = requests.post(
        f"{url.rstrip('/')}/send",
        json={"to": phone, "text": text},
        headers={"Authorization": f"Bearer {key}"},
        timeout=timeout,
    )
    response.raise_for_status()
    logger.info("Đã gửi SMS tới số có đuôi %s", phone[-3:])     # không ghi cả số, không ghi khóa
```

Gọi từ một trang giao diện (theo quy ước của mẫu, việc gọi mạng chạy ở luồng nền):

```python
self.run_async(send_sms, phone, "Mã xác nhận của bạn là 123456",
               on_success=lambda _result: self.show_info("SMS", "Đã gửi tin nhắn."),
               on_error=lambda error: self.show_error("SMS", str(error)),
               loading=True)
```

Ba điều cần giữ:

- **Không** viết giá trị khóa vào mã, vào `constants.py`, vào tệp trong thư mục `data/`.
- **Không** đưa khóa vào thông báo lỗi, log, hay tên tệp. `str(error)` của `requests` không chứa header, nhưng
  nếu khóa nằm trên URL (`?key=...`) thì có: hãy đặt khóa ở header.
- Thiếu khóa thì báo lỗi rõ ràng (như `SmsNotConfiguredError` ở trên), đừng để phần mềm chạy tiếp với khóa rỗng.

### Bước 3 — Khai báo trong `.env.example`

`.env.example` là danh mục mọi biến mà phần mềm đọc. Thêm một nhóm mới (chỉ tên và giải thích, không có giá trị
thật):

```ini
# --- Cổng SMS (services/sms_service.py) ---
# Địa chỉ cổng SMS của công ty
SMS_API_URL=
# Khóa truy cập cổng SMS. Bản exe phát hành: nhúng bằng tools/embed_secrets.py
SMS_API_KEY=
```

### Bước 4 — Thử trên máy lập trình

Thêm giá trị thật vào tệp `.env` (không phải `.env.example`) rồi chạy `python src/main.py`. `get_secret()` đọc
`.env` trước mọi nguồn khác, nên lúc phát triển không cần chạy công cụ nào.

### Bước 5 — Thêm tên vào `SECRET_NAMES`

Mở [tools/embed_secrets.py](../tools/embed_secrets.py), thêm hai tên vào cuối danh sách:

```python
SECRET_NAMES = [
    "EMAIL_SERVICES",
    "EMAIL_SENDER",
    "PASSWORD_EMAIL_SENDER",
    "OTP_HMAC_KEY",
    # --- Khóa của bạn ---
    "SMS_API_URL",
    "SMS_API_KEY",
]
```

Tùy nhu cầu, sửa thêm hai danh sách bên dưới:

```python
# Khóa không bắt buộc: bỏ trống khi được hỏi thì bỏ qua thay vì dừng lại
OPTIONAL_NAMES = ["OTP_HMAC_KEY"]

# Khóa KHÔNG nhạy cảm: khi hỏi, giá trị hiện ra lúc gõ cho dễ kiểm tra
VISIBLE_NAMES = [..., "SMS_API_URL"]
```

`SECRET_NAMES` phải là **toàn bộ** danh sách: mỗi lần chạy, tệp nhúng được tạo lại từ đầu. Bỏ một tên khỏi danh
sách rồi chạy lại là khóa đó biến mất khỏi bản exe kế tiếp (công cụ in dòng "Không còn trong tệp nhúng so với
lần trước: ..." để bạn kiểm tra).

### Bước 6 — Chạy công cụ

Nhấp đúp `tools\embed_secrets.py` (hoặc nút Run). Khóa nào đã có trong `.env` được dùng luôn, khóa còn thiếu thì
công cụ hỏi. Kết quả là tệp `src/core/_embedded_secrets.py`, nằm trong `.gitignore`.

Giá trị phát hành khác giá trị đang thử trong `.env` (ví dụ `.env` trỏ tới cổng SMS thử nghiệm)? Đặt
`USE_ENV_VALUES = False` để công cụ hỏi từng khóa.

### Bước 7 — Đóng gói, kiểm tra, phát hành

1. Đóng gói exe như bình thường.
2. Kiểm tra bản dựng: chạy [update_app/run_audit.py](../update_app/run_audit.py). Thấy dòng cảnh báo sau là
   **đúng** (nó nhắc rằng exe đang mang khóa đã làm rối):

   ```text
   CẢNH BÁO: DucQuan.exe nhúng khóa bí mật của ứng dụng (mật khẩu email, tài khoản dịch vụ...) (core._embedded_secrets): ...
   ```

3. Chép exe sang một máy **không có** `.env`, mở phần mềm, thử chức năng gửi SMS.
4. Phát hành bằng [update_app/run_publish.py](../update_app/run_publish.py) (xem
   [HUONG_DAN_MAY_CHU_CAP_NHAT.md](HUONG_DAN_MAY_CHU_CAP_NHAT.md)).

### Viết test cho mã dùng khóa

Test không được phụ thuộc vào khóa thật trên máy lập trình (máy bạn có `.env`, máy khác thì không). Thay
`get_secret` bằng giá trị giả ngay tại mô-đun dùng nó:

```python
from unittest import mock

from services import sms_service


def test_thieu_khoa_thi_bao_loi_ro_rang(self):
    with mock.patch.object(sms_service, "get_secret", return_value=""):
        with self.assertRaises(sms_service.SmsNotConfiguredError):
            sms_service.send_sms("0900000000", "thử")


def test_gui_dung_dia_chi_va_khoa(self):
    values = {"SMS_API_URL": "http://sms.test/", "SMS_API_KEY": "khoa-thu"}
    with mock.patch.object(sms_service, "get_secret", side_effect=values.get), \
         mock.patch.object(sms_service.requests, "post") as post:
        sms_service.send_sms("0900000000", "thử")
    self.assertEqual(post.call_args.args[0], "http://sms.test/send")
    self.assertEqual(post.call_args.kwargs["headers"], {"Authorization": "Bearer khoa-thu"})
```

### Khi khóa là của riêng từng người dùng

Nếu mỗi người có khóa riêng (token cá nhân của một dịch vụ), đừng nhúng. Cho người dùng nhập một lần trong phần
mềm rồi lưu vào kho của người dùng (mã hóa DPAPI theo tài khoản Windows của họ):

```python
from services.secret_store import delete_user_secret, set_user_secret

set_user_secret("SMS_API_KEY", gia_tri_nguoi_dung_vua_nhap)    # lưu, đã mã hóa
delete_user_secret("SMS_API_KEY")                               # xóa khi người dùng đăng xuất dịch vụ
```

`get_secret("SMS_API_KEY")` tự ưu tiên giá trị này hơn kho của máy và khóa nhúng.

---

## 8. Cấp khóa cho từng máy thay vì nhúng vào exe

Dùng khi bạn không muốn khóa nằm trong exe. Quản trị viên chạy **một lệnh trên mỗi máy** bằng chính tệp exe.
Đây là chỗ duy nhất phải dùng tham số dòng lệnh, vì trên máy người dùng không có mã nguồn để sửa thông số.

### 8.1. Khóa bí mật: `--provision-secrets`

1. Trên máy quản trị, tạo tệp nguồn `secrets_provision.json` (tên này đã nằm trong `.gitignore`):

   ```json
   {
     "EMAIL_SERVICES": "gmail",
     "EMAIL_SENDER": "no-reply.congty@gmail.com",
     "PASSWORD_EMAIL_SENDER": "abcd efgh ijkl mnop",
     "SMS_API_KEY": "..."
   }
   ```

2. Trên máy người dùng, mở **Command Prompt (Run as administrator)**:

   ```bat
   "C:\Users\<tên>\AppData\Local\Programs\DucQuan\DucQuan.exe" --provision-secrets D:\secrets_provision.json --delete-source
   ```

   Lệnh ghi `C:\ProgramData\DucQuan\secrets.json`: mỗi giá trị được mã hóa bằng DPAPI phạm vi máy, thư mục chỉ
   cho Administrators/SYSTEM ghi, người dùng thường chỉ đọc. `--delete-source` xóa tệp nguồn sau khi ghi xong.

3. Mọi tài khoản Windows trên máy đó mở phần mềm là dùng được, không ai thấy mật khẩu.

| Lệnh | Việc làm | Cần quyền quản trị |
|---|---|---|
| `<exe> --provision-secrets <tệp> [--replace] [--delete-source]` | Thêm/ghi đè các khóa trong tệp nguồn; `--replace` thay toàn bộ kho | Có |
| `<exe> --show-machine-secrets` | Liệt kê **tên** các khóa đang có (giá trị hiện `********`) | Không |
| `<exe> --remove-machine-secrets` | Xóa kho của máy | Có |

Khi chạy từ mã nguồn (để thử): `python src\main.py --show-machine-secrets`.

### 8.2. Cấu hình CSDL: `--provision-db`

Tương tự, với tệp nguồn `db_provision.json`:

```json
{ "server": "192.168.1.10,1433", "database": "DucQuanApp", "auth_mode": "sql",
  "username": "app_ducquan", "password": "<mật khẩu>" }
```

```bat
DucQuan.exe --provision-db D:\db_provision.json --lock
DucQuan.exe --show-machine-db
DucQuan.exe --remove-machine-db
```

`--lock` có nghĩa giống `LOCKED = True` ở mục 4.3. Tệp ghi ra: `C:\ProgramData\DucQuan\database.json`.

### 8.3. Triển khai cho nhiều máy

Đặt tệp nguồn trên một thư mục chia sẻ chỉ quản trị viên đọc được, rồi chạy lệnh qua công cụ quản trị từ xa của
công ty (GPO startup script, PDQ, Intune, PsExec). Lệnh trả mã thoát `0` khi thành công, `5` khi thiếu quyền
quản trị, `1` khi có lỗi khác (in kèm một dòng `LỖI: ...`, ví dụ không khóa được quyền của thư mục), nên kịch
bản triển khai kiểm tra được kết quả.

### 8.4. Phần mềm chỉ tin tệp do quản trị viên tạo ra

Windows mặc định cho **mọi** tài khoản tạo tệp và thư mục mới trong `C:\ProgramData`. Nếu phần mềm dùng bất cứ
tệp nào nằm đúng chỗ, một người dùng thường có thể tự tạo `C:\ProgramData\DucQuan\secrets.json` **trước khi**
quản trị viên cấp khóa, ghi vào đó địa chỉ máy chủ của họ, và phần mềm của mọi người khác dùng chung máy sẽ gửi
tài khoản dịch vụ tới máy chủ đó. Để chặn việc này, phần mềm nhìn vào **chủ sở hữu** của tệp: tệp do ai tạo thì
Windows ghi tên người đó làm chủ sở hữu, và người dùng thường không tự đổi được chủ sở hữu thành Administrators.

| Việc | Cách phần mềm xử lý |
|---|---|
| Đọc `secrets.json` | Chỉ dùng khi tệp **và** thư mục chứa nó có chủ sở hữu là nhóm Administrators hoặc SYSTEM, và không phải là liên kết (junction, symlink). Không đạt thì bỏ qua cả tệp, ghi một dòng cảnh báo vào log và lấy khóa từ nguồn kế tiếp (kho nhúng). |
| Đọc `database.json` | Kiểm tra giống hệt, nhưng mặc định chỉ **cảnh báo** và vẫn dùng tệp, để không làm gián đoạn các máy đã cấp bằng bản cũ. Muốn bỏ qua hẳn như `secrets.json`: đặt `IGNORE_UNTRUSTED_MACHINE_CONFIG = True` trong [db_machine_config.py](../src/services/db_machine_config.py), **sau khi** đã chạy lại `--provision-db` bằng bản này trên mọi máy. |
| `--provision-secrets`, `--provision-db` | Thư mục `C:\ProgramData\DucQuan` đã có nhưng không do quản trị viên tạo ra: đổi tên nó thành `DucQuan.khong-tin-cay`, in một dòng `CẢNH BÁO` (kèm tên tệp `database.json`/`secrets.json` nằm trong thư mục vừa bị gạt đi, để bạn cấp lại), tạo thư mục mới, khóa quyền rồi mới ghi. Thư mục do quản trị viên tạo thì được giữ, nhưng mọi quyền từng cấp riêng trên nó bị gỡ trước khi đặt lại ba quyền chuẩn. Tệp vừa ghi được đặt chủ sở hữu là Administrators. Kho `secrets.json` đang có mà không do quản trị viên tạo ra thì không được gộp vào kho mới. |
| `--show-machine-secrets`, `--show-machine-db` | In một dòng `CẢNH BÁO` nếu tệp đang có không do quản trị viên tạo ra. |
| `--remove-machine-secrets <TÊN>` | Từ chối sửa một kho không do quản trị viên tạo ra (chỉ cho xóa cả kho), vì ghi lại tệp bằng quyền quản trị sẽ biến các khóa cài sẵn thành khóa "của quản trị viên". |

Điều cần nhớ khi triển khai:

- **Không tự tạo tay** `secrets.json` hay `database.json` trong `C:\ProgramData` bằng tài khoản thường; luôn dùng
  lệnh cấp. Cần sửa tay thì mở trình soạn thảo bằng *Run as administrator* và sửa tệp do lệnh cấp đã tạo ra.
- Thấy thư mục `DucQuan.khong-tin-cay` sau khi cấp nghĩa là có người (hoặc chương trình) đã tạo thư mục đó trước
  bạn. Hãy xem bên trong có gì rồi xóa đi. `database.json` và `secrets.json` nằm chung một thư mục, nên cả hai
  cùng bị gạt đi: lệnh in tên tệp nó thấy trong thư mục cũ, và bạn phải chạy lại lệnh cấp của loại còn lại
  (ví dụ vừa chạy `--provision-secrets` thì chạy thêm `--provision-db`).
- Kiểm tra nhanh một máy: `icacls "C:\ProgramData\DucQuan"` phải liệt kê đúng ba dòng dưới đây, không có tài
  khoản nào khác. Có thêm dòng lạ thì chạy lại lệnh cấp bằng bản này: lệnh gỡ mọi quyền từng cấp riêng trên
  thư mục rồi đặt lại đúng ba dòng.

  ```text
  C:\ProgramData\DucQuan BUILTIN\Users:(OI)(CI)(RX)
                         BUILTIN\Administrators:(OI)(CI)(F)
                         NT AUTHORITY\SYSTEM:(OI)(CI)(F)
  ```

- Máy đã cấp bằng bản cũ: chạy lại `--provision-db` (và `--provision-secrets` nếu dùng) một lần bằng bản này.
  Bản cũ dùng `icacls` kèm `/C`, nên có báo "thành công" ngay cả khi không khóa được thư mục; bản này báo lỗi
  và trả mã thoát `1` trong trường hợp đó.

> [!NOTE]
> Cách kiểm tra này chặn người dùng **thường**. Nó không chặn được người có quyền Administrator trên máy, và
> cũng không cần: người đó vốn đã toàn quyền với mọi tệp của máy.

---

## 9. Kiểm tra, đổi khóa, thu hồi

### Xem phần mềm đang lấy khóa từ đâu

Đặt `ACTION = "show"` trong `tools/embed_secrets.py` rồi chạy. Công cụ chỉ in **tên** và **nguồn**, không bao giờ
in giá trị:

```text
Tệp nhúng: ...\src\core\_embedded_secrets.py
  EMAIL_SENDER, EMAIL_SERVICES, PASSWORD_EMAIL_SENDER

Trên máy này, phần mềm đang lấy từng khóa từ đâu:
  EMAIL_SERVICES               biến môi trường / tệp .env
  EMAIL_SENDER                 biến môi trường / tệp .env
  PASSWORD_EMAIL_SENDER        biến môi trường / tệp .env
  OTP_HMAC_KEY                 CHƯA ĐƯỢC CẤP
```

Trong mã, cùng thông tin đó có ở `secret_source("TEN")` và `describe([...])`.

### Đổi khóa (định kỳ, hoặc khi nghi bị lộ)

1. **Đổi ở nơi cấp trước**: tạo Mật khẩu ứng dụng mới và thu hồi cái cũ; `ALTER LOGIN ... WITH PASSWORD`; cấp
   lại API key.
2. Cập nhật `.env` của máy lập trình.
3. Chạy lại `tools/embed_secrets.py` (và/hoặc `tools/embed_db_config.py`).
4. Đóng gói và phát hành bản mới. Cơ chế cập nhật tự động đưa khóa mới tới mọi máy.
5. Máy dùng kho của máy: chạy lại `--provision-secrets` / `--provision-db` với tệp nguồn mới.

Giữa bước 1 và lúc máy người dùng nhận bản mới, chức năng dùng khóa đó sẽ lỗi. Nếu dịch vụ cho phép hai khóa
cùng hiệu lực, hãy tạo khóa mới, phát hành, chờ các máy cập nhật xong rồi mới thu hồi khóa cũ. Cần mọi máy
cập nhật ngay thì đặt `FORCE_RESTART = True` trong `update_app/run_publish.py` cho bản đó.

### Thu hồi hẳn

- Khóa nhúng: bỏ tên khỏi `SECRET_NAMES` rồi chạy lại, hoặc `ACTION = "remove"` để xóa cả tệp nhúng. Các bản exe
  **đã phát hành trước đó vẫn chứa khóa cũ**, nên luôn phải thu hồi ở nơi cấp.
- Kho của máy: `<exe> --remove-machine-secrets`.

### Những thứ không bao giờ đưa lên git

Đã có sẵn trong `.gitignore`, và `run_checks.py` chặn nếu chúng lọt vào danh sách tệp được theo dõi:

`.env` · `src/core/_embedded_db.py` · `src/core/_embedded_secrets.py` · `secrets_provision*.json` · `secrets.json`
· `data/db_provision.json` · `update_app/keys/`

Lỡ commit một mật khẩu: coi như đã lộ. Xóa khỏi tệp là chưa đủ vì nó còn trong lịch sử git; hãy **đổi mật khẩu
đó ở nơi cấp**.

---

## 10. Xử lý sự cố

| Hiện tượng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| Exe không gửi được thư, chạy mã nguồn thì được | Máy lập trình có `.env`, exe thì không | Chạy `tools/embed_secrets.py` rồi đóng gói lại; kiểm tra bằng `ACTION = "show"` |
| Đã chạy công cụ nhưng exe vẫn thiếu khóa | Đóng gói **trước** khi chạy công cụ, hoặc phát hành nhầm bản dựng cũ | Đóng gói lại; `run_audit.py` phải in dòng cảnh báo "nhúng khóa bí mật" |
| `Khóa X chưa có giá trị...` khi chạy công cụ | Không có trong `.env` và bạn nhấn Enter khi được hỏi | Nhập giá trị, bỏ tên khỏi `SECRET_NAMES`, hoặc thêm vào `OPTIONAL_NAMES` |
| `SECRET_NAMES: Tên khóa không hợp lệ...` | Tên có chữ thường, dấu cách, dấu gạch ngang | Dùng chữ IN HOA, số, gạch dưới |
| `--provision-secrets` báo thiếu quyền (mã thoát 5) | Command Prompt không mở bằng *Run as administrator* | Mở lại bằng quyền quản trị |
| Đã có `C:\ProgramData\...\secrets.json` nhưng phần mềm không dùng; log có dòng "không do quản trị viên tạo ra ... BỎ QUA tệp này" | Tệp hoặc thư mục được tạo tay bằng tài khoản thường, không qua lệnh cấp | Chạy `--provision-secrets` bằng quyền quản trị; xem [mục 8.4](#84-phần-mềm-chỉ-tin-tệp-do-quản-trị-viên-tạo-ra) |
| Lệnh cấp in `CẢNH BÁO: ... đã đổi tên thành ....khong-tin-cay` | Thư mục trong `C:\ProgramData` đã có sẵn và không do quản trị viên tạo ra | Lệnh đã tự tạo thư mục mới; xem thư mục cũ có gì rồi xóa |
| Lệnh cấp in `LỖI: ... Không đặt được quyền truy cập ...` | `icacls` không đổi được quyền hoặc chủ sở hữu của thư mục | Đọc lời báo của `icacls` trong dòng lỗi; thường do chưa chạy bằng quyền quản trị hoặc phần mềm bảo mật chặn |
| Chép `C:\ProgramData\...\secrets.json` sang máy khác thì không dùng được | Đúng thiết kế: DPAPI phạm vi máy | Chạy `--provision-secrets` trên từng máy |
| Giá trị `dpapi:...` trong `.env` không dùng được sau khi chép `.env` sang máy khác | DPAPI theo tài khoản Windows + máy | Tạo lại giá trị trên máy mới bằng `python -m utils.secret_box` |
| Máy lập trình luôn nối vào CSDL đã nhúng dù đã sửa `.env` | Tệp `_embedded_db.py` có `LOCKED = True` | `ACTION = "remove"` trong `tools/embed_db_config.py`, hoặc tạo lại với `LOCKED = False` |
| Log có dòng "Chưa cấp OTP_HMAC_KEY..." | Chưa cấp khóa băm OTP | Xem [mục 6](#6-các-khóa-có-sẵn-khác-otp-và-máy-chủ-thông-báo) |
| Một máy cần dùng hộp thư/khóa khác với các máy còn lại | — | Cấp riêng cho máy đó bằng `--provision-secrets`: kho của máy thắng khóa nhúng |

---

## 11. Tra nhanh

### Hàm trong `services/secret_store.py`

| Hàm | Việc làm |
|---|---|
| `get_secret(name, default="")` | Giá trị của khóa theo thứ tự bốn nguồn; không có thì trả `default` |
| `has_secret(name)` | `True` nếu khóa có ở một nguồn nào đó |
| `secret_source(name)` | `"env"`, `"user"`, `"machine"`, `"embedded"` hoặc `""` |
| `describe(names)` | Danh sách `(tên, mô tả nguồn)` để in ra màn hình, không có giá trị |
| `set_user_secret(name, value)` / `delete_user_secret(name)` | Ghi / xóa một khóa trong kho của người dùng |

### Công cụ

| Việc | Chạy ở đâu | Cách làm |
|---|---|---|
| Nhúng khóa bí mật vào exe | Máy lập trình | Sửa thông số trong `tools/embed_secrets.py` rồi chạy |
| Nhúng cấu hình CSDL vào exe | Máy lập trình | Sửa thông số trong `tools/embed_db_config.py` rồi chạy |
| Mã hóa một giá trị cho `.env` (`dpapi:...`) | Máy sẽ dùng `.env` đó | `python -m utils.secret_box` trong thư mục `src` |
| Cấp khóa cho một máy | Máy người dùng, quyền quản trị | `<exe> --provision-secrets <tệp>` |
| Cấp cấu hình CSDL cho một máy | Máy người dùng, quyền quản trị | `<exe> --provision-db <tệp> [--lock]` |
| Rà bản dựng trước khi phát hành | Máy lập trình | Chạy `update_app/run_audit.py` |

### Tệp liên quan

| Tệp | Vai trò |
|---|---|
| [src/services/secret_store.py](../src/services/secret_store.py) | Kho khóa: `get_secret()` và bốn nguồn |
| [src/services/secret_cli.py](../src/services/secret_cli.py) | Lệnh `--provision-secrets` của exe |
| [src/services/db_config.py](../src/services/db_config.py) | Đọc cấu hình kết nối CSDL từ các nguồn |
| [src/services/db_embedded_config.py](../src/services/db_embedded_config.py) | Mã hóa/giải mã phần nhúng trong exe |
| [src/services/db_machine_config.py](../src/services/db_machine_config.py) | Lệnh `--provision-db` của exe |
| [src/utils/secret_box.py](../src/utils/secret_box.py) | DPAPI theo tài khoản Windows |
| [tools/embed_secrets.py](../tools/embed_secrets.py), [tools/embed_db_config.py](../tools/embed_db_config.py) | Công cụ "sửa thông số rồi chạy" |
| [giai_thich_ma_nguon/12d_khoa_bi_mat.md](giai_thich_ma_nguon/12d_khoa_bi_mat.md) | Giải thích từng dòng các tệp trên |
