# Máy chủ cập nhật

Cho các máy trong mạng nội bộ tải bản phát hành qua HTTP. Chỉ cần Python 3.9 trở lên, không phải cài thêm thư viện;
chép riêng thư mục này sang máy chủ là chạy được.

```powershell
python server.py                                  # theo server_settings.json
python server.py --port 8080 --root D:\releases   # tham số dòng lệnh thắng tệp cài đặt
```

| Địa chỉ | Trả về |
|---|---|
| `/` | Danh sách phần mềm, phiên bản và link tải trình cài đặt |
| `/health` | Trạng thái máy chủ dạng JSON |
| `/<app_name>/latest.json`, `/<app_name>/packages/...` | Tệp mà `Updater.exe` và trình cài đặt đọc |

- `releases/`: các bản phát hành, do `update_app/run_publish.py` ghi vào. Đừng sửa tay `latest.json`: chữ ký sẽ không còn khớp.
- `logs/server.log`: nhật ký tải, tự xoay vòng.

Mở tường lửa, tự chạy khi khởi động máy và điền địa chỉ vào phần mềm: xem
[docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md](../docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md).
