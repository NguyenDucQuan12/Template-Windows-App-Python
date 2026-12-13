# Tài liệu dự án

| Tài liệu | Dành cho | Nội dung |
|---|---|---|
| [database/README.md](database/README.md) | Người tạo/quản trị CSDL | Các script SQL tạo CSDL gốc (bảng tài khoản, procedure, login, phân quyền), chạy bằng SSMS; tham số khai báo bằng `DECLARE` ở đầu mỗi tệp |
| [HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md](HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md) | Người phát hành / IT cài máy | Giải thích chi tiết `publish.py` (phát hành không cần gõ tham số với `publish_settings.json` + `publish.cmd`, tự tăng phiên bản) và cài lần đầu bằng `install.cmd`/`install.ps1`; lỗi thường gặp |
| [HUONG_DAN_CAP_NHAT_PHAN_MEM.md](HUONG_DAN_CAP_NHAT_PHAN_MEM.md) | Người đóng gói / phát hành | Thiết lập khóa ký và nơi phát hành, quy trình ra phiên bản mới, bản vá khẩn, thu hồi bản lỗi, cài lần đầu, xử lý sự cố |
| [HUONG_DAN_GUI_EMAIL.md](HUONG_DAN_GUI_EMAIL.md) | Người triển khai / quản trị | Cấp thông tin gửi email cho máy người dùng mà không dùng `.env` và không lộ mật khẩu: máy chủ mail nội bộ, SQL Server Database Mail, nhúng vào exe |
| [../update_app/README.md](../update_app/README.md) | Người sửa mã Updater | Cấu trúc mã nguồn `Updater.exe`, lệnh, cơ chế an toàn |
| [HUONG_DAN_CLAUDE.md](HUONG_DAN_CLAUDE.md) | Người làm việc với Claude | Cài skill, prompt mẫu, quy trình test, cập nhật skill |
| [../README.md](../README.md) | Lập trình viên | Tổng quan phần mềm, môi trường ảo, thêm trang, lập lịch, cấu hình kết nối, DPI, email, giám sát SQL |

Thứ tự đọc khi mới nhận dự án:

1. `README.md` mục "Lập trình phần mềm với Python" → tạo môi trường ảo, chạy `python src/main.py`.
2. `docs/database/README.md` → tạo CSDL trên SQL Server bằng SSMS.
3. `docs/HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md` → khi cần đưa phần mềm tới người dùng (phát hành + cài máy mới);
   `docs/HUONG_DAN_CAP_NHAT_PHAN_MEM.md` → cơ chế cập nhật, thu hồi bản lỗi, xử lý sự cố.
4. `docs/HUONG_DAN_CLAUDE.md` → khi dùng Claude để thêm chức năng.
