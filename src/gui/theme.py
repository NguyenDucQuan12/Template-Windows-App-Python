"""
Giao diện chung cho các widget ttk (Treeview, Scrollbar) của toàn ứng dụng.

- Style được áp dụng MỘT lần khi khởi động -> mọi bảng giống nhau với mọi quyền hạn
  (bản cũ cấu hình trong HomePage nên tài khoản không vào được Trang chủ thấy bảng kiểu mặc định).
- Kích thước chữ, chiều cao dòng, độ rộng cột và thanh cuộn được tính theo TỈ LỆ DPI CỦA MÀN HÌNH
  ĐANG CHỨA CỬA SỔ và tự cập nhật khi cửa sổ sang màn hình khác. Bản cũ tính một lần theo màn hình
  chính nên khi kéo sang màn hình có tỉ lệ nhỏ hơn, bảng trông to hơn hẳn phần còn lại.
"""
import logging
import weakref
from tkinter import TclError, ttk
from typing import Dict

import customtkinter as ctk

from gui.dpi import get_scaling

logger = logging.getLogger(__name__)

_APPLIED_ATTRIBUTE = "_app_ttk_theme_applied"

# Kích thước ở tỉ lệ 100% (điểm ảnh). Giá trị thực = giá trị này x tỉ lệ DPI của cửa sổ.
BASE_FONT_PIXELS = 13.5
BASE_ROW_HEIGHT = 28
BASE_SCROLLBAR_SIZE = 13
FONT_FAMILY = "Arial"

# Bảng màu của Treeview
TREEVIEW_BACKGROUND = "white"
TREEVIEW_FOREGROUND = "black"
TREEVIEW_FIELD_BACKGROUND = "#f0f0f0"
TREEVIEW_BORDER = "#ffc61e"
HEADING_BACKGROUND = "#565b5e"
HEADING_FOREGROUND = "white"
HEADING_ACTIVE_BACKGROUND = "#3484F0"
MISSING_VALUE_FOREGROUND = "red"

# Các bảng đã đăng ký để độ rộng cột được co giãn theo DPI (không giữ bảng sống sau khi nó bị hủy)
_scaled_tables: "weakref.WeakSet" = weakref.WeakSet()
_current_scaling = 1.0


def current_scaling() -> float:
    """Tỉ lệ DPI đang áp dụng cho các widget ttk (1.0 = 100%)."""
    return _current_scaling


def scaled(value: float) -> int:
    """Đổi một kích thước ở tỉ lệ 100% sang điểm ảnh theo tỉ lệ hiện tại."""
    return max(1, round(value * _current_scaling))


def table_font(extra_pixels: float = 0.0, weight: str = "normal") -> tuple:
    """
    Phông chữ theo điểm ảnh (cỡ âm) khớp với bảng ở tỉ lệ hiện tại.
    Dùng cho Canvas/Text thuần Tk: cỡ chữ theo "point" không được co giãn khi đổi màn hình.
    """
    size = -max(8, round((BASE_FONT_PIXELS + extra_pixels) * _current_scaling))
    return (FONT_FAMILY, size) if weight == "normal" else (FONT_FAMILY, size, weight)


def register_scaled_table(tree: ttk.Treeview, base_widths: Dict[str, int]) -> None:
    """
    Đăng ký bảng để độ rộng cột (tính ở tỉ lệ 100%) được nhân theo tỉ lệ DPI hiện tại
    và tự cập nhật khi cửa sổ sang màn hình khác.
    """
    setattr(tree, "_base_column_widths", dict(base_widths))
    _scaled_tables.add(tree)
    _apply_table_widths(tree)


def _apply_table_widths(tree: ttk.Treeview) -> None:
    widths = getattr(tree, "_base_column_widths", None)
    if not widths:
        return
    try:
        if not tree.winfo_exists():
            return
        for column, width in widths.items():
            tree.column(column, width=scaled(width))
    except TclError:
        pass


def _configure_styles(root, scaling: float) -> None:
    """Cấu hình (lại) các style ttk theo tỉ lệ `scaling`."""
    global _current_scaling  # pylint: disable=global-statement
    _current_scaling = max(0.4, float(scaling))

    # Cỡ chữ ÂM = tính theo điểm ảnh, không phụ thuộc "tk scaling" lúc khởi động
    font = (FONT_FAMILY, -max(8, round(BASE_FONT_PIXELS * _current_scaling)))
    try:
        style = ttk.Style(root)
        style.configure(
            "Treeview",
            background=TREEVIEW_BACKGROUND,
            foreground=TREEVIEW_FOREGROUND,
            rowheight=max(16, round(BASE_ROW_HEIGHT * _current_scaling)),
            fieldbackground=TREEVIEW_FIELD_BACKGROUND,   # Màu nền các ô trong Treeview
            bordercolor=TREEVIEW_BORDER,                 # Màu viền của treeview, không phải từng hàng
            borderwidth=10,
            font=font,                                   # Phông chữ cho các hàng giá trị
        )
        style.configure(
            "Treeview.Heading",
            background=HEADING_BACKGROUND,               # Màu nền của tiêu đề
            foreground=HEADING_FOREGROUND,               # Màu chữ của tiêu đề
            relief="flat",
            font=font,
        )
        # Màu nền của tiêu đề khi di chuột qua
        style.map("Treeview.Heading", background=[("active", HEADING_ACTIVE_BACKGROUND)])
        # Thanh cuộn dày tương ứng với tỉ lệ màn hình
        style.configure("TScrollbar", arrowsize=max(12, round(BASE_SCROLLBAR_SIZE * _current_scaling)))
    except TclError as error:
        logger.debug("Không cấu hình được style ttk: %s", error)
        return

    for tree in list(_scaled_tables):
        _apply_table_widths(tree)


def apply_ttk_theme(root) -> None:
    """
    Áp dụng style ttk cho cửa sổ gốc và theo dõi thay đổi tỉ lệ DPI của nó.
    Gọi nhiều lần vẫn chỉ cấu hình một lần.
    """
    if getattr(root, _APPLIED_ATTRIBUTE, False):
        return
    try:
        ttk.Style(root).theme_use("clam")
    except TclError:
        return
    _configure_styles(root, get_scaling(root))

    def on_scaling_changed(new_widget_scaling, _new_window_scaling):
        _configure_styles(root, new_widget_scaling)

    try:
        # CustomTkinter gọi hàm này mỗi khi cửa sổ đổi tỉ lệ (sang màn hình khác, đổi cài đặt Windows,
        # hoặc khi gọi ctk.set_widget_scaling)
        ctk.ScalingTracker.add_window(on_scaling_changed, root)
    except Exception:  # pylint: disable=broad-except
        logger.warning("Không theo dõi được thay đổi DPI cho bảng; bảng giữ kích thước lúc khởi động")
    setattr(root, _APPLIED_ATTRIBUTE, True)
