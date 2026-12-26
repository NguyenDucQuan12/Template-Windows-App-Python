"""
Thanh trên cùng của cửa sổ chính, nằm phía trên mọi trang:

    ┌───────────────────────────────────────────────────────────────────────┐
    │ Trang chủ                              quan@example.com · Admin   🔔 3 │
    └───────────────────────────────────────────────────────────────────────┘

- Bên trái: tên trang đang mở.
- Bên phải: tài khoản đang đăng nhập (email + quyền) và chuông thông báo.

Thanh này thuộc về cửa sổ chính (main.py tạo một lần), không thuộc trang nào, nên tài khoản quyền gì,
đang ở trang nào cũng thấy chuông. Trang mới KHÔNG cần làm gì để có thanh này.
"""
from typing import Callable, Optional

import customtkinter as ctk

from gui.dpi import hide_grid_widget, show_grid_widget
from gui.notification_bell import NotificationBell
from services.notification_service import Notification, NotificationCenter

BAR_HEIGHT = 46     # Chiều cao ở tỉ lệ 100%


class TopBar(ctk.CTkFrame):
    """Thanh tiêu đề trang + tài khoản đang đăng nhập + chuông thông báo."""

    def __init__(self, master, center: NotificationCenter, *,
                 on_new_notification: Optional[Callable[[Notification], None]] = None):
        super().__init__(master, corner_radius=0, height=BAR_HEIGHT, fg_color="transparent")
        self.grid_propagate(False)              # Giữ chiều cao cố định dù chữ dài/ngắn
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.title_label = ctk.CTkLabel(self, text="", anchor="w", font=ctk.CTkFont(size=17, weight="bold"))
        self.title_label.grid(row=0, column=0, sticky="w", padx=(14, 8))

        # "Thẻ" tài khoản: chỉ hiện sau khi đăng nhập
        self.user_label = ctk.CTkLabel(self, text="", corner_radius=13, height=26,
                                       fg_color=("gray82", "gray24"), text_color=("gray10", "gray92"),
                                       font=ctk.CTkFont(size=12))
        self.user_label.grid(row=0, column=1, padx=(0, 6), ipadx=6)
        hide_grid_widget(self.user_label)

        self.bell = NotificationBell(self, center, panel_host=master, panel_offset=BAR_HEIGHT + 4,
                                     on_new=on_new_notification)
        self.bell.grid(row=0, column=2, padx=(0, 10))

    def set_title(self, title: str) -> None:
        """Đổi tên trang hiển thị bên trái."""
        self.title_label.configure(text=title or "")

    def set_user(self, email: Optional[str], permission: Optional[str] = None) -> None:
        """Hiện tài khoản đang đăng nhập; email rỗng/None (đã đăng xuất) thì ẩn."""
        if not email:
            self.user_label.configure(text="")
            hide_grid_widget(self.user_label)
            return
        self.user_label.configure(text=f"{email}  ·  {permission}" if permission else str(email))
        show_grid_widget(self.user_label)

    def close_popups(self) -> None:
        """Đóng bảng thông báo đang mở (gọi khi đổi trang, đăng xuất, thu cửa sổ xuống khay)."""
        self.bell.close_panel()
