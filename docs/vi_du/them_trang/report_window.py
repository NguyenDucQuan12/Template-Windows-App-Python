"""
Trang "Báo cáo" - VÍ DỤ MẪU của tài liệu docs/HUONG_DAN_THEM_TRANG_DIEU_HUONG.md.

Trang thống kê số tài khoản theo quyền hạn. Nó đủ nhỏ để đọc trong vài phút nhưng dùng đúng các quy ước
mà mọi trang thật cần:
  - kế thừa gui.base_page.BasePage;
  - gọi cơ sở dữ liệu ở LUỒNG NỀN bằng self.run_async(), nhận kết quả trên luồng giao diện;
  - bảng tạo bằng gui.widgets.create_table(), đổ dữ liệu bằng replace_rows();
  - hộp thoại dùng self.show_error() thay cho tkinter.messagebox.

Cách dùng: chép tệp này vào src/gui/report_window.py rồi làm theo tài liệu.
"""
import logging
from collections import Counter

import customtkinter as ctk

from gui.base_page import BasePage
from gui.widgets import create_table, replace_rows

logger = logging.getLogger(__name__)

NO_ROLE_TEXT = "(chưa có quyền)"


def count_by_role(rows):
    """
    Đếm tài khoản theo quyền hạn.

    rows: các dòng `data` của MyDatabase.get_information_all_user(), mỗi dòng là một tuple theo thứ tự
          (UserId, UserName, Email, IsActivate, ActivatedAt, Privilege, AuthVersion).
    Trả về danh sách (quyền, tổng số, số đang hoạt động), xếp theo tên quyền.
    """
    total, active = Counter(), Counter()
    for _user_id, _name, _email, is_active, _activated_at, role, *_rest in rows:
        role = role or NO_ROLE_TEXT
        total[role] += 1
        if is_active:
            active[role] += 1
    return [(role, total[role], active[role]) for role in sorted(total)]


class ReportPage(BasePage):
    """Trang báo cáo: số tài khoản theo quyền hạn."""

    def __init__(self, parent, database_service, app_context=None):
        super().__init__(parent, database_service, app_context=app_context)
        self._loaded = False

        # Trang chiếm trọn vùng bên phải: cột 0 giãn ngang, hàng 1 (bảng) giãn dọc
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Hàng 0: tiêu đề, dòng trạng thái và nút tải lại
        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))
        ctk.CTkLabel(toolbar, text="Số tài khoản theo quyền hạn",
                     font=ctk.CTkFont(size=18, weight="bold")).pack(side="left")
        self.reload_button = ctk.CTkButton(toolbar, text="Tải lại", width=100, command=self.reload)
        self.reload_button.pack(side="right")
        self.status_label = ctk.CTkLabel(toolbar, text="", text_color=("gray40", "gray65"))
        self.status_label.pack(side="right", padx=12)

        # Hàng 1: bảng kết quả
        table_frame = ctk.CTkFrame(self)
        table_frame.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 16))
        table_frame.grid_columnconfigure(0, weight=1)
        table_frame.grid_rowconfigure(0, weight=1)
        self.tree, scrollbar = create_table(table_frame, [
            ("role", "Quyền hạn", 260, "w"),
            ("total", "Số tài khoản", 160, "e"),
            ("active", "Đang hoạt động", 160, "e"),
        ])
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=8)
        scrollbar.grid(row=0, column=1, sticky="ns", padx=(0, 8), pady=8)

    def on_show(self) -> None:
        """Mỗi lần người dùng mở trang: lần đầu thì tải dữ liệu, các lần sau giữ nguyên bảng."""
        if not self._loaded:
            self.reload()

    def reload(self) -> None:
        """Tải lại dữ liệu. Truy vấn chạy ở luồng nền nên cửa sổ không bị đứng."""
        self.reload_button.configure(state="disabled")
        self.status_label.configure(text="Đang tải...")
        self.run_async(
            self.db.get_information_all_user,       # chạy trong luồng nền
            on_success=self._show_result,           # ba hàm dưới chạy trên luồng giao diện
            on_error=self._show_failure,
            on_done=lambda: self.reload_button.configure(state="normal"),
        )

    def _show_result(self, result: dict) -> None:
        """Nhận dict chuẩn của services.database_service ({'success', 'message', 'data', ...})."""
        if not result.get("success"):
            self.status_label.configure(text="")
            self.show_error("Báo cáo", result.get("message") or "Không tải được dữ liệu.")
            return
        rows = count_by_role(result.get("data") or [])
        replace_rows(self.tree, rows)
        self._loaded = True
        self.status_label.configure(text=f"{sum(row[1] for row in rows)} tài khoản")

    def _show_failure(self, error: BaseException) -> None:
        """Lỗi ngoài dự kiến ở luồng nền (đã được ghi nhật ký kèm traceback)."""
        logger.error("Không tải được báo cáo: %s", type(error).__name__)
        self.status_label.configure(text="")
        self.show_error("Báo cáo", "Không tải được dữ liệu. Hãy thử lại sau.")
