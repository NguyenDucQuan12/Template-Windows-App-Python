# Phần mềm Windows Python (CustomTkinter + SQL Server)

<!-- Tệp này được Claude Code nạp ở MỌI phiên: giữ thật ngắn. Chi tiết nằm trong skill bên dưới. -->

- Mọi việc tạo app, thêm trang, nghiệp vụ, bảng CSDL, test: làm theo skill `python-windows-app-template`
  (`.claude/skills/python-windows-app-template/SKILL.md`). Không đọc lại toàn bộ dự án; chỉ đọc đúng tệp cần sửa.
- Chạy app: `python src/main.py` trong môi trường ảo `.venv_source`.
- Trước khi báo xong: `python .claude/skills/python-windows-app-template/scripts/run_checks.py`.
- Không sửa/xóa bảng có sẵn (`Users`, `UserProfiles`, `AuthSessions`, `AuthSessionActivity`, `UserOTP`, `UserExternalLogin`,
  `UserNotifications`); bảng mới theo `references/database.md` của skill và phải qua `check_sql_conflicts.py`.
- Không đưa `.env`, `database.json`, `email.json` hay mật khẩu vào git.
- Trả lời và viết chú thích bằng tiếng Việt.
