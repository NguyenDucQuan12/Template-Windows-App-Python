"""
Thanh điều hướng bên trái và DANH SÁCH CÁC TRANG của ứng dụng.

THÊM MỘT TRANG MỚI (xem thêm README mục 3):
  1. Khai báo tên và 2 ảnh icon trong utils/constants.py (ví dụ REPORT_NAV, IMAGE["REPORT_..."]).
  2. Viết lớp giao diện trong thư mục gui/ (nên kế thừa gui.base_page.BasePage).
  3. Thêm một NavItem vào hàm build_nav_items() bên dưới. Không cần sửa main.py.
"""
import inspect
import logging
from dataclasses import dataclass
from typing import Callable, Dict, Optional, Tuple, Type

import customtkinter as ctk

from gui.base_page import BasePage
from gui.database_window import DatabasePage
from gui.dpi import hide_grid_widget, show_grid_widget
from gui.home_window import HomePage
from gui.images import load_ctk_image
from gui.schedule_window import SchedulePage
from utils.constants import (
    CHAT_NAV,
    DATABASE_NAV,
    HOME_NAV,
    IMAGE,
    LOGOUT_NAV,
    PERMISSION,
    SCHEDULE_NAV,
)

logger = logging.getLogger(__name__)

# Khai báo type cho lớp Frame (CustomTkinter Frame)
CTkFrameType = ctk.CTkFrame


@dataclass(frozen=True)
class NavItem:
    """
    Cấu trúc dữ liệu cho các mục điều hướng trong ứng dụng
    Attributes:
    - name: Tên hiển thị của mục điều hướng (ví dụ: "Trang chủ", "Trò chuyện", "Cơ sở dữ liệu")
    - icon_light: Tên khóa của ảnh icon chế độ sáng trong IMAGE[...] ở tệp constants.py
    - icon_dark: Tên khóa của ảnh icon chế độ tối trong IMAGE[...] ở tệp constants.py
    - required_permissions: Tuple chứa các quyền được phép truy cập đối với mục này (ví dụ: ("Admin", "User"))
    - frame_class: Lớp frame sẽ được tạo khi người dùng mở mục này lần đầu (lazy loading).
      Nếu chưa có frame, có thể để None -> hiển thị trang "đang được phát triển".
    - frame_loader: (tùy chọn, thay cho frame_class) hàm không tham số trả về lớp frame. Dùng cho
      trang NẶNG để chỉ import khi người dùng mở trang, giúp khởi động nhanh và đỡ tốn bộ nhớ:

          def _load_report_page():
              from gui.report_window import ReportPage    # chỉ import khi cần
              return ReportPage

          NavItem(name=REPORT_NAV, ..., frame_loader=_load_report_page)
    """
    name: str
    icon_light: str
    icon_dark: str
    required_permissions: Tuple[str, ...]
    frame_class: Optional[Type[CTkFrameType]] = None
    frame_loader: Optional[Callable[[], Type[CTkFrameType]]] = None

    def resolve_frame_class(self) -> Optional[Type[CTkFrameType]]:
        """Lớp frame của mục này (None nếu mục chưa có giao diện)."""
        if self.frame_class is not None:
            return self.frame_class
        if self.frame_loader is not None:
            return self.frame_loader()
        return None


def _load_chat_page():
    """Trang Trò chuyện (gọi Chatbot qua REST API, xác thực bằng token đăng nhập của app)."""
    from gui.chat_window import ChatPage  # pylint: disable=import-outside-toplevel
    return ChatPage


def build_nav_items() -> Dict[str, NavItem]:
    """
    Khai báo các nút ở mục điều hướng bên trái, khi ấn vào sẽ hiển thị frame tương ứng bên phải.
    Thứ tự khai báo là thứ tự hiển thị; trang đầu tiên người dùng có quyền sẽ được mở sau đăng nhập.
    """
    items = [
        NavItem(
            name=HOME_NAV,
            icon_light="HOME_NAVIGATION_LIGHT_IMG",
            icon_dark="HOME_NAVIGATION_DARK_IMG",
            required_permissions=(PERMISSION["ADMIN"],),
            frame_class=HomePage,
        ),
        NavItem(
            name=CHAT_NAV,
            icon_light="CHAT_NAVIGATION_LIGHT_IMG",
            icon_dark="CHAT_NAVIGATION_DARK_IMG",
            required_permissions=(PERMISSION["ADMIN"], PERMISSION["USER"], PERMISSION["GUEST"]),
            frame_loader=_load_chat_page,  # chỉ import (requests, client Chatbot) khi mở trang
        ),
        NavItem(
            name=DATABASE_NAV,
            icon_light="DATABASE_NAVIGATION_LIGHT_IMG",
            icon_dark="DATABASE_NAVIGATION_DARK_IMG",
            required_permissions=(PERMISSION["ADMIN"], PERMISSION["USER"]),
            frame_class=DatabasePage,
        ),
        NavItem(
            name=SCHEDULE_NAV,
            icon_light="SCHEDULE_NAVIGATION_LIGHT_IMG",
            icon_dark="SCHEDULE_NAVIGATION_DARK_IMG",
            required_permissions=(PERMISSION["ADMIN"],),   # Chỉ Admin được lập lịch tác vụ hệ thống
            frame_class=SchedulePage,
        ),
    ]
    return {item.name: item for item in items}


def build_logout_item() -> NavItem:
    """Nút đăng xuất ở cuối thanh điều hướng (ai cũng thấy, không có frame)."""
    return NavItem(
        name=LOGOUT_NAV,
        icon_light="LOGOUT_LIGHT_IMG",
        icon_dark="LOGOUT_DARK_IMG",
        required_permissions=(PERMISSION["ADMIN"], PERMISSION["USER"], PERMISSION["GUEST"]),
        frame_class=None,
    )


class PlaceholderPage(BasePage):
    """Trang tạm cho mục điều hướng chưa có giao diện."""

    def __init__(self, parent, title: str):
        super().__init__(parent)
        label = ctk.CTkLabel(self, text=f"{title} đang được phát triển…")
        label.pack(expand=True, fill="both", padx=16, pady=16)


def _accepts_app_context(frame_class) -> bool:
    """Lớp frame có khai báo tham số `app_context` trong __init__ hay không."""
    try:
        return "app_context" in inspect.signature(frame_class.__init__).parameters
    except (TypeError, ValueError):
        return False


def create_page(item: NavItem, parent, database_service, app_context=None) -> CTkFrameType:
    """
    Tạo frame cho mục điều hướng.
    Mọi lớp frame nhận `parent` và `database_service`; lớp nào khai báo thêm `app_context`
    thì được truyền core.context.AppContext (bộ lập lịch, phiên đăng nhập...).
    """
    frame_class = item.resolve_frame_class()
    if frame_class is None:
        # Nếu chưa có UI cho mục này, tạo placeholder nhẹ để tránh lỗi
        return PlaceholderPage(parent, item.name)
    kwargs = {"parent": parent, "database_service": database_service}
    if _accepts_app_context(frame_class):
        kwargs["app_context"] = app_context
    return frame_class(**kwargs)


class NavigationBar(ctk.CTkFrame):
    """
    Thanh navigation bên trái.
    - Tạo icon light/dark cho từng nút
    - Gắn cùng một handler cho mọi nút: on_select(name)
    - Ẩn/hiện nút theo quyền bằng apply_permissions()
    """

    ACTIVE_COLOR = ("gray75", "gray25")

    def __init__(self, master, *, title: str, items: Dict[str, NavItem], logout_item: NavItem,
                 on_select: Callable[[str], None], on_logout: Callable[[], None],
                 on_appearance_change: Callable[[str], None]):
        super().__init__(master, corner_radius=0)
        self.buttons: Dict[str, ctk.CTkButton] = {}

        # Logo / tiêu đề
        logo_image = self._safe_image(IMAGE["NAVIGATION_LOGO_IMG"], None, (60, 60))
        ctk.CTkLabel(
            self, text=f"  {title}", image=logo_image, compound="left",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).grid(row=0, column=0, padx=20, pady=20)

        # Dòng bắt đầu cho các nút bấm chuyển sang các tab tương ứng
        row_index = 1
        for item in items.values():
            button = self._make_button(item, command=lambda name=item.name: on_select(name))
            # Chưa biết quyền vẫn render; sau login sẽ ẩn/hiện
            button.grid(row=row_index, column=0, sticky="ew")
            self.buttons[item.name] = button
            row_index += 1

        # Khoảng đệm đẩy các mục còn lại xuống cuối
        self.grid_rowconfigure(row_index, weight=1)

        # Nút Đăng xuất ở gần đáy (không nằm trong self.buttons: không cần tô sáng/kiểm tra quyền)
        self.logout_button = self._make_button(logout_item, command=on_logout)
        self.logout_button.grid(row=row_index + 1, column=0, sticky="ew")

        # Menu đổi theme
        self.appearance_mode_menu = ctk.CTkOptionMenu(
            self, values=["Dark", "Light", "System"], command=on_appearance_change)
        self.appearance_mode_menu.grid(row=row_index + 2, column=0, padx=20, pady=20, sticky="s")

    @staticmethod
    def _safe_image(light: str, dark: Optional[str], size: Tuple[int, int]):
        """Nạp ảnh; ảnh hỏng/thiếu thì bỏ qua thay vì làm sập giao diện."""
        try:
            return load_ctk_image(light, dark, size)
        except (OSError, ValueError) as exc:
            logger.error("Không nạp được ảnh %s: %s", light, exc)
            return None

    def _make_button(self, item: NavItem, command: Callable[[], None]) -> ctk.CTkButton:
        # Icon tùy chọn theo chế độ tối và sáng
        icon = self._safe_image(IMAGE[item.icon_light], IMAGE[item.icon_dark], (20, 20))
        return ctk.CTkButton(
            self,
            corner_radius=0, height=40, border_spacing=10,
            text=item.name, image=icon, anchor="w",
            fg_color="transparent",
            text_color=("gray10", "gray90"),
            hover_color=("gray70", "gray30"),
            command=command,
        )

    def set_active(self, active: Optional[str]) -> None:
        """Tô màu nút đang chọn, các nút khác trong suốt."""
        for name, button in self.buttons.items():
            button.configure(fg_color=self.ACTIVE_COLOR if name == active else "transparent")

    def apply_permissions(self, can_access: Callable[[str], bool]) -> Optional[str]:
        """Ẩn/hiện nút theo quyền. Trả về tên mục đầu tiên người dùng được vào (hoặc None)."""
        first_allowed: Optional[str] = None
        for name, button in self.buttons.items():
            if can_access(name):
                show_grid_widget(button)  # đảm bảo hiển thị (phòng khi đã ẩn trước)
                if first_allowed is None:
                    first_allowed = name
            else:
                # Ẩn nút không đủ quyền. KHÔNG dùng grid_remove(): CustomTkinter sẽ tự hiện lại nút
                # khi cửa sổ sang màn hình có DPI khác (xem gui/dpi.py).
                hide_grid_widget(button)
        return first_allowed

    def hide_all(self) -> None:
        """Ẩn mọi nút điều hướng (khi đăng xuất)."""
        for button in self.buttons.values():
            hide_grid_widget(button)
