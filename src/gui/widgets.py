"""
Các widget nhỏ dùng chung giữa các trang.
"""
from tkinter import TclError, ttk
from typing import Optional, Sequence, Tuple

import customtkinter as ctk

from core.ui_dispatcher import get_dispatcher
from gui.theme import register_scaled_table


class LogBox(ctk.CTkTextbox):
    """
    Hộp văn bản chỉ đọc để hiển thị trạng thái/nhật ký thao tác.

    - `write()` / `clear()` / `set_text()` gọi được từ MỌI luồng (tự chuyển về luồng giao diện).
    - Tự cắt bớt dòng cũ khi vượt `max_lines` để không phình bộ nhớ khi ghi log liên tục.
    """

    def __init__(self, master, *, max_lines: int = 2000, **kwargs):
        super().__init__(master, **kwargs)
        self._max_lines = max(10, int(max_lines))
        self._dispatcher = get_dispatcher(self)
        self.configure(state="disabled")

    def write(self, text: str) -> None:
        """Thêm một đoạn văn bản (tự xuống dòng) vào cuối hộp."""
        self._dispatcher.run(self._append, str(text))

    def clear(self) -> None:
        """Xóa toàn bộ nội dung."""
        self._dispatcher.run(self._replace, "", None, True)

    def set_text(self, text: str, color: Optional[str] = None, *, scroll_to_end: bool = True) -> None:
        """
        Thay toàn bộ nội dung bằng `text` (tùy chọn đổi màu chữ).
        scroll_to_end=False: hiển thị từ dòng ĐẦU - dùng cho khung tóm tắt/chi tiết, nơi người dùng
        đọc từ trên xuống (mặc định cuộn xuống cuối như một khung nhật ký).
        """
        self._dispatcher.run(self._replace, str(text), color, scroll_to_end)

    # ------------------------------------------------------------ nội bộ
    def _append(self, text: str) -> None:
        try:
            if not self.winfo_exists():
                return
            self.configure(state="normal")
            self.insert("end", text.rstrip("\n") + "\n")
            line_count = int(self.index("end-1c").split(".")[0])
            if line_count > self._max_lines:
                self.delete("1.0", f"{line_count - self._max_lines + 1}.0")
            self.see("end")
            self.configure(state="disabled")
        except TclError:
            pass   # Hộp đã bị hủy trong lúc lời gọi còn nằm trong hàng đợi

    def _replace(self, text: str, color: Optional[str], scroll_to_end: bool = True) -> None:
        try:
            if not self.winfo_exists():
                return
            if color:
                self.configure(state="normal", text_color=color)
            else:
                self.configure(state="normal")
            self.delete("1.0", "end")
            if text:
                self.insert("end", text.rstrip("\n") + "\n")
                self.see("end" if scroll_to_end else "1.0")
            self.configure(state="disabled")
        except TclError:
            pass


def create_table(parent, columns: Sequence[Tuple[str, str, int, str]], *, selectmode: str = "browse",
                 height: Optional[int] = None) -> Tuple[ttk.Treeview, ttk.Scrollbar]:
    """
    Tạo bảng ttk.Treeview kèm thanh cuộn dọc (chưa đặt vào layout).

    columns: danh sách (mã cột, tiêu đề, độ rộng, căn lề) - căn lề là "w", "center" hoặc "e".
    Trả về (treeview, scrollbar) để nơi gọi tự grid/pack.
    """
    options = {"columns": [column[0] for column in columns], "show": "headings",
               "selectmode": selectmode}
    if height is not None:
        options["height"] = height
    tree = ttk.Treeview(parent, **options)
    for key, title, width, anchor in columns:
        tree.heading(key, text=title)
        tree.column(key, width=width, anchor=anchor, stretch=True)
    # Độ rộng cột khai báo ở tỉ lệ 100% và được nhân theo DPI của màn hình (tự cập nhật khi đổi màn hình)
    register_scaled_table(tree, {column[0]: column[2] for column in columns})
    scrollbar = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scrollbar.set)
    return tree, scrollbar


def replace_rows(tree: ttk.Treeview, rows, *, tags=None) -> None:
    """Xóa toàn bộ dòng cũ rồi chèn `rows` (mỗi phần tử là một dãy giá trị) vào bảng."""
    children = tree.get_children()
    if children:
        tree.delete(*children)
    for index, values in enumerate(rows):
        row_tags = tags[index] if tags is not None else ()
        tree.insert("", "end", values=tuple(values), tags=row_tags)
