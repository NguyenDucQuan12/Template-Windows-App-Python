# Hướng dẫn cập nhật tự động: thư mục chia sẻ và máy chủ HTTP

Tài liệu này hướng dẫn từng bước đưa bản mới của phần mềm tới máy người dùng **một cách tự động**, theo một trong hai
cách có sẵn trong dự án:

- **Cách A: thư mục chia sẻ** trong mạng nội bộ, ví dụ `\\may-chu\Chung\Releases`.
- **Cách B: máy chủ HTTP** nhỏ gọn [`update_server/server.py`](../update_server/server.py), ví dụ
  `http://192.168.1.10:3838`.

| Dành cho | Việc làm trong tài liệu này |
|---|---|
| Lập trình viên, người phát hành | Tạo khóa ký, đóng gói, phát hành từng phiên bản (mục 3, 4, 7, 8, 10) |
| Người làm IT | Dựng thư mục chia sẻ hoặc máy chủ, mở tường lửa, cài máy người dùng (mục 5, 6, 9, 11) |

**Kết quả sau khi làm xong**

1. Phần mềm có một cặp khóa ký riêng, đã sao lưu.
2. Có một nơi phát hành chạy ổn định theo cách A hoặc cách B.
3. Máy người dùng được cài bằng một tệp `DucQuan-Setup.exe`, từ đó **tự cập nhật**, không ai phải thao tác.
4. Mỗi lần ra bản mới chỉ còn ba việc: đóng gói, sửa vài thông số trong `update_app/run_publish.py`, chạy tệp đó.

> **Quy ước.** Mọi công cụ dùng theo một kiểu: **mở tệp, sửa khối THÔNG SỐ ở đầu tệp, lưu, rồi chạy tệp**. Không phải
> gõ tham số dòng lệnh (mục 3). Ví dụ trong tài liệu dùng tên giả: phần mềm `DucQuan` (là `app_name`), máy chủ
> `may-chu` có địa chỉ `192.168.1.10`. Hãy thay bằng tên của bạn.

**Mục lục**

- [1. Tổng quan cơ chế](#1-tổng-quan-cơ-chế)
- [2. Chọn cách A hay cách B](#2-chọn-cách-a-hay-cách-b)
- [3. Cách làm việc với các công cụ: sửa THÔNG SỐ rồi chạy](#3-cách-làm-việc-với-các-công-cụ-sửa-thông-số-rồi-chạy)
- [4. Chuẩn bị chung một lần](#4-chuẩn-bị-chung-một-lần)
- [5. Cách A: thư mục chia sẻ](#5-cách-a-thư-mục-chia-sẻ)
- [6. Cách B: máy chủ HTTP update_server](#6-cách-b-máy-chủ-http-update_server)
- [7. Phát hành hằng ngày](#7-phát-hành-hằng-ngày)
- [8. Kiểm tra máy người dùng và thu hồi bản lỗi](#8-kiểm-tra-máy-người-dùng-và-thu-hồi-bản-lỗi)
- [9. Đổi cách, đổi địa chỉ, chuyển máy chủ](#9-đổi-cách-đổi-địa-chỉ-chuyển-máy-chủ)
- [10. Bảo mật và khóa ký](#10-bảo-mật-và-khóa-ký)
- [11. Xử lý sự cố](#11-xử-lý-sự-cố)
- [12. Phụ lục](#12-phụ-lục)

**Thứ tự làm lần đầu**

| Bước | Việc | Ai làm | Xem |
|---|---|---|---|
| 1 | Chọn cách A hay cách B | Cả hai | Mục 2 |
| 2 | Dựng nơi phát hành | IT | Mục 5 (bước 1–2) hoặc mục 6 (bước 1–5) |
| 3 | Chuẩn bị máy phát hành: môi trường, khóa, cấu hình, đóng gói | Lập trình viên | Mục 3 và 4 |
| 4 | Điền thông số, phát hành lần đầu, cài máy người dùng, kiểm tra | Cả hai | Mục 5 (bước 3–6) hoặc mục 6 (bước 6–9) |
| 5 | Từ đó về sau, mỗi lần ra bản mới | Lập trình viên | Mục 7 |

---

## 1. Tổng quan cơ chế

### 1.1 Ba vai

| Vai | Là gì | Giữ gì | Làm gì |
|---|---|---|---|
| **Máy phát hành** | Máy của lập trình viên | Mã nguồn, bản build, **khóa bí mật** | Đóng gói, ký, chép bản mới ra nơi phát hành (`run_publish.py`) |
| **Nơi phát hành** | Thư mục chia sẻ (A), hoặc thư mục `releases` của `update_server` (B) | `latest.json`, chữ ký, các gói zip, trình cài đặt | Chỉ cho đọc. Không chạy mã của phần mềm |
| **Máy người dùng** | Máy đã cài phần mềm | `DucQuan.exe`, `Updater.exe`, **khóa công khai** | Tự kiểm tra, tải ngầm, cài khi thoát, chạy thử, trả bản cũ nếu lỗi |

```mermaid
flowchart LR
    subgraph DEV["1. Máy phát hành"]
        BUILD["Bản build<br/>output/DucQuan.exe"]
        KEY["Khóa bí mật<br/>update_app/keys"]
        PUB["run_publish.py<br/>đóng gói, ký, chép"]
        BUILD --> PUB
        KEY --> PUB
    end
    subgraph REL["2. Nơi phát hành (chọn một)"]
        SHARE["Cách A: thư mục chia sẻ<br/>//may-chu/Chung/Releases"]
        HTTP["Cách B: update_server/server.py<br/>http://192.168.1.10:3838"]
    end
    subgraph USER["3. Máy người dùng"]
        APP["DucQuan.exe"]
        UPD["Updater.exe<br/>có khóa công khai"]
        APP -- "gọi ngầm" --> UPD
    end
    PUB -- "ghi latest.json, chữ ký, gói zip" --> SHARE
    PUB -- "ghi vào thư mục releases" --> HTTP
    SHARE -- "đọc tệp" --> UPD
    HTTP -- "tải qua HTTP" --> UPD
```

Cả hai cách dùng **chung một định dạng**: `<nơi phát hành>/<app_name>/latest.json`, `latest.json.sig`,
`packages/<app_name>-<phiên bản>.zip` và `<app_name>-Setup.exe`. Vì vậy đổi cách về sau chỉ là đổi địa chỉ (mục 9).

### 1.2 Một vòng cập nhật

```mermaid
sequenceDiagram
    autonumber
    participant P as Máy phát hành
    participant R as Nơi phát hành
    participant A as DucQuan.exe
    participant U as Updater.exe
    P->>R: run_publish.py ghi gói zip, latest.json.sig, latest.json
    Note over A,U: Máy người dùng, phần mềm đang mở
    A->>U: Updater.exe stage (chạy ngầm, 4 giờ một lần)
    U->>R: Đọc latest.json và latest.json.sig
    U->>U: Kiểm chữ ký bằng khóa công khai
    U->>R: Tải packages/DucQuan-0.0.3.zip
    U->>U: So kích thước và SHA-256, ghi .updates/staged.json
    Note over A,U: Người dùng thoát hẳn phần mềm
    A->>U: Updater.exe apply
    U->>U: Chờ phần mềm tắt, thay tệp, giữ bản cũ để khôi phục
    U->>A: Chạy thử DucQuan.exe --update-self-test
    alt Chạy thử đạt (mã thoát 0)
        U->>U: Chốt bản mới
    else Chạy thử lỗi
        U->>U: Trả lại bản cũ, đánh dấu bản mới là lỗi
    end
    Note over A,U: Lần mở sau là bản mới, hoặc vẫn bản cũ nếu bản mới lỗi
```

Điều cần nhớ:

- Người dùng **không** thấy hộp thoại "Cập nhật ngay?" nào. Bản mới được tải ngầm và chỉ cài khi họ **thoát hẳn** phần
  mềm: chuột phải biểu tượng ở khay hệ thống → *Đóng chương trình*. Nút X mặc định chỉ thu phần mềm xuống khay.
- Phần mềm kiểm tra lần đầu sau khi mở 1–5 phút, sau đó 4 giờ một lần. Máy đang tắt nhận bản mới ở lần mở kế tiếp.
- **Bản vá khẩn** (`FORCE_RESTART = True`): tải xong, phần mềm báo trước 2 phút rồi tự khởi động lại để cài.
- Bản mới không qua được bước chạy thử thì máy đó giữ bản cũ và không tải lại bản lỗi đó nữa. Khi Updater tự mở lại
  phần mềm (bản vá khẩn), nó theo dõi thêm 20 giây: phần mềm thoát với mã lỗi thì quay về bản cũ.

### 1.3 Chữ ký Ed25519: khóa dùng để làm gì

Máy người dùng tự tải và tự chạy bản mới, nên phải có cách biết bản đó đúng là của bạn. Cặp khóa Ed25519 giống **con
dấu và mẫu dấu**: khóa bí mật (con dấu) chỉ nằm ở máy phát hành, khóa công khai (mẫu dấu) nằm sẵn trong mọi máy đã cài.
Mỗi lần phát hành, công cụ ghi mã băm SHA-256 của gói vào `latest.json` rồi đóng dấu tệp đó thành `latest.json.sig`.
Máy người dùng so dấu trước, rồi so mã băm của gói tải về: sửa một byte ở đâu cũng bị từ chối, kể cả khi ai đó ghi
được vào thư mục chia sẻ hoặc giả mạo máy chủ.

Tạo khóa: mục 4.2. Giữ khóa, sao lưu, mất hoặc lộ khóa thì làm gì: mục 10.

---

## 2. Chọn cách A hay cách B

| | **Cách A: thư mục chia sẻ** | **Cách B: máy chủ HTTP `update_server`** |
|---|---|---|
| Máy người dùng đọc qua | Chia sẻ tệp của Windows (SMB) | HTTP, cổng mặc định `3838` |
| Cần gì | Một thư mục chia sẻ mà mọi máy người dùng **đọc được, không bị hỏi mật khẩu** | Một máy luôn bật, có Python 3.9 trở lên, mở được một cổng; `server.py` chạy như dịch vụ |
| `server` (máy người dùng đọc) | `//may-chu/Chung/Releases` | `http://192.168.1.10:3838` |
| `RELEASE_ROOT` (công cụ phát hành ghi) | `//may-chu/Chung/Releases` | Thư mục `releases` của máy chủ |
| Ai tải được | Theo tài khoản Windows (phân quyền thư mục) | Ai vào được mạng đều tải được |
| Nhật ký máy nào tải gì | Không có | Có: `logs/server.log` |
| Cài máy mới | Mở thư mục chia sẻ, nhấp đúp Setup.exe | Mở trang chủ của máy chủ, bấm *Tải trình cài đặt* |
| Ưu điểm | Đơn giản nhất, không phải trông chừng chương trình nào | Không phụ thuộc miền hay quyền chia sẻ; có trang chủ, `/health` và nhật ký |
| Nhược điểm | Máy ngoài miền hoặc khác mạng thường không mở được thư mục | Thêm một chương trình phải giữ cho chạy; HTTP không mã hóa nên chỉ dùng trong mạng nội bộ |
| Khi nào chọn | Công ty có miền (domain) hoặc máy chủ tệp sẵn có | Máy không vào miền, nhiều mạng con, hoặc cần theo dõi việc tải |

```mermaid
flowchart TD
    Q1{"Mọi máy người dùng mở được thư mục chia sẻ<br/>mà KHÔNG bị hỏi mật khẩu?"}
    Q2{"Có một máy luôn bật, cài được Python,<br/>mọi máy nối tới được qua một cổng?"}
    A["CÁCH A<br/>thư mục chia sẻ (mục 5)"]
    B["CÁCH B<br/>máy chủ HTTP update_server (mục 6)"]
    C["Chưa dùng được cách nào:<br/>sửa quyền thư mục chia sẻ,<br/>hoặc chuẩn bị một máy luôn bật"]
    N["Về sau đổi cách vẫn được (mục 9)"]
    Q1 -- "Có" --> A
    Q1 -- "Không, hoặc không chắc" --> Q2
    Q2 -- "Có" --> B
    Q2 -- "Chưa" --> C
    A -.-> N
    B -.-> N
```

Dùng được cả hai cách mà cần nhật ký tải thì chọn B.

---

## 3. Cách làm việc với các công cụ: sửa THÔNG SỐ rồi chạy

Mỗi tệp chạy được đều có một khối đóng khung ngay đầu tệp, mang tên `THÔNG SỐ ... — sửa ở đây rồi chạy tệp`. Cách dùng
giống nhau cho mọi tệp:

1. **Mở tệp** bằng trình soạn thảo (VS Code, Notepad++...).
2. **Sửa giá trị** trong khối thông số. Không sửa gì bên dưới dòng `Hết phần thông số`.
3. **Lưu tệp.**
4. **Chạy tệp** bằng một trong ba cách: nhấp đúp tệp `.py`; bấm nút Run (▷) của VS Code; hoặc mở cửa sổ lệnh rồi gõ
   `python <tên tệp>`.
5. **Đọc kết quả.** Cửa sổ dừng ở `Nhấn Enter để đóng...` để bạn kịp đọc, kể cả khi có lỗi.

Năm tệp chạy được:

| Việc | Tệp | Thông số ở đầu tệp (giá trị mặc định của mẫu) |
|---|---|---|
| Tạo cặp khóa ký (một lần) | `update_app/run_keygen.py` | `USE_PASSPHRASE = True`, `OVERWRITE_EXISTING_KEY = False`, `KEY_FILE = ""` |
| Đóng gói `Updater.exe` và `<app_name>-Setup.exe` | `update_app/build_exe.py` | `TARGET = "all"` (`"all"`, `"updater"` hoặc `"setup"`) |
| Rà bản build, tìm mật khẩu hoặc khóa lọt vào | `update_app/run_audit.py` | `BUILD_DIR = "../output"` |
| Phát hành một phiên bản | `update_app/run_publish.py` | `VERSION`, `BUILD_DIR`, `RELEASE_ROOT`, `NOTES`, `FORCE_RESTART`, `CONFIRM` và nhóm ít dùng (mục 7) |
| Chạy máy chủ HTTP (cách B) | `update_server/server.py` | `HOST = "0.0.0.0"`, `PORT = 3838`, `RELEASE_ROOT = "releases"`, `LOG_DIR = "logs"` |

Ví dụ, đây là khối thông số của `run_publish.py` (trích nguyên văn; riêng `RELEASE_ROOT` đã thay bằng giá trị ví dụ):

```python
# ╔════════════════════════════════════════════════════════════════════════════════════════════════════╗
# ║  THÔNG SỐ PHÁT HÀNH — sửa ở đây rồi chạy tệp                                                        ║
# ╚════════════════════════════════════════════════════════════════════════════════════════════════════╝

# Số phiên bản. "" = tự tăng số cuối của bản đang phát hành (0.0.20 -> 0.0.21).
# Ghi rõ khi muốn nhảy số ("1.0.0") hoặc ra bản thử ("1.1.0b1"). Số mới luôn phải LỚN HƠN bản đang phát hành.
VERSION = ""

# Thư mục chứa bản build của phần mềm chính (trong đó phải có <exe_name>, ví dụ DucQuan.exe).
# Đường dẫn tương đối được tính từ thư mục update_app. Dùng dấu "/" để khỏi phải viết "\\".
BUILD_DIR = "../output"

# Nơi phát hành NHÌN TỪ MÁY NÀY, tức nơi công cụ GHI tệp vào. Ví dụ:
#   "//MAYCHU/releases"            thư mục chung trên máy chủ tệp (cách A)
#   "D:/update_server/releases"    thư mục của máy chủ cập nhật khi nó chạy ngay trên máy này (cách B)
# Máy người dùng ĐỌC cùng thư mục đó qua địa chỉ "server" trong data/update_information.json.
RELEASE_ROOT = "//may-chu/Chung/Releases"

# Ghi chú phát hành (người dùng không thấy; hiện trong latest.json và trang chủ của máy chủ cập nhật).
# "" = được hỏi khi chạy.
NOTES = ""

# True = bản vá khẩn: phần mềm đang mở báo trước 2 phút rồi tự khởi động lại để cài.
# Phát hành xong nhớ đặt lại False, nếu không bản sau cũng bắt mọi máy khởi động lại.
FORCE_RESTART = False

# True = in bảng tóm tắt rồi hỏi "Phát hành? [y/N]". Đặt False khi chạy tự động, không có người trông.
CONFIRM = True
```

Quy tắc khi sửa:

- **Chuỗi** đặt trong nháy kép `"..."`. **Bật/tắt** viết `True` hoặc `False` (viết hoa chữ đầu, không có nháy). **Số**
  không có nháy: `PORT = 3838`.
- **Đường dẫn Windows:** dùng dấu `/` cho gọn (`"//may-chu/Chung/Releases"`, `"D:/releases"`), hoặc chuỗi thô
  `r"\\may-chu\Chung\Releases"`. Đừng viết `"\\may-chu\Chung"` không có chữ `r`: trong Python, `\` là ký tự đặc biệt.
- **Đường dẫn tương đối** tính từ thư mục chứa tệp: `update_app` với các tệp `run_*.py`, `update_server` với
  `server.py`. Ví dụ `"../output"` trong `run_publish.py` là thư mục `output` của dự án.
- Thông số có chú thích "mặc định": để `""` là dùng vị trí mặc định đó.

Điều cần biết thêm:

- Các tệp trong `update_app` chạy được bằng **bất kỳ Python nào** trên máy: chúng tự tìm và dùng môi trường ảo
  `update_app/.venv_update` (mục 4.1). `server.py` chỉ cần Python 3.9 trở lên, không phải cài thêm thư viện.
- `run_keygen.py` và `run_publish.py` có hỏi mật khẩu và hỏi xác nhận, nên phải chạy ở nơi **gõ được bàn phím**: cửa
  sổ mở bằng nhấp đúp, Terminal của VS Code, PowerShell. Chạy trong khung Output (không nhận bàn phím) thì
  `run_publish.py` **dừng** kèm lời giải thích, không lặng lẽ phát hành.
- Nhấp đúp mà tệp mở ra trong trình soạn thảo thay vì chạy: máy chưa gán tệp `.py` cho Python. Hãy dùng nút Run, hoặc
  gõ `python <tên tệp>`.
- Thông số "dùng một lần" (`VERSION`, `FORCE_RESTART`, `OVERWRITE_EXISTING_KEY`): dùng xong **trả về mặc định**, nếu
  không lần chạy sau lặp lại đúng hành động đó.

---

## 4. Chuẩn bị chung một lần

Làm trên máy phát hành, theo đúng thứ tự 4.1 → 4.6, một lần cho mỗi phần mềm. Trước khi bắt đầu hãy chốt **địa chỉ nơi
phát hành** (đường dẫn thư mục chia sẻ của cách A, hoặc địa chỉ `http://...` của cách B): địa chỉ đó được đóng sẵn vào
trình cài đặt ở bước 4.6.

### 4.1 Tạo môi trường ảo `.venv_update`

Mở PowerShell (máy cần Python 3.12 trở lên):

```powershell
cd <thư mục dự án>\update_app
py -3 -m venv .venv_update
.venv_update\Scripts\python -m pip install -r requirements.txt
```

Làm một lần trên mỗi máy phát hành. Về sau không phải kích hoạt môi trường này: các công cụ tự dùng nó.

### 4.2 Tạo khóa ký bằng `run_keygen.py`

1. Mở `update_app/run_keygen.py`. Giá trị mặc định đã đúng cho lần đầu: `USE_PASSPHRASE = True` (hỏi một mật khẩu để
   bảo vệ tệp khóa; mỗi lần phát hành phải nhập lại mật khẩu này) và `KEY_FILE = ""` (ghi khóa vào `update_app/keys`).
2. Chạy tệp và nhập mật khẩu hai lần ở dòng `Mật khẩu bảo vệ khóa:` và `Nhập lại:` (chữ không hiện khi gõ). Để trống
   thì công cụ từ chối; thật sự muốn khóa không có mật khẩu thì đặt `USE_PASSPHRASE = False`. Xong, công cụ in đường
   dẫn tệp khóa bí mật (`keys\private_key.pem`) và chuỗi khóa công khai (cũng lưu trong `keys\public_key.txt`).
3. **Sao lưu ngay** cả thư mục `update_app\keys` và mật khẩu ra nơi an toàn (mục 10.2).

Mỗi phần mềm chỉ tạo khóa **một lần**, dùng cho mọi phiên bản về sau. Đã có khóa thì công cụ từ chối ghi đè, trừ khi
đặt `OVERWRITE_EXISTING_KEY = True`: chỉ dùng khi buộc phải đổi khóa (mục 10.4). Dự án nhận lại từ người khác và khóa
nằm ở máy cũ: xem mục 10.3.

### 4.3 Điền `data/update_information.json`

```json
{
    "Update_app": {
        "server": "//may-chu/Chung/Releases",
        "app_name": "DucQuan",
        "current_version": "0.0.1",
        "exe_name": "DucQuan.exe",
        "public_key": ""
    }
}
```

| Trường | Điền gì |
|---|---|
| `server` | Nơi phát hành **nhìn từ máy người dùng**. Cách A: đường dẫn thư mục chia sẻ, ví dụ `"//may-chu/Chung/Releases"`. Cách B: `"http://192.168.1.10:3838"` |
| `app_name` | Tên phần mềm, cũng là tên thư mục con ở nơi phát hành. Phải **trùng** `APP_NAME_SYSTEM` trong `src/utils/constants.py`, nếu khác thì cập nhật tự động tắt |
| `exe_name` | Tên tệp exe chính: `name` trong `assets/pyinstaller/exe_config.json` thêm đuôi `.exe` |
| `current_version` | Số khởi điểm. Lần phát hành đầu tiên lấy số này tăng một ở số cuối (`0.0.1` → `0.0.2`). Về sau không phải sửa |
| `public_key` | Để `""`. Công cụ phát hành tự ghi khóa công khai vào từng gói |

Trong JSON nên viết đường dẫn bằng `/`. Nếu viết bằng `\` thì mỗi dấu phải gõ đôi: `"\\\\may-chu\\Chung\\Releases"`.

### 4.4 (Tùy chọn) Nhúng cấu hình CSDL và khóa bí mật vào exe

Muốn người dùng mở phần mềm là dùng được ngay, không phải nhập cấu hình kết nối SQL Server hay mật khẩu hộp thư gửi:
chạy `tools/embed_db_config.py` và `tools/embed_secrets.py` **trước** khi đóng gói exe chính. Cách làm và mức an toàn:
[HUONG_DAN_KHOA_BI_MAT.md](HUONG_DAN_KHOA_BI_MAT.md). Khi exe có nhúng các giá trị đó, `run_audit.py` và
`run_publish.py` in dòng `CẢNH BÁO: ... nhúng ...`: đó là lời nhắc đúng thiết kế, không phải lỗi.

### 4.5 Đóng gói exe chính

Đóng gói `src/main.py` thành `DucQuan.exe` vào thư mục `output` của dự án: mở auto-py-to-exe trong `.venv_source`, nạp
cấu hình `assets/pyinstaller/exe_config.json` (chi tiết:
[HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md](HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md)).

- Lần đầu trên một máy: sửa các đường dẫn tuyệt đối `D:/Project/Window_App_Template/...` trong tệp cấu hình đó cho đúng
  thư mục dự án.
- Tên exe phải đúng `exe_name` ở mục 4.3.
- Thư mục `output` chỉ nên chứa kết quả đóng gói: **mọi tệp** nằm trong đó đều được đưa vào gói cập nhật.

### 4.6 Đóng gói `Updater.exe` và trình cài đặt bằng `build_exe.py`

Làm **sau** khi đã có khóa (4.2) và đã điền `server` (4.3).

1. Mở `update_app/build_exe.py`, để `TARGET = "all"`.
2. Chạy tệp, chờ vài phút. Kết quả nằm trong `update_app\dist`.

| `TARGET` | Tệp tạo ra | Việc của tệp | Đóng gói lại khi |
|---|---|---|---|
| `"updater"` | `Updater.exe` | Đi kèm phần mềm, tự tải và cài bản mới trên máy người dùng | Sửa mã trong `update_app/updater/` |
| `"setup"` | `DucQuan-Setup.exe` | Cài phần mềm lên máy mới; đóng sẵn `server` và khóa công khai | Sửa mã trong `update_app/updater/`, hoặc đổi `server`, `app_name`, `exe_name`, khóa ký |
| `"all"` | Cả hai tệp | Dùng cho lần đầu, hoặc khi không chắc | |

Quên đóng gói lại trình cài đặt sau khi đổi cấu hình thì `run_publish.py` dừng và nhắc.

---

## 5. Cách A: thư mục chia sẻ

Ví dụ: máy chủ tệp tên `may-chu`, thư mục thật `D:\Chung\Releases`, đường dẫn mạng `\\may-chu\Chung\Releases`.

**Bước 1. Tạo thư mục chia sẻ và phân quyền** (IT, trên máy chủ tệp, tài khoản quản trị)

1. Tạo thư mục `D:\Chung\Releases`.
2. Chia sẻ `D:\Chung` với tên `Chung` (bỏ qua nếu đã chia sẻ sẵn): chuột phải → *Properties* → *Sharing* →
   *Advanced Sharing* → tích *Share this folder*.
3. Đặt quyền ở **cả hai** lớp:

   | Ai | Quyền chia sẻ (*Sharing* → *Permissions*) | Quyền NTFS của `Releases` (thẻ *Security*) |
   |---|---|---|
   | Người dùng (ví dụ nhóm `Domain Users`) | **Read** | **Read & execute** |
   | Tài khoản phát hành | **Change** | **Modify** |

Windows lấy quyền **chặt hơn** giữa hai lớp, nên phải đặt cả hai. Người dùng không được có quyền ghi vào `Releases`.
Nếu `Chung` là thư mục chung mà người dùng vốn được ghi, hãy siết ở lớp NTFS của riêng thư mục `Releases`.

**Bước 2. Thử từ một máy người dùng**

Mở `\\may-chu\Chung\Releases` trong File Explorer. Thư mục phải mở ra **không hỏi mật khẩu**. Nếu bị hỏi hoặc bị từ chối
(hay gặp ở máy không vào miền) thì cập nhật ngầm sẽ không chạy được: sửa quyền, hoặc chuyển sang cách B.

**Bước 3. Điền `server` và `RELEASE_ROOT`** (máy phát hành)

| Tệp | Thông số | Giá trị | Ý nghĩa |
|---|---|---|---|
| `data/update_information.json` | `server` | `"//may-chu/Chung/Releases"` | Nơi máy người dùng **đọc** |
| `update_app/run_publish.py` | `RELEASE_ROOT` | `"//may-chu/Chung/Releases"` | Nơi công cụ phát hành **ghi** |

Hai giá trị trỏ cùng một thư mục. Dùng đường dẫn mạng `//may-chu/...`, đừng dùng ổ mạng như `Z:\`: ổ mạng không có trên
mọi máy. Nếu sửa `server` sau khi đã đóng gói trình cài đặt, đặt `TARGET = "setup"` rồi chạy lại `build_exe.py`.

**Bước 4. Phát hành lần đầu**

Làm mục 7. Với `current_version` là `0.0.1`, bản đầu tiên mang số `0.0.2`. Muốn bắt đầu từ số khác thì đặt
`VERSION = "1.0.0"` cho lần này, phát hành xong trả về `""`.

**Bước 5. Cài máy người dùng**

Trên máy người dùng, mở `\\may-chu\Chung\Releases\DucQuan` rồi nhấp đúp `DucQuan-Setup.exe`.

- Không cần quyền quản trị. Phần mềm được cài vào `%LOCALAPPDATA%\Programs\DucQuan`, có biểu tượng ở Desktop và Start
  Menu, rồi tự mở.
- Windows có thể hiện "Windows protected your PC" vì exe chưa có chứng chỉ ký mã: bấm *More info* → *Run anyway*.
- Cài hàng loạt và các tùy chọn của trình cài đặt:
  [HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md](HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md).

**Bước 6. Kiểm tra**

Mở `\\may-chu\Chung\Releases\DucQuan\latest.json`: trường `version` phải là bản vừa phát hành. Sau đó thử trọn một vòng
cập nhật trên một máy trước khi cho mọi người dùng (mục 8.2).

**Kết quả ở nơi phát hành**

```text
\\may-chu\Chung\Releases\
└── DucQuan\                      mỗi phần mềm một thư mục, tên = app_name
    ├── latest.json               bản mới nhất: số phiên bản, tên gói, mã băm SHA-256
    ├── latest.json.sig           chữ ký Ed25519 của latest.json
    ├── DucQuan-Setup.exe         trình cài đặt cho máy mới
    ├── packages\
    │   ├── DucQuan-0.0.2.zip     gói của từng phiên bản
    │   └── DucQuan-0.0.3.zip
    └── history\
        ├── 0.0.2.json            bản lưu latest.json của từng phiên bản
        └── 0.0.2.json.sig
```

Không sửa tay tệp nào ở đây: sửa `latest.json` thì chữ ký không còn khớp và mọi máy từ chối bản đó. Gói cũ trong
`packages\` xóa được, trừ gói mà `latest.json` đang trỏ tới.

---

## 6. Cách B: máy chủ HTTP update_server

`update_server/server.py` cho các máy trong mạng nội bộ **tải** bản phát hành qua HTTP. Nó chỉ đọc: không nhận tệp gửi
lên, và chỉ trả các loại tệp do công cụ phát hành tạo (`.json`, `.sig`, `.zip`, `.exe`). Nó chỉ dùng thư viện có sẵn
của Python; một máy chủ phục vụ được nhiều phần mềm.

Ví dụ: máy chủ `may-chu`, địa chỉ `192.168.1.10`, thư mục `D:\update_server`.

**Bước 1. Đưa máy chủ lên máy** (IT)

1. Cài Python 3.9 trở lên trên máy chủ, chọn *Install for all users*.
2. Chép **cả thư mục** `update_server` của dự án sang máy chủ, ví dụ thành `D:\update_server`.

**Bước 2. Sửa thông số trong `server.py`**

Mở `D:\update_server\server.py`, sửa khối `THÔNG SỐ MÁY CHỦ` nếu cần:

| Thông số | Mặc định | Ý nghĩa |
|---|---|---|
| `HOST` | `"0.0.0.0"` | Địa chỉ lắng nghe. `"0.0.0.0"`: mọi máy trong mạng vào được (chạy thật). `"127.0.0.1"`: chỉ chính máy này vào được (chạy thử) |
| `PORT` | `3838` | Cổng HTTP. Đổi cổng thì phải đổi cả `server` của phần mềm và mở cổng mới trên tường lửa |
| `RELEASE_ROOT` | `"releases"` | Thư mục chứa các bản phát hành: chính là thư mục mà `RELEASE_ROOT` của `run_publish.py` trỏ tới. Thư mục phải có sẵn |
| `LOG_DIR` | `"logs"` | Thư mục ghi nhật ký `server.log` |

Đường dẫn tương đối tính từ thư mục chứa `server.py`; cũng có thể ghi đường dẫn đầy đủ, ví dụ
`RELEASE_ROOT = "D:/releases"`. Nên để thư mục phát hành trên ổ đĩa của chính máy chủ.

**Bước 3. Chạy thử**

Nhấp đúp `server.py`, hoặc trong PowerShell:

```powershell
cd D:\update_server
python server.py
```

```text
Thư mục phát hành: D:\update_server\releases
Điền một trong các địa chỉ sau vào "server" trong data/update_information.json:
  http://192.168.1.10:3838
Dừng máy chủ: Ctrl+C
```

Thông số sai thì máy chủ không chạy mà báo đúng tên thông số cần sửa. Máy có nhiều card mạng thì in nhiều địa chỉ: chọn
địa chỉ thuộc mạng của người dùng. Trên chính máy chủ, mở <http://127.0.0.1:3838/health>: thấy
`{"status": "ok", "apps": {}}` là được.

**Bước 4. Mở tường lửa và giữ cố định địa chỉ**

PowerShell chạy bằng quyền quản trị:

```powershell
New-NetFirewallRule -DisplayName "May chu cap nhat" -Direction Inbound -Protocol TCP -LocalPort 3838 -Action Allow -Profile Domain,Private
```

Từ **một máy khác**, mở `http://192.168.1.10:3838/health`. Nhờ quản trị mạng giữ cố định IP của máy chủ, hoặc dùng tên
máy (`http://may-chu:3838`): địa chỉ đổi thì mọi máy mất cập nhật.

**Bước 5. Chạy như dịch vụ**

Máy chủ phải tự chạy lại sau khi máy khởi động. Ở cả hai cách dưới đây, chương trình là `python.exe` và **tham số chỉ
là đường dẫn `server.py`**. Lấy đường dẫn Python bằng `python -c "import sys; print(sys.executable)"`.

*Cách 1: Task Scheduler (có sẵn trong Windows).* Mở **Task Scheduler** → *Create Task*:

| Thẻ | Đặt |
|---|---|
| General | Tên `May chu cap nhat`; chọn *Run whether user is logged on or not* |
| Triggers | *New* → *At startup* |
| Actions | *Program/script*: đường dẫn `python.exe`; *Add arguments*: `"D:\update_server\server.py"` |
| Conditions | Bỏ tích *Start the task only if the computer is on AC power* |
| Settings | **Bỏ tích** *Stop the task if it runs longer than 3 days*; tích *If the task fails, restart every* 1 phút |

Bỏ sót dòng "3 days" thì máy chủ tự tắt sau ba ngày. Tạo xong bấm *Run*, rồi mở lại `/health` để kiểm tra.

*Cách 2: NSSM* (công cụ ngoài, biến một chương trình thành dịch vụ Windows và tự chạy lại khi chương trình thoát):

```powershell
nssm install UpdateServer "C:\Program Files\Python312\python.exe" "D:\update_server\server.py"
nssm start UpdateServer
```

Chạy như dịch vụ thì không có cửa sổ để đọc thông báo. Dịch vụ không lên mà `server.log` không có dòng mới: chạy tay
`python server.py` trong PowerShell để đọc lỗi.

**Bước 6. Điền `server`** (máy phát hành)

Trong `data/update_information.json`, đặt `"server": "http://192.168.1.10:3838"`: đúng địa chỉ mà máy chủ in ra ở bước
3. Nếu sửa `server` sau khi đã đóng gói trình cài đặt, đặt `TARGET = "setup"` rồi chạy lại `build_exe.py`.

**Bước 7. Cho `run_publish.py` ghi vào thư mục `releases` của máy chủ**

Máy chủ không nhận tệp gửi lên, nên công cụ phát hành ghi **thẳng** vào thư mục `RELEASE_ROOT` của máy chủ:

| Máy phát hành | `RELEASE_ROOT` trong `run_publish.py` | Việc phải làm thêm |
|---|---|---|
| Cũng là máy chủ | `"D:/update_server/releases"` | Không có |
| Là máy khác | `"//may-chu/update_releases"` | Trên máy chủ, chia sẻ `D:\update_server\releases` với tên `update_releases`, **chỉ cho tài khoản phát hành**, có quyền ghi (như mục 5, bước 1). Người dùng không cần và không nên vào được thư mục chia sẻ này |

**Bước 8. Phát hành lần đầu, cài máy người dùng, kiểm tra**

1. Phát hành theo mục 7.
2. Mở `http://192.168.1.10:3838`: trang **Phần mềm đang phát hành** liệt kê phần mềm, phiên bản, giờ phát hành (UTC),
   ghi chú và liên kết *Tải trình cài đặt*.
3. Mở `http://192.168.1.10:3838/health`: thấy `{"status": "ok", "apps": {"DucQuan": "0.0.2"}}`.
4. Trên máy người dùng: mở trang chủ, bấm *Tải trình cài đặt*, chạy tệp vừa tải (các lưu ý như mục 5, bước 5). Rồi thử
   trọn một vòng cập nhật (mục 8.2).

**Bước 9. Đọc nhật ký**

`D:\update_server\logs\server.log` ghi máy nào tải gì, lúc nào. Tệp tự xoay vòng: giữ 5 tệp cũ, mỗi tệp 2 MB.

```text
2026-12-25 08:15:02 192.168.1.23 "GET /DucQuan/latest.json HTTP/1.1" 200 -
2026-12-25 08:15:02 192.168.1.23 "GET /DucQuan/latest.json.sig HTTP/1.1" 200 -
2026-12-25 08:15:03 192.168.1.23 "GET /DucQuan/packages/DucQuan-0.0.3.zip HTTP/1.1" 200 -
```

Bên trong `D:\update_server\releases\DucQuan` là đúng cây thư mục ở cuối mục 5. Cũng như ở đó, không sửa tay tệp nào.

---

## 7. Phát hành hằng ngày

Dùng chung cho cả hai cách. Mỗi lần ra bản mới làm bốn bước:

1. **Đóng gói** exe chính vào thư mục `output` (mục 4.5). Có sửa mã trong `update_app/updater/` thì chạy thêm
   `build_exe.py` (mục 4.6).
2. **Rà bản build** (nên làm): chạy `update_app/run_audit.py`. Kết quả tốt là `Không phát hiện tệp nhạy cảm.`
   `run_publish.py` cũng tự rà lại và dừng nếu có lỗi.
3. **Sửa thông số** trong `update_app/run_publish.py` theo bảng dưới. Bản thường thì không phải sửa gì.
4. **Chạy `run_publish.py`** ở nơi gõ được bàn phím: nhập ghi chú, đọc bảng tóm tắt, gõ `y`, nhập mật khẩu khóa ký.

| Muốn | Đặt trong `run_publish.py` | Lưu ý |
|---|---|---|
| Ra bản thường | Để mặc định: `VERSION = ""`, `FORCE_RESTART = False` | Số phiên bản tự tăng ở số cuối: `0.0.2` → `0.0.3` |
| Ghi sẵn ghi chú | `NOTES = "Sửa lỗi in báo cáo"` | Để `""` thì được hỏi khi chạy. Ghi chú hiện trong `latest.json` và trang chủ của máy chủ; người dùng không thấy |
| Bản vá khẩn | `FORCE_RESTART = True` | Phần mềm đang mở báo trước 2 phút rồi tự khởi động lại để cài. Phát hành xong đặt lại `False` |
| Nhảy số phiên bản | `VERSION = "1.0.0"` | Phải lớn hơn bản đang phát hành. Phát hành xong đặt lại `""` |
| Phát hành thử ra nơi khác | `RELEASE_ROOT = "D:/thu_phat_hanh"` | Máy người dùng không bị ảnh hưởng. Thử xong trả lại giá trị thật |
| Không hỏi gì (chạy tự động) | `CONFIRM = False`, điền sẵn `NOTES` | Không in bảng tóm tắt, không hỏi xác nhận (mục 12.1) |
| Bản build ở thư mục khác | `BUILD_DIR = "D:/build/DucQuan"` | Thư mục phải chứa `DucQuan.exe` |
| Trường hợp hiếm (nhóm `Ít khi phải sửa`) | `SELF_TEST`, `INCLUDE_UPDATER`, `COPY_SETUP`, `CONFIG_FILE`, `KEY_FILE`, `UPDATER_EXE`, `SETUP_EXE` | Bỏ bước chạy thử, không kèm `Updater.exe`, không chép trình cài đặt, tệp nằm ngoài vị trí mặc định: xem chú thích cạnh từng thông số |

**Số phiên bản.** Số mới luôn phải **lớn hơn** `version` trong `latest.json` ở nơi phát hành. Với `VERSION = ""`, công
cụ lấy số đó tăng một ở số cuối; chưa phát hành lần nào thì tăng từ `current_version`. Số dạng bản thử (`"1.1.0b1"`)
vẫn được mọi máy nhận như bản thường, và lần kế tiếp phải ghi rõ `VERSION`.

**Màn hình khi chạy** (bản thường, `NOTES = ""`):

```text
Ghi chú phát hành (Enter để bỏ trống): Sửa lỗi in báo cáo
  Phiên bản   : 0.0.3
  Bản build   : D:\Project\Window_App_Template\output
  Nơi phát hành: \\may-chu\Chung\Releases
  Ghi chú     : Sửa lỗi in báo cáo
  Khởi động lại ngay: không
Phát hành? [y/N] y
Mật khẩu khóa ký:
{ ... nội dung latest.json vừa ghi ... }
Đã phát hành DucQuan 0.0.3
```

- **Đọc bảng tóm tắt trước khi gõ `y`:** đúng số phiên bản, đúng nơi phát hành, và `Khởi động lại ngay` là `không` trừ
  khi chủ ý ra bản vá khẩn. Gõ `y` (hoặc `c`, `có`) rồi Enter để phát hành; chỉ nhấn Enter là hủy (`Đã hủy.`).
- Sau khi nhận `y`, công cụ lần lượt: rà bản build, chạy thử `DucQuan.exe --update-self-test`, hỏi mật khẩu khóa ký,
  chép trình cài đặt và gói zip, ký, rồi ghi `latest.json` **sau cùng**. Dừng giữa chừng thì máy người dùng vẫn chỉ
  thấy bản cũ.
- **Phát hành xong, trả `VERSION` về `""` và `FORCE_RESTART` về `False`.** Quên `FORCE_RESTART = True` thì bản sau
  cũng bắt mọi máy khởi động lại.

---

## 8. Kiểm tra máy người dùng và thu hồi bản lỗi

### 8.1 Nơi phát hành đã có bản mới chưa

- **Cách A:** mở `\\may-chu\Chung\Releases\DucQuan\latest.json`, xem trường `version`.
- **Cách B:** mở `http://192.168.1.10:3838/health` hoặc trang chủ. `logs\server.log` cho biết máy nào đã tải gói.

### 8.2 Một máy người dùng đã nhận bản mới chưa

Mở PowerShell trên máy đó:

```powershell
cd "$env:LOCALAPPDATA\Programs\DucQuan"
Get-Content data\update_information.json                        # current_version là bản đang cài
Get-Content .updates\logs\updater.log -Tail 20 -Encoding UTF8   # nhật ký của Updater.exe
```

| Dòng trong `updater.log` | Ý nghĩa |
|---|---|
| `Không có bản mới (đang dùng 0.0.3, máy chủ có 0.0.3)` | Máy đã ở bản mới nhất |
| `Đã tải xong bản 0.0.3, sẽ cài khi phần mềm khởi động lại` | Đã tải ngầm xong, chờ người dùng thoát hẳn phần mềm |
| `Đã cập nhật 0.0.2 -> 0.0.3` | Đã cài xong bản mới |
| `Bản 0.0.3 hỏng, khôi phục bản 0.0.2` | Bản mới không qua bước chạy thử; máy đã quay về bản cũ |
| `Bỏ qua phiên bản 0.0.3 (đã từng lỗi)` | Máy không tải lại bản từng lỗi; hãy phát hành bản số cao hơn |
| `Kiểm tra/tải bản mới thất bại: ...` | Không đọc được nơi phát hành, hoặc chữ ký sai (mục 11.3) |

**Thử trọn một vòng** (nên làm sau lần cài đầu tiên và sau khi đổi nơi phát hành): cài một máy, phát hành thêm một
bản, mở phần mềm và chờ tới khi nhật ký có dòng `Đã tải xong bản ...` (thường trong 5 phút), rồi thoát hẳn (chuột phải
biểu tượng ở khay hệ thống → *Đóng chương trình*). Mở lại phần mềm: nhật ký phải có dòng `Đã cập nhật ...`.

### 8.3 Thu hồi bản lỗi

Không có lệnh "gỡ bản đã phát hành": máy người dùng chỉ nhận bản có số **lớn hơn**. Để thu hồi bản `0.0.3` bị lỗi:

1. Lấy lại mã nguồn của bản tốt gần nhất (hoặc sửa lỗi), rồi đóng gói lại.
2. Phát hành với số cao hơn (`0.0.4`). Cần gấp thì đặt `FORCE_RESTART = True` cho lần này.

Đừng sửa hay xóa `latest.json` bằng tay. Bản lỗi đến mức không khởi động được thì từng máy đã tự quay về bản cũ (mục
1.2). Muốn một máy quay về bản liền trước ngay: thoát hẳn phần mềm, rồi trong thư mục cài đặt chạy
`.\Updater.exe rollback --relaunch`. Máy đó sẽ không tải lại bản vừa gỡ.

---

## 9. Đổi cách, đổi địa chỉ, chuyển máy chủ

Máy đã cài chỉ biết địa chỉ `server` **cũ**. Địa chỉ mới chỉ tới được các máy đó qua một bản cập nhật, vì mỗi gói mang
theo `data/update_information.json` mới. Vì vậy phải phát hành **một bản bắc cầu ở nơi cũ** trước khi bỏ nơi cũ. Thứ tự
an toàn (ví dụ đổi từ cách A sang cách B):

1. **Dựng nơi mới** và kiểm tra nó chạy tốt (mục 5, bước 1–2 hoặc mục 6, bước 1–5).
2. **Đổi `server`** trong `data/update_information.json` sang địa chỉ mới, rồi chạy `build_exe.py` với
   `TARGET = "setup"`.
3. **Phát hành một bản ở nơi cũ** (`RELEASE_ROOT` chưa đổi). Máy nào nhận bản này thì từ đó tìm bản mới ở địa chỉ mới.
4. **Chép cả thư mục `DucQuan`** từ nơi cũ sang nơi mới, rồi đổi `RELEASE_ROOT` trong `run_publish.py` sang nơi mới. Từ
   đây chỉ phát hành ở nơi mới.
5. **Giữ nguyên nơi cũ** cho tới khi mọi máy đã nhận bản bắc cầu (kiểm tra theo mục 8.2), rồi mới gỡ.

Lưu ý:

- Chép thư mục sang nơi khác không làm hỏng chữ ký: chữ ký gắn với nội dung `latest.json`, không gắn với địa chỉ.
- **Từ A sang B trên cùng một máy chủ:** cho `RELEASE_ROOT` của `server.py` trỏ thẳng vào thư mục đang chia sẻ (ví dụ
  `"D:/Chung/Releases"`). Hai cách cùng phục vụ một thư mục, nên bỏ được việc chép ở bước 4.
- **Đổi cổng:** chép thư mục `update_server` thành một bản thứ hai, đặt `PORT` mới, cho `RELEASE_ROOT` trỏ vào thư mục
  `releases` cũ (ví dụ `"D:/update_server/releases"`) và mở cổng mới trên tường lửa. Chạy song song hai bản cho tới
  khi xong bước 5.
- **Nơi cũ đã mất** trước khi kịp phát hành bản bắc cầu: dựng lại đúng địa chỉ cũ rồi làm từ bước 3. Không dựng lại
  được thì chạy `DucQuan-Setup.exe` mới trên từng máy.
- Chỉ chuyển thư mục sang ổ đĩa hoặc máy khác mà **địa chỉ `server` không đổi**: chép thư mục, sửa `RELEASE_ROOT` là
  xong.

---

## 10. Bảo mật và khóa ký

### 10.1 Hai nửa của cặp khóa

| | Khóa bí mật | Khóa công khai |
|---|---|---|
| Tệp | `update_app/keys/private_key.pem` | `update_app/keys/public_key.txt` |
| Nằm ở | Máy phát hành và bản sao lưu, không ở đâu khác | Trong trình cài đặt và trong mọi máy đã cài |
| Dùng để | Ký `latest.json` mỗi lần phát hành | Kiểm chữ ký trước khi cài |
| Nếu lộ | Người khác phát hành được bản giả tới mọi máy | Không sao, đây là thông tin công khai |

### 10.2 Giữ và sao lưu khóa

- Luôn đặt mật khẩu cho khóa (`USE_PASSPHRASE = True`). Cất mật khẩu trong trình quản lý mật khẩu, không ghi vào tệp
  của dự án.
- Sao lưu **cả thư mục** `update_app\keys` ra ít nhất một nơi ngoài máy phát hành.
- **Không đưa `keys/` vào git:** `update_app/.gitignore` đã loại sẵn thư mục này, đừng gỡ dòng đó. Không gửi khóa qua
  email hay tin nhắn.
- Không chép khóa lên nơi phát hành hay máy chủ cập nhật. Chỉ tài khoản phát hành được ghi vào nơi phát hành.
- Mỗi phần mềm dùng một cặp khóa riêng.

### 10.3 Dự án đã có khóa ở máy khác

Chép cả thư mục `keys` từ máy cũ (hoặc bản sao lưu) vào `update_app\keys` của máy mới. **Không** chạy lại
`run_keygen.py`: khóa mới không khớp với các máy đã cài.

### 10.4 Mất khóa, quên mật khẩu, lộ khóa, đổi khóa

Khóa và mật khẩu không khôi phục được. Cách duy nhất là tạo khóa mới và **chạy lại trình cài đặt trên mọi máy một
lần**:

1. `run_keygen.py`: nếu tệp khóa cũ vẫn còn thì đặt `OVERWRITE_EXISTING_KEY = True`; chạy tệp; rồi trả về `False`.
2. `data/update_information.json`: để `public_key` là `""`.
3. `build_exe.py`: đặt `TARGET = "setup"`, chạy tệp.
4. Phát hành một bản mới (mục 7).
5. Trên **từng máy** người dùng: thoát hẳn phần mềm, chạy `DucQuan-Setup.exe` mới. Từ đó máy lại tự cập nhật.

Máy chưa chạy lại trình cài đặt sẽ từ chối mọi bản ký bằng khóa mới và đứng yên ở bản cũ. Nếu khóa bị lộ, làm ngay các
bước trên và rà lại quyền ghi vào nơi phát hành.

### 10.5 HTTP nội bộ và chữ ký

- `update_server` dùng HTTP không mã hóa. Người trong mạng có thể **xem** gói đang tải nhưng không **sửa** được mà qua
  mặt chữ ký: an toàn của cập nhật dựa vào chữ ký, không dựa vào đường truyền.
- Ai vào được mạng đều tải được gói. Vì vậy đừng để mật khẩu trong bản build (`run_audit.py` giúp rà), chỉ mở cổng
  trong mạng nội bộ và không đưa máy chủ ra Internet.
- Máy chủ chỉ cho đọc: không có đường gửi tệp lên, và chỉ trả tệp `.json`, `.sig`, `.zip`, `.exe`.

---

## 11. Xử lý sự cố

Thông báo của công cụ thường ghi luôn cách sửa, nên hãy đọc hết thông báo trước. Các bảng dưới đây gồm những trường
hợp cần giải thích thêm. Thông báo được trích nguyên văn; `...` thay cho đường dẫn hoặc phần còn lại của thông báo.

### 11.1 Trên máy phát hành

| Thông báo / hiện tượng | Nguyên nhân | Cách xử lý |
|---|---|---|
| `Chưa có môi trường ảo .venv_update. ...` | Máy này chưa làm mục 4.1 | Chạy hai lệnh trong thông báo (mục 4.1) |
| `Chưa điền RELEASE_ROOT ở đầu tệp run_publish.py.` (hoặc `BUILD_DIR`) | Thông số để trống | Điền giá trị rồi chạy lại |
| `Không thấy DucQuan.exe trong ...`; `Không thấy thư mục build ...` | Chưa đóng gói exe chính, sai `BUILD_DIR`, hoặc `exe_name` không khớp tên exe | Đóng gói (mục 4.5); kiểm tra `BUILD_DIR` và `exe_name` |
| `CONFIRM = True nhưng nơi chạy không nhận được bàn phím ...` | Chạy trong khung Output của trình soạn thảo, hoặc từ một tác vụ tự động | Chạy trong Terminal hoặc nhấp đúp tệp. Chạy tự động thì đặt `CONFIRM = False` |
| `Phiên bản 0.0.2 phải lớn hơn bản đang phát hành 0.0.3. ...` | `VERSION` ghi số không lớn hơn bản đang phát hành | Đặt `VERSION = ""` để tự tăng, hoặc ghi số lớn hơn |
| `Đã có gói ...\packages\DucQuan-0.0.3.zip` | Lần phát hành trước bị ngắt sau khi đã chép gói | Đặt `VERSION` cao hơn một số; hoặc xóa tệp zip đó nếu `latest.json` không trỏ tới nó (khi đó chưa máy nào thấy gói này) |
| `DucQuan-Setup.exe được đóng gói với cấu hình cũ: ...` | Đã đổi `server`, `app_name`, `exe_name` hoặc khóa sau khi đóng gói trình cài đặt | Chạy `build_exe.py` với `TARGET = "setup"`, rồi phát hành lại |
| `Không thấy ...\dist\Updater.exe. Đóng gói trước: ...` (hoặc `...-Setup.exe`) | Chưa đóng gói `Updater.exe` hoặc trình cài đặt | Chạy `build_exe.py` (mục 4.6) |
| `Không thấy khóa ký ...`; `Không thấy ...\keys\public_key.txt. ...` | Máy này chưa có thư mục `keys` | Chép thư mục `keys` từ máy cũ hoặc bản sao lưu (mục 10.3). Chưa từng tạo khóa: mục 4.2 |
| `Sai mật khẩu khóa ký, hoặc tệp khóa bị hỏng.` | Gõ sai mật khẩu | Chạy lại. Quên hẳn mật khẩu: mục 10.4 |
| `DỪNG PHÁT HÀNH - bản build chứa thông tin nhạy cảm: ...` | Trong bản build có tệp chứa mật khẩu hoặc khóa; thông báo liệt kê từng tệp | Sửa `assets/pyinstaller/exe_config.json` rồi đóng gói lại |
| `DỪNG PHÁT HÀNH - DucQuan.exe --update-self-test trả mã 1.` | Bản build không tự khởi động được, thường do đóng gói thiếu thư viện hoặc tài nguyên | Sửa cấu hình đóng gói, đóng gói lại. Chỉ với bản build cũ chưa hỗ trợ cờ này mới đặt `SELF_TEST = False` |
| Một đoạn `Traceback` có `PermissionError` hoặc `FileNotFoundError` | Không ghi được vào `RELEASE_ROOT`: sai đường dẫn, mất mạng, hoặc tài khoản không có quyền ghi | Mở đường dẫn đó trong File Explorer, thử tạo một tệp; sửa quyền (mục 5, bước 1) |
| `CẢNH BÁO: ... nhúng cấu hình CSDL (mật khẩu SQL) ...` | Exe có nhúng cấu hình (mục 4.4) | Không phải lỗi, công cụ vẫn chạy tiếp |
| `CẢNH BÁO: khóa đang ký khác 'public_key' trong update_information.json. ...` | Đang ký bằng khóa khác với khóa ghi trong cấu hình | Nhầm khóa: chép lại đúng thư mục `keys`. Chủ ý đổi khóa: mục 10.4 |
| `Đã có khóa tại ... Tạo khóa mới sẽ khiến các máy đã cài không nhận cập nhật nữa. ...` | Chạy `run_keygen.py` khi đã có khóa | Thường không cần tạo lại. Thật sự muốn đổi khóa: mục 10.4 |

### 11.2 Trên máy chủ `server.py`

| Thông báo / hiện tượng | Nguyên nhân | Cách xử lý |
|---|---|---|
| `Không mở được 0.0.0.0:3838 (...). Cổng có thể đang được chương trình khác dùng: ...` | Cổng đã bị chiếm, thường do một bản `server.py` khác đang chạy (dịch vụ) | Tắt bản kia, hoặc đổi `PORT` |
| `Không thấy thư mục phát hành ... Tạo thư mục đó, hoặc sửa RELEASE_ROOT ở đầu tệp.` | Thư mục `RELEASE_ROOT` chưa có; máy chủ không tự tạo | Tạo thư mục, hoặc sửa đường dẫn |
| `PORT = '3838' không hợp lệ: phải là số nguyên từ 1 đến 65535, ví dụ 3838.` | Viết số trong nháy | Bỏ nháy: `PORT = 3838` |
| `Không ghi được nhật ký vào ...` | Tài khoản chạy máy chủ không ghi được vào `LOG_DIR` | Máy chủ vẫn chạy nhưng không có nhật ký: sửa quyền, hoặc đổi `LOG_DIR` |
| `/health` mở được trên máy chủ, máy khác không mở được | Tường lửa chưa mở cổng, hoặc `HOST = "127.0.0.1"` | Làm mục 6, bước 4; đặt `HOST = "0.0.0.0"` |
| Trang chủ ghi `Chưa phát hành phần mềm nào.` | `RELEASE_ROOT` của máy chủ và của `run_publish.py` không cùng một thư mục | Sửa cho hai bên trỏ cùng một thư mục (mục 6, bước 7) |

### 11.3 Trên máy người dùng và trình cài đặt

| Thông báo / hiện tượng | Nguyên nhân | Cách xử lý |
|---|---|---|
| `KHÔNG CÀI ĐƯỢC: Không kết nối được ...` hoặc `Không đọc được ...` | Máy không tới được nơi phát hành: sai địa chỉ, tường lửa, máy chủ tắt, không có quyền đọc | Mở địa chỉ đó bằng trình duyệt hoặc File Explorer trên chính máy ấy (mục 5, bước 2; mục 6, bước 4) |
| `Máy chủ trả lỗi HTTP 404 cho ...` | Chưa phát hành lần nào, hoặc `app_name` khác tên thư mục ở nơi phát hành | Phát hành trước (mục 7); kiểm tra `app_name` |
| `Chữ ký bản kê khai KHÔNG hợp lệ` | `latest.json` bị sửa tay, hoặc bản được ký bằng khóa khác với khóa trong máy | Không sửa tay tệp ở nơi phát hành; phát hành lại. Đã đổi khóa: mục 10.4 |
| `Thiếu chữ ký latest.json.sig` | Tệp chữ ký bị xóa hoặc chép thiếu | Chép đủ cả thư mục, hoặc phát hành lại |
| `Chưa cấu hình 'public_key' - từ chối cài gói không ký ...` | Máy được cài bằng cách chép tay thư mục build, không qua trình cài đặt | Cài lại bằng `DucQuan-Setup.exe` |
| `DucQuan.exe đang chạy. Hãy đóng hẳn phần mềm ...` | Phần mềm còn chạy dưới khay hệ thống | Chuột phải biểu tượng ở khay → *Đóng chương trình*, rồi chạy lại trình cài đặt |
| Máy không lên bản mới; `updater.log` có `Đã tải xong bản ...` | Người dùng chưa thoát hẳn phần mềm (nút X chỉ thu xuống khay) | Thoát hẳn rồi mở lại. Cần gấp: phát hành bản vá khẩn |
| Máy không lên bản mới; `updater.log` không có dòng mới | Cập nhật tự động đang tắt: `app_name` khác `APP_NAME_SYSTEM`, `server` trống, hoặc thiếu `Updater.exe` cạnh exe | Sửa cấu hình, đóng gói và phát hành lại, rồi cài lại máy đó bằng trình cài đặt |

---

## 12. Phụ lục

### 12.1 Dành cho tự động hóa

Chạy không có người trông (tác vụ hẹn giờ, CI): đặt `CONFIRM = False`, điền `NOTES`, đưa mật khẩu khóa vào biến môi
trường `UPDATE_KEY_PASSPHRASE`, và thêm cờ `--no-pause` để tệp không chờ nhấn Enter:

```powershell
$env:UPDATE_KEY_PASSPHRASE = "<mật khẩu khóa ký>"
python update_app\run_publish.py --no-pause
```

Mã thoát `0` là đã phát hành; khác `0` là chưa. Cờ `--no-pause` dùng được với mọi tệp `run_*.py` và `build_exe.py`.

Các tệp `run_*.py` chỉ là lớp vỏ gọi công cụ trong `update_app/tools/`. Những công cụ đó vẫn nhận tham số dòng lệnh
cho kịch bản tự động. Xem danh sách tham số bằng `--help`, chạy trong thư mục `update_app`:

```powershell
.venv_update\Scripts\python tools\publish.py --help
.venv_update\Scripts\python tools\keygen.py --help
```

Tham số gõ thêm sau tên tệp `run_publish.py` được chuyển cho `tools/publish.py` và thắng thông số ở đầu tệp.
`tools/audit.py` chỉ nhận một tham số là thư mục build. `server.py` không nhận tham số nào.

### 12.2 Bảng tra nhanh

| Tệp / thư mục | Vai trò |
|---|---|
| `data/update_information.json` | `server`, `app_name`, `exe_name`, `current_version`, `public_key` |
| `update_app/run_keygen.py` | Tạo cặp khóa ký (một lần) |
| `update_app/build_exe.py` | Đóng gói `Updater.exe` và `<app_name>-Setup.exe` vào `update_app/dist` |
| `update_app/run_audit.py` | Rà bản build trước khi phát hành |
| `update_app/run_publish.py` | Phát hành một phiên bản |
| `update_app/keys/` | Khóa ký. Không đưa vào git, phải sao lưu |
| `update_app/.venv_update/` | Môi trường ảo của các công cụ |
| `update_server/server.py` | Máy chủ HTTP (cách B) |
| `<nơi phát hành>/<app_name>/` | `latest.json`, `latest.json.sig`, `packages/`, `history/`, `<app_name>-Setup.exe` |
| `%LOCALAPPDATA%\Programs\<app_name>\` | Thư mục cài đặt trên máy người dùng; nhật ký ở `.updates\logs\updater.log` |

### 12.3 Tài liệu liên quan

- [HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md](HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md): đóng gói, phát hành, cài đặt máy người dùng.
- [HUONG_DAN_CAP_NHAT_PHAN_MEM.md](HUONG_DAN_CAP_NHAT_PHAN_MEM.md): cơ chế cập nhật bên trong phần mềm.
- [HUONG_DAN_KHOA_BI_MAT.md](HUONG_DAN_KHOA_BI_MAT.md): nhúng cấu hình và khóa bí mật vào exe.
- [16d_phat_hanh_va_may_chu_cap_nhat.md](giai_thich_ma_nguon/16d_phat_hanh_va_may_chu_cap_nhat.md): giải thích mã nguồn
  của công cụ phát hành và máy chủ.
- [update_server/README.md](../update_server/README.md): tóm tắt máy chủ cập nhật.
