"""
Trình cập nhật tự động (Updater.exe) cho phần mềm Window_App_Template.

Nguyên tắc: người dùng KHÔNG phải thao tác gì.
- Phần mềm chính gọi `Updater.exe stage` chạy ngầm: tải gói mới về và kiểm tra chữ ký.
- Khi phần mềm thoát (hoặc lúc khởi động nếu đã có gói chờ), nó gọi `Updater.exe apply`:
  chờ phần mềm tắt hẳn, thay tệp, ghi nhật ký để khôi phục nếu lỗi, rồi mở lại phần mềm.

Xem README.md của thư mục update_app để biết kế hoạch triển khai đầy đủ.
"""
__version__ = "1.0.0"
