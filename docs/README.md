# Tài liệu dự án

| Tài liệu | Dành cho | Nội dung |
|---|---|---|
| [database/README.md](database/README.md) | Người tạo/quản trị CSDL | Các script SQL tạo CSDL gốc (bảng tài khoản, procedure, login, phân quyền), chạy bằng SSMS; tham số khai báo bằng `DECLARE` ở đầu mỗi tệp |
| [HUONG_DAN_CO_SO_DU_LIEU.md](HUONG_DAN_CO_SO_DU_LIEU.md) | Lập trình viên / DBA | Cấu trúc CSDL, sơ đồ quan hệ, luồng đăng nhập/phiên/OTP, bản đồ thủ tục |
| [HUONG_DAN_MAY_CHU_CAP_NHAT.md](HUONG_DAN_MAY_CHU_CAP_NHAT.md) | Người phát hành / IT (làm lần đầu) | Từng bước: khóa ký là gì, tạo và giữ khóa, đưa bản cập nhật qua thư mục chung hoặc máy chủ nhỏ `update_server`, lỗi thường gặp |
| [HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md](HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md) | Người phát hành / IT cài máy | Chi tiết phát hành theo cách "sửa thông số ở đầu tệp rồi chạy": `run_keygen.py`, `build_exe.py`, `run_audit.py`, `run_publish.py` (bảng thông số, tự tăng phiên bản, bản vá khẩn, ví dụ theo tình huống) và cài lần đầu bằng `DucQuan-Setup.exe`; lỗi thường gặp |
| [HUONG_DAN_CAP_NHAT_PHAN_MEM.md](HUONG_DAN_CAP_NHAT_PHAN_MEM.md) | Người đóng gói / phát hành | Thiết lập khóa ký và nơi phát hành, quy trình ra phiên bản mới, bản vá khẩn, thu hồi bản lỗi, cài lần đầu, xử lý sự cố |
| [HUONG_DAN_KHOA_BI_MAT.md](HUONG_DAN_KHOA_BI_MAT.md) | Lập trình viên / IT | Tích hợp khóa bí mật (mật khẩu SQL Server, Gmail, API key) để người dùng không cần biết: nhúng vào exe bằng `tools/embed_db_config.py`, `tools/embed_secrets.py` hoặc cấp cho từng máy; thêm một khóa mới |
| [HUONG_DAN_GUI_EMAIL.md](HUONG_DAN_GUI_EMAIL.md) | Người triển khai / quản trị | Cấp thông tin gửi email cho máy người dùng mà không dùng `.env` và không lộ mật khẩu: máy chủ mail nội bộ, SQL Server Database Mail, nhúng vào exe |
| [HUONG_DAN_CHATBOT.md](HUONG_DAN_CHATBOT.md) | Người triển khai / IT | Trang "Trò chuyện": đổi máy chủ Chatbot bằng một dòng `CHATBOT_API_URL`, kiểm tra kết nối, tra token bằng procedure, bảng xử lý lỗi |
| [HUONG_DAN_THONG_BAO.md](HUONG_DAN_THONG_BAO.md) | Lập trình viên | Chuông thông báo trên thanh trên cùng: báo cho người dùng từ mã của bạn, gửi cho tài khoản khác, thông báo được lưu vào CSDL tối đa 30 ngày, các thông báo phần mềm tự tạo (đã cập nhật phiên bản mới, tài khoản chờ kích hoạt, thiết bị mới...), kết nối Notification Server |
| [HUONG_DAN_PHIEN_DANG_NHAP.md](HUONG_DAN_PHIEN_DANG_NHAP.md) | Quản trị viên phần mềm / người triển khai | Khung "Phiên đăng nhập" ở trang chủ: ai đang đăng nhập ở máy nào, lịch sử đăng nhập, đăng xuất từ xa có tác dụng sau vài giây, bật cột "đang mở phần mềm" bằng `07_table_auth_session_activity.sql` |
| [HUONG_DAN_THEM_TRANG_DIEU_HUONG.md](HUONG_DAN_THEM_TRANG_DIEU_HUONG.md) | Lập trình viên | Thêm một mục điều hướng (trang) mới, có hình minh họa và mã mẫu |
| [giai_thich_ma_nguon/README.md](giai_thich_ma_nguon/README.md) | Lập trình viên | Giải thích mã nguồn từng dòng, theo từng tệp |
| [../update_app/README.md](../update_app/README.md) | Người sửa mã Updater | Cấu trúc mã nguồn `Updater.exe`, lệnh, cơ chế an toàn |
| [HUONG_DAN_CLAUDE.md](HUONG_DAN_CLAUDE.md) | Người làm việc với Claude | Cài skill, prompt mẫu, quy trình test, cập nhật skill |
| [BAO_CAO_RA_SOAT_LOI_VAN_HANH.md](BAO_CAO_RA_SOAT_LOI_VAN_HANH.md) | Chủ dự án | Kết quả rà soát lỗi có thể xảy ra khi vận hành: đã sửa, chưa sửa, cần theo dõi |
| [../README.md](../README.md) | Lập trình viên | Tổng quan phần mềm, môi trường ảo, thêm trang, lập lịch, cấu hình kết nối, DPI, email, giám sát SQL |

Thứ tự đọc khi mới nhận dự án:

1. `README.md` mục "Lập trình phần mềm với Python" → tạo môi trường ảo, chạy `python src/main.py`.
2. `docs/database/README.md` → tạo CSDL trên SQL Server bằng SSMS.
3. `docs/HUONG_DAN_MAY_CHU_CAP_NHAT.md` → lần đầu đưa phần mềm tới người dùng;
   `docs/HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md` → chi tiết thông số phát hành và cài máy mới;
   `docs/HUONG_DAN_CAP_NHAT_PHAN_MEM.md` → cơ chế cập nhật, thu hồi bản lỗi, xử lý sự cố.
4. `docs/HUONG_DAN_CLAUDE.md` → khi dùng Claude để thêm chức năng.
