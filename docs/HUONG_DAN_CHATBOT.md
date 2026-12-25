# Hướng dẫn kết nối trang "Trò chuyện" với máy chủ Chatbot

Dành cho người triển khai / IT. Phần mềm là *app*, máy chạy dự án `AI_chatbot` là *máy chủ Chatbot*.

## 1. Đổi máy chủ Chatbot

**Trên app chỉ sửa một dòng**, rồi đóng hẳn app (cả biểu tượng ở khay hệ thống) và mở lại:

```ini
CHATBOT_API_URL=http://172.16.34.250:8090
```

Không phải sửa mã nguồn, không phải đóng gói lại. Dòng này đặt ở đâu:

| Trường hợp | Đặt ở |
|---|---|
| Chạy mã nguồn | Tệp `.env` ở thư mục gốc dự án (mẫu: [.env.example](../.env.example)) |
| Máy người dùng, sửa từng máy | Tệp `%APPDATA%\DucQuan\.env` (chưa có thì tạo mới, chỉ cần một dòng trên) |
| Nhiều máy cùng lúc | Biến môi trường Windows, đặt bằng Group Policy hoặc PowerShell quản trị: `setx /M CHATBOT_API_URL "http://172.16.34.250:8090"` |

- Có ở nhiều nơi thì lấy theo thứ tự: biến môi trường Windows → `.env` cạnh tệp exe → `.env` trong `%APPDATA%\DucQuan`.
- Đừng đặt `.env` cạnh tệp exe trên máy người dùng: thư mục cài đặt được thay mới mỗi lần cập nhật phần mềm.
- Nên xin IT một **tên máy** cố định (ví dụ `http://chatbot:8090`). Lần sau đổi máy chủ chỉ cần trỏ tên đó sang IP mới, không phải sửa máy nào.

Cách ghi địa chỉ: thiếu `http://`, thừa dấu `/`, `/api/v1` hoặc `/docs` ở cuối đều được tự sửa. Chatbot chạy sau HTTPS thì ghi `https://...`.

## 2. Kiểm tra sau khi đổi

1. Thử địa chỉ, không cần đăng nhập (chạy trong thư mục dự án, đã bật môi trường ảo):

   ```powershell
   cd src
   python -m services.chatbot_client
   ```

   Đúng thì hiện `[ OK ] Máy chủ Chatbot trả lời`. Trên máy người dùng không có mã nguồn: mở `http://<máy chủ>:8090/api/v1/health` bằng trình duyệt, phải thấy `"ok":true`.
2. Mở app, đăng nhập, vào trang **Trò chuyện**: góc dưới bên trái phải hiện chấm xanh **Đã kết nối**. Gửi thử một câu.

## 3. Máy chủ mới cần có gì

Làm một lần khi dựng máy chủ, trong `.env` của `AI_chatbot`:

| Cấu hình | Vì sao |
|---|---|
| `API_AUTH_MODE=app_session` | Nhận diện người dùng bằng tài khoản của app |
| `CHAT_STORE_ENABLED=true`, `CHAT_DB_SERVER`, `CHAT_DB_NAME` | Lưu hội thoại. Trỏ **cùng CSDL với máy chủ cũ** thì mọi người vẫn thấy hội thoại cũ |
| `APP_AUTH_SERVER`, `APP_AUTH_DB`, `APP_AUTH_USER`, `APP_AUTH_PASSWORD` | Kết nối tới CSDL của **app** để tra token |
| `APP_AUTH_METHOD=procedure` | Tra token bằng procedure (mục 4) |
| `APP_AUTH_OWNER_PREFIX=app:` | Giữ nguyên như máy chủ cũ, nếu khác thì mọi người không thấy hội thoại cũ của mình |

Sau đó:

1. Chạy `chatbot check`: dòng "Xác thực app desktop" và "Lưu hội thoại" phải `[ OK ]`.
2. Chạy API cho máy khác gọi được: `chatbot api --host 0.0.0.0 --port 8090`.
3. Mở tường lửa cổng 8090 trên máy chủ.

Chi tiết từng bước: `AI_chatbot\docs\HUONG_DAN.md`, mục 5 (app desktop) và mục 6 (triển khai, tường lửa, tự chạy khi khởi động).

## 4. Tra token bằng procedure

Khi app gọi Chatbot, nó gửi kèm token đăng nhập. Chatbot băm token rồi gọi `dbo.usp_Chatbot_ResolveSession` trong CSDL của app để biết đó là ai. So với cách cũ (`query`: SELECT thẳng hai bảng), login của Chatbot không cần quyền đọc bảng `Users`; và khi app đổi cách lưu phiên thì chỉ sửa procedure, không phải sửa Chatbot.

Cài đặt một lần **cho mỗi CSDL của app** (đổi máy chủ Chatbot thì không phải làm lại). Người chạy cần quyền `db_owner`:

1. Mở bằng SSMS, chọn đúng CSDL của app, sửa `@DatabaseName` ở đầu mỗi tệp thành tên CSDL đó, rồi F5 theo thứ tự:
   - [40_table_app_schema_migrations.sql](database/40_table_app_schema_migrations.sql)
   - [41_proc_chatbot_resolve_session.sql](database/41_proc_chatbot_resolve_session.sql)
2. (Khuyên dùng) Chạy `AI_chatbot\scripts\sql\03_app_auth_login.sql` để tạo login riêng `chatbot_auth`, chỉ có quyền chạy procedure này. Điền login và mật khẩu đó vào `APP_AUTH_USER`, `APP_AUTH_PASSWORD`.
3. Trong `.env` của Chatbot đặt `APP_AUTH_METHOD=procedure`, khởi động lại API, chạy `chatbot check`: phải thấy `cách tra=procedure`.

**Làm đúng thứ tự**: đổi sang `procedure` khi CSDL chưa có procedure thì mọi người gặp lỗi 503. Cần quay lại tạm thời thì đặt `APP_AUTH_METHOD=query` và khởi động lại API.

## 5. Xử lý lỗi

Lỗi hiện ở thanh thông báo trong trang Trò chuyện. Khi mất kết nối, app tự thử lại sau 10, 20, 40 rồi mỗi 60 giây trong lúc trang đang mở.

| App hiện | Cách xử lý |
|---|---|
| Chưa cấu hình / không hợp lệ `CHATBOT_API_URL` | Sửa địa chỉ (mục 1), mở lại app |
| Không kết nối được máy chủ Chatbot tại ... | API chưa chạy, sai IP/cổng, hoặc tường lửa chặn. Thử mục 2 bước 1 ngay trên máy đó |
| ... có phản hồi nhưng không phải API Chatbot | Sai cổng, hoặc máy đó đang chạy dịch vụ khác |
| Máy chủ Chatbot chuyển hướng sang ... | Điền thẳng địa chỉ mới được nêu trong thông báo |
| Chưa bật đăng nhập bằng tài khoản của app | Đặt `API_AUTH_MODE=app_session` ở máy chủ, khởi động lại API |
| Chưa bật lưu hội thoại | Đặt `CHAT_STORE_ENABLED=true` ở máy chủ, khởi động lại API |
| Phiên đăng nhập đã hết hạn hoặc bị thu hồi | Bấm **Đăng xuất** rồi đăng nhập lại. Nếu *mọi người* đều gặp: `APP_AUTH_SERVER`/`APP_AUTH_DB` ở máy chủ đang trỏ nhầm CSDL |
| Tạm thời không phục vụ được: ... chưa có procedure | Chạy tệp 40 và 41 (mục 4) |
| Tạm thời không phục vụ được: ... chưa có quyền | Chạy `03_app_auth_login.sql`, hoặc cấp quyền EXECUTE cho login đang dùng |
| Chatbot ngắt kết nối trước khi trả lời xong | Máy chủ vừa khởi động lại hoặc rớt mạng. Phần đã nhận được giữ lại, bấm **Thử lại** |
| Chatbot ngừng gửi dữ liệu quá lâu | Câu hỏi nặng hoặc máy chủ quá tải. Có thể tăng `CHATBOT_TIMEOUT` (giây, mặc định 300) cạnh dòng `CHATBOT_API_URL` |
| Chatbot gặp lỗi nội bộ / khi trả lời | Xem `logs\<ngày>\api.log` trên máy chủ Chatbot |

## 6. Dành cho lập trình viên: thay bằng một chatbot khác

Máy chủ không phải `AI_chatbot` vẫn dùng được nếu có đủ các endpoint dưới đây; khi đó cũng chỉ đổi `CHATBOT_API_URL`. Mọi lệnh gọi (trừ `/health`) có header `Authorization: Bearer <token đăng nhập của app>`.

| Lệnh gọi (sau `/api/v1`) | Trả về |
|---|---|
| `GET /health` | `{"ok": true, "chat_store": true, "collection": "..."}` |
| `GET /me` | `{"mode": "app_session", "admin_view": false, "user": {"user_id", "name", "email", "owner"}}` |
| `GET /conversations?limit=` | `{"items": [{"id", "title", "last_activity_at", "is_active"}]}` |
| `POST /conversations` `{"title", "channel"}` | cuộc trò chuyện mới, có `id` |
| `GET /conversations/{id}?last_turns=` | `{"conversation": {...}, "messages": [{"turn", "role", "content", "created_at", "sources", "warnings"}]}` |
| `PATCH /conversations/{id}` `{"title"}` | cuộc trò chuyện sau khi đổi tên |
| `POST /conversations/{id}/disable` `{"reason"}` | cuộc trò chuyện đã lưu trữ |
| `POST /conversations/{id}/messages` `{"question", "stream": true}` | luồng Server-Sent Events, xem bên dưới |

Các sự kiện trong luồng trả lời, mỗi sự kiện kèm một dòng JSON:

| Sự kiện | Dữ liệu | App làm gì |
|---|---|---|
| `status` | `{"text"}` | Hiện việc Chatbot đang làm |
| `delta` | `{"text"}` | Nối thêm chữ |
| `reset` | `{"text"}` | Thay toàn bộ phần đã hiện |
| `done` | `{"answer", "sources", "warnings"}` | Kết thúc. **Bắt buộc có**, thiếu thì app báo câu trả lời bị ngắt |
| `error` | `{"status", "detail"}` | Báo lỗi, cho thử lại |

Mã lỗi HTTP app hiểu: 401 (đăng nhập lại), 404 (không có cuộc này), 410 (đã lưu trữ), 429/502/503/504 (thử lại sau). Nội dung lỗi đặt trong `{"detail": "..."}`.

Mã nguồn liên quan:

- [src/services/chatbot_client.py](../src/services/chatbot_client.py): gọi API, đổi lỗi thành thông báo. API khác cấu trúc trên thì chỉ sửa tệp này.
- [src/gui/chat_window.py](../src/gui/chat_window.py), [src/gui/chat_widgets.py](../src/gui/chat_widgets.py), [src/gui/markdown_view.py](../src/gui/markdown_view.py): giao diện.
- Kiểm thử (không cần máy chủ thật): `python -m unittest tests.test_chatbot_client tests.test_gui_chat`.
