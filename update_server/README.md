# Máy chủ cập nhật

`server.py` cho các máy trong mạng nội bộ **tải** bản phát hành của phần mềm qua HTTP. Đây là "cách B" trong
[hướng dẫn cập nhật tự động](../docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md).

- Chỉ đọc: không nhận tệp gửi lên, chỉ trả tệp `.json`, `.sig`, `.zip`, `.exe`.
- Chỉ dùng thư viện có sẵn của Python 3.9 trở lên: chép riêng thư mục này sang máy chủ là chạy được.
- Một máy chủ phục vụ được nhiều phần mềm, mỗi phần mềm một thư mục con trong `releases/`.

## Cách chạy

Mở `server.py`, sửa khối `THÔNG SỐ MÁY CHỦ` ở đầu tệp nếu cần, lưu lại, rồi chạy tệp: nhấp đúp, bấm nút Run của trình
soạn thảo, hoặc gõ lệnh dưới đây. Không có tham số dòng lệnh.

```powershell
python server.py
```

| Thông số | Mặc định | Ý nghĩa |
|---|---|---|
| `HOST` | `"0.0.0.0"` | Địa chỉ lắng nghe. `"0.0.0.0"`: mọi máy trong mạng vào được. `"127.0.0.1"`: chỉ chính máy này (chạy thử) |
| `PORT` | `3838` | Cổng HTTP. Đổi cổng thì đổi cả `server` của phần mềm và mở cổng mới trên tường lửa |
| `RELEASE_ROOT` | `"releases"` | Thư mục chứa các bản phát hành: chính là thư mục mà `RELEASE_ROOT` trong `update_app/run_publish.py` trỏ tới |
| `LOG_DIR` | `"logs"` | Thư mục ghi nhật ký `server.log` |

Đường dẫn tương đối tính từ thư mục chứa `server.py`; cũng có thể ghi đường dẫn đầy đủ, ví dụ `"D:/releases"`. Thông
số sai thì máy chủ không chạy mà báo tên thông số cần sửa. Chạy được thì máy chủ in địa chỉ để điền vào `server` trong
`data/update_information.json` của phần mềm:

```text
Thư mục phát hành: D:\update_server\releases
  DucQuan 0.0.2
Điền một trong các địa chỉ sau vào "server" trong data/update_information.json:
  http://192.168.1.10:3838
Dừng máy chủ: Ctrl+C
```

## Địa chỉ và thư mục

| Địa chỉ | Trả về |
|---|---|
| `/` | Trang "Phần mềm đang phát hành": tên, phiên bản, giờ phát hành, ghi chú, liên kết tải trình cài đặt |
| `/health` | Trạng thái dạng JSON, ví dụ `{"status": "ok", "apps": {"DucQuan": "0.0.2"}}` |
| `/<app_name>/latest.json`, `/<app_name>/packages/...` | Tệp mà `Updater.exe` và trình cài đặt đọc |

- `releases/`: các bản phát hành, do `update_app/run_publish.py` ghi vào (`<app_name>/latest.json`, `latest.json.sig`,
  `<app_name>-Setup.exe`, `packages/`, `history/`). Thư mục này phải có sẵn, máy chủ không tự tạo.
- `logs/server.log`: máy nào tải gì, lúc nào. Tự xoay vòng 5 tệp, mỗi tệp 2 MB.

## Chạy như dịch vụ

Dùng Task Scheduler (kích hoạt *At startup*) hoặc NSSM. Chương trình là `python.exe`, tham số **chỉ là đường dẫn
`server.py`**, ví dụ `"D:\update_server\server.py"`. Hướng dẫn từng bước, kèm mở tường lửa và cách công cụ phát hành
ghi vào `releases/`: [docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md](../docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md), mục 6.

## Lưu ý

- **Không sửa tay `latest.json`** hay tệp nào trong `releases/`: chữ ký sẽ không còn khớp và mọi máy từ chối bản đó.
- Máy chủ dùng HTTP không mã hóa nên chỉ dùng trong mạng nội bộ; máy người dùng tự kiểm chữ ký Ed25519 của mỗi bản.
- Không để khóa ký (`update_app/keys`) trên máy chủ.
