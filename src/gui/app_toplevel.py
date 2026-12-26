"""
Cửa sổ phụ dùng chung của ứng dụng (hộp thoại, cửa sổ đăng nhập): mở MỘT lần, đúng chỗ, đúng icon.

Vấn đề của CustomTkinter 5.2.2
------------------------------
Dùng thẳng `CTkToplevel` thì cửa sổ "nháy" khi mở, vì thư viện lần lượt làm các việc sau:

1. Tạo xong 5 ms là cho cửa sổ hiện ra, trong khi nội dung còn chưa được sắp xếp: người dùng thấy
   một cửa sổ Tk với thanh tiêu đề sáng và icon lông vũ mặc định, ở vị trí do Windows tự chọn.
2. Mỗi lần gọi `resizable()`, 10 ms sau thư viện ẩn cửa sổ đi rồi hiện lại để đổi màu thanh tiêu đề
   -> cửa sổ biến mất rồi xuất hiện lại (lúc này mới ra dáng CustomTkinter).
3. 200 ms sau khi tạo, thư viện đặt icon của CustomTkinter lên thanh tiêu đề, đè lên icon của
   ứng dụng.
4. Lúc tạo, thư viện nhớ ô đang giữ con trỏ nhập liệu ở cửa sổ cũ và 10 ms sau trả con trỏ về đó
   -> hộp thoại vừa mở bị mất con trỏ.

Ngoài ra, mọi cửa sổ Tk vừa hiện đều trống trong vài chục mili giây đầu (Windows cho hiện khung
trước, Tk vẽ nội dung sau); ở giao diện tối còn thấy nền trắng lóe lên.

Lớp `AppToplevel` giữ cửa sổ ẨN trong suốt lúc dựng nội dung. `present()` đặt vị trí, màu thanh tiêu
đề, cho cửa sổ hiện ở dạng trong suốt hoàn toàn, chờ Tk vẽ xong lần đầu rồi mới trả về đục: người
dùng chỉ thấy cửa sổ xuất hiện một lần, đã đủ nội dung. Icon của ứng dụng được đặt ngay từ đầu và
không bị thư viện đè lên.

Cách dùng
---------
    class MyDialog(AppToplevel):
        def __init__(self, master):
            super().__init__(master)
            self.title("Tiêu đề")
            ...                                   # dựng toàn bộ nội dung
            self.present(center_on=master, modal=True, focus=self.first_entry)   # LUÔN là dòng cuối

Quên gọi `present()` thì cửa sổ không bao giờ hiện. Hỏi một dòng chữ: dùng sẵn `AppInputDialog`.
"""
from __future__ import annotations

import ctypes
import logging
import os
import sys
import tkinter
from tkinter import TclError
from typing import List, Optional

import customtkinter as ctk

from utils.constants import IMAGE
from utils.resource import resource_path

logger = logging.getLogger(__name__)

# Tên tệp icon mà CustomTkinter tự đặt cho mọi CTkToplevel sau khi tạo 200 ms
CTK_DEFAULT_ICON = "CustomTkinter_icon_Windows.ico"
# Thuộc tính của Windows bật thanh tiêu đề tối (DWMWA_USE_IMMERSIVE_DARK_MODE); 19 là số cũ của
# Windows 10 trước bản 20H1
_DARK_TITLEBAR_ATTRIBUTES = (20, 19)
# Cửa sổ trong suốt chờ Tk vẽ xong lần đầu; quá bấy nhiêu mili giây mà chưa có yêu cầu vẽ nào thì
# vẫn cho hiện
REVEAL_TIMEOUT_MS = 300


class AppToplevel(ctk.CTkToplevel):
    """Cửa sổ phụ của ứng dụng: ẩn trong lúc dựng, `present()` cho hiện một lần duy nhất."""

    def __init__(self, master=None, **kwargs):
        # Phải có trước super().__init__(): focus_get() và resizable() bên dưới đọc cờ này
        self._presented = False
        self._revealed = False
        self._expose_binding: Optional[str] = None
        # Mã các lệnh after()/after_idle() đang chờ, để hủy nếu cửa sổ bị đóng trước khi chúng chạy
        self._reveal_jobs: List[str] = []
        super().__init__(master, **kwargs)
        # CTkToplevel vừa ẩn cửa sổ để đổi màu thanh tiêu đề và hẹn 5 ms sau cho hiện lại. Gọi
        # withdraw() của chính nó để nó hiểu "cứ để ẩn": cửa sổ chỉ hiện khi present() được gọi.
        self.withdraw()
        try:
            super().wm_iconbitmap(resource_path(IMAGE["ICO_IMG"]))
        except (TclError, OSError, TypeError):
            logger.warning("Không đặt được icon cho cửa sổ %s", type(self).__name__)

    def destroy(self):
        """Hủy các lệnh hẹn còn chờ rồi mới đóng (không thì Tk báo "invalid command name")."""
        self._cancel_reveal_jobs()
        super().destroy()

    # ------------------------------------------------------- chặn các việc gây nháy của thư viện
    def wm_iconbitmap(self, bitmap=None, default=None):
        """Đặt icon như thường lệ, trừ icon mặc định mà CustomTkinter tự đặt sau 200 ms."""
        if bitmap is not None and os.path.basename(str(bitmap)) == CTK_DEFAULT_ICON:
            return None
        return super().wm_iconbitmap(bitmap, default)

    iconbitmap = wm_iconbitmap

    def focus_get(self):
        """
        Widget đang giữ con trỏ nhập liệu; trước khi cửa sổ hiện thì trả None.

        Lúc tạo cửa sổ, CTkToplevel hỏi hàm này để nhớ ô đang giữ con trỏ ở cửa sổ cũ rồi 10 ms sau
        trả con trỏ về đó - tức là giật con trỏ khỏi ô mà present(focus=...) vừa chọn. Trả None thì
        nó không hẹn việc đó.
        """
        return super().focus_get() if self._presented else None

    def resizable(self, width=None, height=None):
        """
        Cho phép/không cho phép đổi kích thước cửa sổ.

        Trước khi cửa sổ hiện: gọi thẳng Tk, bỏ qua lượt "ẩn rồi hiện lại" mà CTkToplevel hẹn sau
        10 ms (màu thanh tiêu đề sẽ do present() đặt). Sau khi đã hiện: làm như CTkToplevel.
        """
        if self._presented:
            return super().resizable(width, height)
        values = tkinter.Toplevel.resizable(self, width, height)
        self._last_resizable_args = ([], {"width": width, "height": height})
        return values

    # ------------------------------------------------------------------ hiện cửa sổ
    def present(self, *, center_on: Optional[tkinter.Misc] = None, modal: bool = False,
                focus: Optional[tkinter.Misc] = None) -> None:
        """
        Cho cửa sổ hiện ra. Gọi MỘT lần, sau khi đã dựng xong toàn bộ nội dung.

        - center_on: widget/cửa sổ làm mốc. Cửa sổ chứa nó đang hiện -> đặt cửa sổ này phía trên,
          cân giữa theo chiều ngang và gắn làm cửa sổ con (luôn nằm trên, không có nút riêng trên
          thanh tác vụ). None hoặc cửa sổ đó đang ẩn -> đặt giữa màn hình, là một cửa sổ độc lập.
        - modal    : giữ quyền nhập liệu - không thao tác được cửa sổ khác của ứng dụng cho tới khi
          đóng.
        - focus    : ô nhận con trỏ nhập liệu ngay khi cửa sổ hiện.
        """
        if self._presented:
            return
        self._presented = True
        try:
            self.update_idletasks()                 # để Tk tính xong kích thước theo nội dung
            owner = center_on.winfo_toplevel() if center_on is not None else None
            if owner is not None and not owner.winfo_viewable():
                owner = None
            width = max(self.winfo_width(), self.winfo_reqwidth())
            height = max(self.winfo_height(), self.winfo_reqheight())
            if owner is not None:
                x = owner.winfo_rootx() + (owner.winfo_width() - width) // 2
                y = owner.winfo_rooty() + (owner.winfo_height() - height) // 3
            else:
                x = (self.winfo_screenwidth() - width) // 2
                y = (self.winfo_screenheight() - height) // 3
            self.geometry(f"+{max(0, x)}+{max(0, y)}")
            self._hide_until_painted()
            if owner is not None:
                self.transient(owner)
            # Đặt màu thanh tiêu đề SAU resizable(), attributes() và transient(): các lệnh đó làm
            # Tk tạo lại khung cửa sổ của Windows, khung mới quay về thanh tiêu đề sáng.
            themed = self._apply_titlebar_color()
            self.deiconify()
            if not themed:
                self._apply_titlebar_color()
            self.lift()
            (focus if focus is not None else self).focus_force()
            if modal:
                self.grab_set()
        except TclError:
            logger.warning("Không hiện được trọn vẹn cửa sổ %s", type(self).__name__, exc_info=True)
            self._reveal()

    def _apply_titlebar_color(self) -> bool:
        """Đặt thanh tiêu đề sáng/tối theo giao diện đang dùng. Trả True nếu Windows đã nhận."""
        if (not sys.platform.startswith("win")
                or self._deactivate_windows_window_header_manipulation):
            return True
        try:
            # Khung của Windows bọc ngoài cửa sổ Tk: thanh tiêu đề thuộc về khung này
            frame = ctypes.windll.user32.GetParent(self.winfo_id())
            if not frame:
                return False
            dark = ctypes.c_int(1 if self._get_appearance_mode() == "dark" else 0)
            for attribute in _DARK_TITLEBAR_ATTRIBUTES:
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                        frame, attribute, ctypes.byref(dark), ctypes.sizeof(dark)) == 0:
                    return True
        except (AttributeError, OSError, TclError):
            logger.debug("Không đặt được màu thanh tiêu đề", exc_info=True)
        return False

    # ------------------------------------------------------------------ chờ vẽ xong rồi mới hiện
    def _hide_until_painted(self) -> None:
        """
        Cho cửa sổ trong suốt hoàn toàn và hẹn trả về đục ngay sau khi nội dung được vẽ lần đầu.

        Windows gửi yêu cầu vẽ (<Expose>) cho từng widget; Tk gom lại và vẽ ở lượt rảnh kế tiếp của
        vòng lặp sự kiện. Vì vậy: thấy <Expose> đầu tiên -> chờ qua lượt rảnh đó -> cho hiện.
        Hẹn giờ REVEAL_TIMEOUT_MS là lối thoát khi không có yêu cầu vẽ nào (cửa sổ bị che kín, nằm
        ngoài màn hình): một hộp thoại đang giữ quyền nhập liệu không bao giờ được phép vô hình.
        """
        try:
            self.attributes("-alpha", 0.0)
        except TclError:
            return                                  # hệ thống không hỗ trợ: hiện như bình thường
        self._expose_binding = self.bind("<Expose>", self._on_first_expose, add="+")
        self._reveal_jobs.append(self.after(REVEAL_TIMEOUT_MS, self._reveal))

    def _on_first_expose(self, _event=None) -> None:
        """Yêu cầu vẽ đầu tiên đã tới: thôi nghe <Expose>, chờ Tk vẽ ở lượt rảnh này rồi hiện."""
        if self._stop_listening_for_expose():
            self._reveal_jobs.append(self.after_idle(self._reveal_on_next_idle))

    def _reveal_on_next_idle(self) -> None:
        # Lượt rảnh này Tk đang vẽ các widget; lượt rảnh sau thì mọi thứ đã nằm trên màn hình
        self._reveal_jobs.append(self.after_idle(self._reveal))

    def _stop_listening_for_expose(self) -> bool:
        """Gỡ hàm nghe <Expose>. Trả False nếu đã gỡ từ trước."""
        binding, self._expose_binding = self._expose_binding, None
        if binding is None:
            return False
        try:
            self.unbind("<Expose>", binding)
        except TclError:
            return False
        return True

    def _cancel_reveal_jobs(self) -> None:
        jobs, self._reveal_jobs = self._reveal_jobs, []
        for job in jobs:
            try:
                self.after_cancel(job)
            except (TclError, ValueError):
                pass

    def _reveal(self) -> None:
        """Trả cửa sổ về đục hoàn toàn (gọi nhiều lần vẫn an toàn)."""
        if self._revealed:
            return
        self._revealed = True
        self._stop_listening_for_expose()
        self._cancel_reveal_jobs()
        try:
            self.attributes("-alpha", 1.0)
        except TclError:
            pass                                    # cửa sổ đã bị hủy trước khi kịp hiện


class AppInputDialog(AppToplevel):
    """
    Hộp thoại hỏi một dòng chữ, thay cho `CTkInputDialog` của thư viện (nháy khi mở, mang icon
    CustomTkinter, nút bấm tiếng Anh).

        name = AppInputDialog(self, title="Đổi tên", text="Tên mới:", initial_value=old).get_input()

    `get_input()` chờ tới khi hộp thoại đóng; trả chuỗi đã nhập, hoặc None nếu người dùng bấm
    "Hủy", nhấn Esc hay đóng cửa sổ.
    """

    def __init__(self, master=None, *, title: str = "", text: str = "", initial_value: str = "",
                 ok_text: str = "Đồng ý", cancel_text: str = "Hủy"):
        super().__init__(master)
        self._user_input: Optional[str] = None
        self.title(title)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self._cancel)

        ctk.CTkLabel(self, text=text, width=320, wraplength=320, anchor="w", justify="left").grid(
            row=0, column=0, padx=20, pady=(20, 8), sticky="ew")
        self.entry = ctk.CTkEntry(self, width=320)
        self.entry.grid(row=1, column=0, padx=20, pady=(0, 16), sticky="ew")
        if initial_value:
            self.entry.insert(0, initial_value)
            self.entry.select_range(0, "end")       # bôi đen sẵn: gõ là thay luôn chữ cũ

        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.grid(row=2, column=0, padx=20, pady=(0, 16), sticky="e")
        ctk.CTkButton(buttons, text=cancel_text, width=90, fg_color="gray40", hover_color="gray30",
                      command=self._cancel).grid(row=0, column=0, padx=(0, 10))
        ctk.CTkButton(buttons, text=ok_text, width=110, command=self._accept).grid(row=0, column=1)

        # Gắn vào cửa sổ: phím nhấn ở ô nhập hay ở nút nào của hộp thoại cũng tới đây
        self.bind("<Return>", self._accept)
        self.bind("<Escape>", self._cancel)
        self.present(center_on=master, modal=True, focus=self.entry)

    def _accept(self, _event=None) -> None:
        self._user_input = self.entry.get()
        self.destroy()

    def _cancel(self, _event=None) -> None:
        self.destroy()

    def get_input(self) -> Optional[str]:
        """Chờ hộp thoại đóng rồi trả chuỗi đã nhập (None nếu người dùng hủy)."""
        if self.winfo_exists():
            self.wait_window(self)
        return self._user_input
