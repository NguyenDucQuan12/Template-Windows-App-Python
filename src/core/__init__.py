"""
Hạ tầng dùng chung của ứng dụng (không chứa nghiệp vụ, không chứa giao diện cụ thể).

- core.paths         : xác định thư mục tài nguyên / cài đặt / dữ liệu, không phụ thuộc CWD.
- core.ui_dispatcher : đưa lời gọi từ luồng nền về luồng giao diện một cách an toàn.
- core.background    : chạy tác vụ nền và trả kết quả về luồng giao diện.
- core.context       : gói các dịch vụ dùng chung để truyền cho các trang giao diện.
"""
