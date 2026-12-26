# Hướng dẫn phiên đăng nhập: xem ai đang đăng nhập ở đâu và đăng xuất từ xa

Tài liệu dành cho quản trị viên của phần mềm và người triển khai. Đọc xong bạn làm được bốn việc:

1. Xem tài khoản nào đang đăng nhập, ở máy nào, bằng tài khoản Windows nào, từ địa chỉ IP nào.
2. Xem lịch sử đăng nhập của mọi tài khoản hoặc của một tài khoản.
3. Đăng xuất một thiết bị, hoặc mọi thiết bị của một tài khoản. Phần mềm đang mở ở máy đó quay về màn hình đăng
   nhập sau tối đa khoảng 5 giây.
4. Bật cột "đang mở phần mềm" cho CSDL đã cài từ trước (chạy một tệp SQL).

## Mục lục

1. [Khung "Phiên đăng nhập" ở trang chủ](#1-khung-phiên-đăng-nhập-ở-trang-chủ)
2. [Đăng xuất từ xa](#2-đăng-xuất-từ-xa)
3. [Điều xảy ra ở máy bị đăng xuất](#3-điều-xảy-ra-ở-máy-bị-đăng-xuất)
4. [Bật cột "đang mở phần mềm"](#4-bật-cột-đang-mở-phần-mềm)
5. [Tùy chỉnh chu kỳ](#5-tùy-chỉnh-chu-kỳ)
6. [Giới hạn cần biết](#6-giới-hạn-cần-biết)
7. [Bên trong: ai làm việc gì](#7-bên-trong-ai-làm-việc-gì)
8. [Kiểm thử](#8-kiểm-thử)
9. [Xử lý sự cố](#9-xử-lý-sự-cố)

---

## 1. Khung "Phiên đăng nhập" ở trang chủ

Khung nằm dưới bảng tài khoản của **Trang chủ** (chỉ quyền Admin thấy trang này). Không chọn tài khoản nào thì khung
hiện phiên của mọi tài khoản:

![Khung Phiên đăng nhập hiện mọi tài khoản đang đăng nhập (giao diện sáng)](images/phien_dang_nhap/phien_tat_ca_light.png)

Bấm một dòng ở bảng tài khoản phía trên thì khung chỉ còn phiên của tài khoản đó; tiêu đề đổi thành "của <tên>":

![Chọn một tài khoản thì chỉ còn phiên của tài khoản đó (giao diện tối)](images/phien_dang_nhap/phien_mot_tai_khoan_dark.png)

Chuyển công tắc sang **Lịch sử** để thấy cả các lần đăng nhập đã kết thúc (chữ xám):

![Chế độ Lịch sử hiện cả phiên đã đăng xuất hoặc hết hạn](images/phien_dang_nhap/phien_lich_su_light.png)

### Ý nghĩa các cột

| Cột | Nội dung | Nguồn |
|---|---|---|
| Tài khoản | Tên hiển thị của tài khoản (không có thì là email) | Bảng `Users` |
| Máy tính | Tên máy Windows, ví dụ `KETOAN-01` | Phần mềm ở máy đó tự khai lúc đăng nhập |
| Người dùng Windows | Tài khoản Windows đang mở phần mềm; máy thuộc miền thì có dạng `CONGTY\binh.tt` | Phần mềm ở máy đó tự khai |
| Địa chỉ IP | Địa chỉ mà máy chủ CSDL nhìn thấy; "Máy chủ CSDL" nếu phần mềm chạy ngay trên máy chủ | SQL Server ghi nhận |
| Đăng nhập bằng | "Mật khẩu" hoặc "Google"; thêm "(ghi nhớ)" nếu người dùng chọn ghi nhớ đăng nhập | Phần mềm ghi lúc đăng nhập |
| Đăng nhập lúc | Giờ đăng nhập, theo giờ của máy bạn | Bảng `AuthSessions` |
| Trạng thái | Xem bảng dưới | Tính từ CSDL |

### Ý nghĩa cột "Trạng thái"

| Chữ hiển thị | Nghĩa |
|---|---|
| ● Đang mở phần mềm | Phần mềm ở máy đó đang chạy (vừa báo "tôi đang chạy" trong 90 giây gần đây) |
| Không mở phần mềm · 5 giờ trước | Máy đó đã tắt phần mềm nhưng còn **ghi nhớ đăng nhập**: lần mở sau vào thẳng, không hỏi mật khẩu |
| Còn hiệu lực | Phiên còn dùng được nhưng chưa biết có đang mở phần mềm không (xem [mục 4](#4-bật-cột-đang-mở-phần-mềm)) |
| (máy này) | Phiên bạn đang dùng trên chính máy này |
| Đã đăng xuất lúc ... | Người dùng tự đăng xuất, hoặc bị đăng xuất từ xa |
| Hết hạn lúc ... | Hết 1 ngày (không ghi nhớ) hoặc 30 ngày (có ghi nhớ) |
| Tài khoản bị khóa | Tài khoản bị khóa trong lúc phiên còn hạn |
| Hết hiệu lực (đổi mật khẩu / quyền) | Tài khoản vừa đổi mật khẩu, quyền hoặc liên kết Google |

"Đang đăng nhập" và "đang mở phần mềm" là hai điều khác nhau. Một người chọn ghi nhớ đăng nhập rồi tắt máy về nhà vẫn
**đang đăng nhập** suốt 30 ngày, nhưng không **đang mở phần mềm**.

### Dòng dưới bảng

Ví dụ: `4 phiên đang đăng nhập · 2 đang mở phần mềm · cập nhật lúc 17:37:04`. Khung tự nạp lại 20 giây một lần trong
lúc trang chủ đang hiện; nút **Làm mới** nạp ngay. Nạp lỗi (mất mạng) thì bảng giữ dữ liệu cũ và dòng này chuyển
sang chữ đỏ.

Bảng hẹp (cửa sổ nhỏ) thì hai cột "Đăng nhập bằng" và "Địa chỉ IP" tự ẩn; kéo rộng cửa sổ là hiện lại.

---

## 2. Đăng xuất từ xa

| Nút | Ở đâu | Tác dụng | Dùng khi |
|---|---|---|---|
| **Đăng xuất thiết bị đã chọn** | Khung "Phiên đăng nhập" | Kết thúc đúng **một** phiên. Các máy khác của tài khoản đó không bị ảnh hưởng | Một người quên đăng xuất ở máy dùng chung |
| **Đăng xuất mọi thiết bị** | Khung "Tài khoản đang chọn" bên phải | Kết thúc **mọi** phiên của tài khoản | Mất máy, nghỉ việc, nghi lộ tài khoản |

Cách làm với một thiết bị:

1. Ở khung "Phiên đăng nhập", bấm dòng của thiết bị cần đăng xuất.
2. Bấm **Đăng xuất thiết bị đã chọn**, rồi **OK** ở câu hỏi xác nhận.
3. Nếu phần mềm đang mở ở máy đó, nó quay về màn hình đăng nhập sau tối đa khoảng 5 giây (đo trên phần mềm thật:
   khoảng 3 giây). Nếu máy đó đang tắt phần mềm, lần mở sau sẽ phải nhập lại mật khẩu.

Cả hai nút **không khóa tài khoản**: người đó đăng nhập lại được ngay nếu biết mật khẩu. Muốn chặn hẳn, dùng **Khóa
tài khoản** hoặc **Đổi mật khẩu**.

Phần mềm chặn hai trường hợp để bạn không tự đưa mình ra:

- Không đăng xuất được phiên có chữ "(máy này)". Hãy dùng nút **Đăng xuất** ở thanh điều hướng.
- Không dùng được "Đăng xuất mọi thiết bị" với chính tài khoản của bạn.

Bạn vẫn đăng xuất được phiên của chính mình ở **máy khác** (ví dụ quên đăng xuất ở máy phòng họp): chọn dòng đó rồi
bấm "Đăng xuất thiết bị đã chọn".

---

## 3. Điều xảy ra ở máy bị đăng xuất

Phần mềm đang mở tự hỏi CSDL 5 giây một lần: "phiên của tôi còn dùng được không". Khi câu trả lời là không, cửa sổ
chính đóng lại, màn hình đăng nhập hiện ra kèm một hộp thông báo **"Phiên đăng nhập đã kết thúc"** nói rõ lý do:

| Quản trị viên vừa làm gì | Người dùng ở máy kia thấy |
|---|---|
| Đăng xuất thiết bị đã chọn, Đăng xuất mọi thiết bị | "Tài khoản của bạn vừa bị đăng xuất khỏi máy này từ xa (quản trị viên thu hồi phiên đăng nhập)." |
| Khóa tài khoản | "Tài khoản của bạn đã bị khóa." |
| Thay đổi quyền, Đổi mật khẩu, Liên kết Google | "Mật khẩu, quyền hoặc liên kết đăng nhập của tài khoản vừa được thay đổi." |
| Xóa tài khoản | "Phiên đăng nhập không còn tồn tại (tài khoản có thể đã bị xóa)." |
| (không làm gì; phiên tự hết hạn) | "Phiên đăng nhập đã hết hạn." |

Hai điều phần mềm cố ý **không** làm:

- **Mất kết nối tới CSDL không làm ai bị đăng xuất.** Phần mềm chỉ đưa người dùng ra khi CSDL trả lời rõ ràng là
  phiên đã hết hiệu lực. Không hỏi được thì thử lại sau 30 giây, rồi 60, 120, 240, tối đa 300 giây một lần.
- **Không cắt ngang một hộp thoại đang mở.** Người dùng đang trả lời một câu hỏi xác nhận hoặc đang chọn tệp thì
  phần mềm chờ hộp thoại đó đóng, rồi mới quay về màn hình đăng nhập.

Hệ quả cho chính quản trị viên: bạn tự đổi mật khẩu của mình, đặt lại quyền của mình hoặc liên kết Google cho chính
mình thì, sau khi đóng hộp thông báo thành công, bạn cũng được đưa về màn hình đăng nhập để đăng nhập lại. Hộp xác
nhận (hoặc hộp báo kết quả, với liên kết Google) nói trước điều này.

---

## 4. Bật cột "đang mở phần mềm"

Phần mềm ghi "tôi đang chạy" vào bảng `dbo.AuthSessionActivity`. CSDL cài mới bằng `99_run_all.sql` đã có bảng này.
**CSDL cài từ trước** cần chạy thêm một tệp, một lần:

1. Mở [`docs/database/07_table_auth_session_activity.sql`](database/07_table_auth_session_activity.sql) bằng SSMS, đăng
   nhập bằng tài khoản có quyền tạo bảng (`db_owner` hoặc DBA).
2. Chọn đúng CSDL ở ô "Available Databases". Nếu CSDL không tên `DucQuanApp`, sửa `@DatabaseName` ở đầu tệp.
3. Nhấn F5. Kết quả mong đợi: `Đã tạo bảng dbo.AuthSessionActivity.`

Tệp chỉ **tạo một bảng mới**, không sửa bảng nào đang có, và chạy lại được (bảng đã có thì bỏ qua). Tài khoản SQL
của phần mềm cần `SELECT`, `INSERT`, `UPDATE` trên bảng này; tài khoản tạo bằng `30_create_login_and_user.sql` đã có
sẵn qua `db_datareader` + `db_datawriter`.

Sau khi chạy, không cần mở lại phần mềm: mỗi máy tự nhận ra bảng mới trong vòng 10 phút.

Chưa chạy tệp này thì mọi thứ khác vẫn hoạt động, kể cả đăng xuất từ xa. Khác biệt duy nhất: cột "Trạng thái" ghi
"Còn hiệu lực" thay cho "● Đang mở phần mềm" / "Không mở phần mềm", và dòng dưới bảng nhắc tên tệp cần chạy.

---

## 5. Tùy chỉnh chu kỳ

Sáu hằng số trong [`src/utils/constants.py`](../src/utils/constants.py):

| Hằng số | Mặc định | Ý nghĩa |
|---|---|---|
| `SESSION_CHECK_SECONDS` | 5 | Chu kỳ phần mềm đang mở hỏi CSDL. Đây là thời gian chậm nhất để một máy bị đăng xuất từ xa quay về màn hình đăng nhập |
| `SESSION_HEARTBEAT_SECONDS` | 30 | Chu kỳ phần mềm đang mở ghi "tôi đang chạy" |
| `SESSION_ONLINE_SECONDS` | 90 | Có ghi nhịp trong chừng này giây thì coi là "đang mở phần mềm". Giữ bằng khoảng 3 lần hằng số trên |
| `SESSION_RETRY_SECONDS` | 30 | Không hỏi được CSDL: thử lại sau chừng này giây, rồi thưa dần tới 300 giây |
| `SESSION_LIST_REFRESH_SECONDS` | 20 | Chu kỳ khung "Phiên đăng nhập" tự nạp lại |
| `SESSION_DIALOG_RETRY_MS` | 700 | Đang có hộp thoại mở: bao lâu (mili giây) thì xem lại hộp thoại đã đóng chưa |

Tải lên CSDL với giá trị mặc định: mỗi máy đang mở phần mềm gửi 12 câu `SELECT` theo khóa duy nhất và 2 câu ghi nhịp
mỗi phút. Với vài trăm máy, con số này vẫn nhỏ so với khả năng của SQL Server; nếu cần giảm, tăng
`SESSION_CHECK_SECONDS` (đổi lại, người bị đăng xuất ở lại lâu hơn).

---

## 6. Giới hạn cần biết

| Giới hạn | Giải thích |
|---|---|
| Máy còn chạy **bản phần mềm cũ** không tự thoát | Bản cũ không có bộ theo dõi phiên. Phiên của nó vẫn bị thu hồi trong CSDL và bị từ chối ở lần mở phần mềm kế tiếp. Trong bảng, các máy này hiện "(không rõ)" ở cột Máy tính |
| "Ngay" nghĩa là tối đa khoảng 5 giây | Phần mềm hỏi CSDL theo chu kỳ, không có kênh đẩy từ máy chủ. Đổi bằng `SESSION_CHECK_SECONDS` |
| Lịch sử dài khoảng 30 ngày | Lịch sử chính là các dòng phiên đã kết thúc. Tác vụ "dọn phiên" xóa phiên đã hết hạn hoặc bị thu hồi quá 30 ngày |
| Mỗi lần xem tối đa 300 dòng | Dòng dưới bảng báo khi chạm giới hạn. Chọn một tài khoản để xem đủ phiên của riêng tài khoản đó |
| Tên máy và người dùng Windows là thông tin **tự khai** | Dùng để nhận ra máy, không phải bằng chứng an ninh. Địa chỉ IP thì do SQL Server ghi nhận |
| Máy mất điện còn hiện "đang mở" tối đa 90 giây | Phần mềm không kịp báo tắt; trạng thái tự đổi khi quá `SESSION_ONLINE_SECONDS` |
| Máy mất kết nối CSDL chưa bị đưa ra | Phần mềm không đăng xuất khi không hỏi được CSDL. Ngay khi có mạng lại (chậm nhất 300 giây), nó hỏi lại và bị đưa ra |

---

## 7. Bên trong: ai làm việc gì

```mermaid
sequenceDiagram
    participant QT as Quản trị viên (Trang chủ)
    participant CSDL as SQL Server
    participant W as Phần mềm ở máy người dùng (luồng nền)
    participant UI as Phần mềm ở máy người dùng (giao diện)

    loop mỗi 5 giây
        W->>CSDL: check_session(token)
        CSDL-->>W: ACTIVE
    end
    loop mỗi 30 giây
        W->>CSDL: touch_session(token): ghi LastSeenAt
    end
    QT->>CSDL: revoke_session_by_id(mã phiên): đặt RevokedAt
    W->>CSDL: check_session(token)
    CSDL-->>W: REVOKED
    W->>UI: phiên hết hiệu lực
    UI->>UI: chờ hộp thoại đang mở (nếu có), đóng cửa sổ chính
    UI->>UI: hiện màn hình đăng nhập + thông báo lý do
```

| Thành phần | Tệp | Giải thích từng dòng |
|---|---|---|
| Khung "Phiên đăng nhập" | [`src/gui/home_sessions.py`](../src/gui/home_sessions.py) | [06b_gui_trang_chu.md](giai_thich_ma_nguon/06b_gui_trang_chu.md) |
| Bộ theo dõi phiên (luồng nền) | [`src/services/session_watcher.py`](../src/services/session_watcher.py) | [12b_xac_thuc.md](giai_thich_ma_nguon/12b_xac_thuc.md) |
| Đưa người dùng về màn hình đăng nhập | `App._on_session_invalid()` trong [`src/main.py`](../src/main.py) | [05_main.md](giai_thich_ma_nguon/05_main.md) |
| Mô tả thiết bị | [`src/utils/device_info.py`](../src/utils/device_info.py) | [03_utils.md](giai_thich_ma_nguon/03_utils.md) |
| Hàm CSDL `check_session`, `touch_session`, `list_login_sessions`, `revoke_session_by_id` | [`src/services/database_service.py`](../src/services/database_service.py) | [12a_database_service.md](giai_thich_ma_nguon/12a_database_service.md) |
| Bảng và quan hệ | `dbo.AuthSessions`, `dbo.AuthSessionActivity` | [HUONG_DAN_CO_SO_DU_LIEU.md](HUONG_DAN_CO_SO_DU_LIEU.md), mục 3.3 và 4.5 |

Token của phiên không bao giờ nằm trong CSDL hay trong nhật ký: CSDL chỉ giữ mã băm SHA-256, và mọi câu truy vấn so
theo mã băm đó.

---

## 8. Kiểm thử

```bat
.venv_source\Scripts\python.exe -m unittest tests.test_login_sessions tests.test_gui_home_sessions -v
.venv_source\Scripts\python.exe tests\app_smoke_harness.py remote-logout
```

| Tệp | Số ca | Kiểm điều gì |
|---|---|---|
| `tests/test_login_sessions.py` | 50 | Mô tả thiết bị, ba hàm CSDL, luồng theo dõi phiên, chữ hiển thị. Không cần Tk, không cần SQL Server |
| `tests/test_gui_home_sessions.py` | 29 | Khung ở trang chủ: liệt kê, lọc, tự nạp lại, bốn chốt của nút đăng xuất thiết bị |
| `tests/test_app_smoke.py` (kịch bản `remote-logout`) | 1 | Cả ứng dụng: mất CSDL không đăng xuất, chờ hộp thoại, về màn hình đăng nhập kèm đúng một thông báo |

Kiểm tay trên hai máy (hoặc hai tài khoản Windows) với CSDL thử nghiệm: đăng nhập tài khoản thường ở máy A, đăng nhập
Admin ở máy B, chọn dòng của máy A rồi bấm "Đăng xuất thiết bị đã chọn"; máy A phải về màn hình đăng nhập trong
khoảng 5 giây.

---

## 9. Xử lý sự cố

| Hiện tượng | Nguyên nhân | Cách xử lý |
|---|---|---|
| Dòng dưới bảng ghi "CSDL chưa chạy docs/database/07_table_auth_session_activity.sql" | CSDL chưa có bảng `AuthSessionActivity`, hoặc tài khoản SQL của phần mềm chưa có quyền trên bảng đó | Làm theo [mục 4](#4-bật-cột-đang-mở-phần-mềm); chờ tối đa 10 phút hoặc mở lại phần mềm |
| Đã đăng xuất từ xa mà máy kia vẫn dùng được | Máy kia chạy bản phần mềm cũ, hoặc đang mất kết nối CSDL, hoặc đang mở một hộp thoại | Cập nhật phần mềm ở máy đó; với hai trường hợp sau, máy tự bị đưa ra khi có mạng lại hoặc khi hộp thoại đóng |
| Cột "Máy tính" ghi "(không rõ)" | Phiên được tạo bởi bản phần mềm cũ, chưa ghi tên máy | Tự hết khi người đó đăng nhập lại bằng bản mới |
| Cột "Địa chỉ IP" ghi "Máy chủ CSDL" | Phần mềm chạy ngay trên máy cài SQL Server | Không phải lỗi |
| Dòng dưới bảng chữ đỏ "Không nạp được phiên đăng nhập" | Mất kết nối CSDL, hoặc tài khoản SQL thiếu quyền đọc | Kiểm tra mạng; xem câu báo kèm theo; khung tự thử lại, thưa dần tới 320 giây |
| Người dùng bị đưa ra với câu "Mật khẩu, quyền hoặc liên kết đăng nhập ... vừa được thay đổi" mà không ai thao tác | Chính người đó vừa đặt lại mật khẩu bằng "Quên mật khẩu" ở một máy khác | Đúng thiết kế: đổi mật khẩu làm mọi phiên cũ hết hiệu lực |
| Trang chủ không có khung "Phiên đăng nhập" | Tài khoản không có quyền Admin (trang chủ chỉ dành cho Admin) | Đăng nhập bằng tài khoản Admin |
