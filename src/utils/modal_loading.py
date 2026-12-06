"""
ModalLoadingPopup: màn hình chờ dùng chung cho mọi frame/CTkFrame.

Bản này hiển thị một khung nhỏ (ảnh GIF) NGAY TRONG cửa sổ chứa `parent` thay vì mở một
cửa sổ Toplevel:
- Luôn nằm giữa `parent` và tự đi theo khi cửa sổ di chuyển/đổi kích thước (không cần bind <Configure>).
- Không nổi đè lên ứng dụng khác
- Khóa thao tác chuột/bàn phím của toàn ứng dụng bằng `grab` thay vì vô hiệu hóa cửa sổ chính
  -> cửa sổ vẫn di chuyển/thu nhỏ được, và không bao giờ bị "kẹt" ở trạng thái vô hiệu hóa.
- An toàn luồng: show()/hide() gọi từ luồng nào cũng được, thao tác Tk luôn chạy trên luồng giao diện.
- Chống gọi trùng: nhiều lệnh show() liên tiếp không sinh thêm khung.
- Có thể dùng như context manager: with ModalLoadingPopup(parent): ... -> auto show/hide.
"""
import logging
import threading
import tkinter
from tkinter import TclError
from typing import Optional, Tuple, Union

import customtkinter

from core.ui_dispatcher import get_dispatcher
from utils.constants import IMAGE
from utils.loading_gif import LoadingGifLabel, preload_gif
from utils.resource import resource_path

logger = logging.getLogger(__name__)

ColorType = Union[Tuple[str, str], str]


class ModalLoadingPopup:
    """
    Quản lý vòng đời màn hình chờ dạng modal.
    Dùng được cho bất cứ CTkFrame/CTk/Toplevel nào làm 'parent'.
    """

    def __init__(self, parent, *, size: Tuple[int, int] = (150, 150), gif_path: Optional[str] = None,
                 gif_size: Tuple[int, int] = (150, 150), text: str = "",
                 fg_color: ColorType = ("#3cb371", "#3cb371"), topmost: bool = True,
                 block_main_window: bool = True):
        """
        Parameters
        ----------
        parent : CTk | CTkFrame
            Widget cha. Khung chờ sẽ nằm giữa widget này.
        size : (w, h)
            Kích thước khung chờ.
        gif_path : str | None
            Đường dẫn GIF. Nếu None -> mặc định assets/images/loading/loading_gif.gif.
        gif_size : (w, h)
            Kích thước hiển thị GIF.
        text : str
            Dòng chữ phụ (nếu cần).
        fg_color : tuple|str
            Màu nền khung chờ.
        topmost : bool
            Giữ lại để tương thích với mã cũ (khung chờ nằm trong cửa sổ nên không còn tác dụng).
        block_main_window : bool
            Nếu True, khóa thao tác chuột/bàn phím của ứng dụng trong lúc chờ.
        """
        self.parent = parent
        self.size = size
        self.gif_path = gif_path or resource_path(IMAGE["LOADING_GIF"])
        self.gif_size = gif_size
        self.text = text  # Văn bản hiển thị ở giữa
        self.fg_color = fg_color
        self.topmost = topmost
        self.block_main_window = block_main_window

        self._overlay: Optional[customtkinter.CTkFrame] = None
        self._gif_label: Optional[LoadingGifLabel] = None
        self._previous_focus = None
        self._is_showing = False
        try:
            self._dispatcher = get_dispatcher(parent)
            # Giải mã GIF trước trong luồng nền để lần hiển thị đầu tiên không phải chờ
            preload_gif(parent, self.gif_path, self.gif_size)
        except (TclError, AttributeError):
            self._dispatcher = None

    # ----------------------------- Public API -----------------------------

    @property
    def is_showing(self) -> bool:
        """Khung chờ có đang hiển thị hay không."""
        return self._is_showing

    def show(self):
        """
        Hiển thị màn hình chờ (idempotent). Gọi được từ mọi luồng.
        """
        if not self._on_ui_thread():
            self._post(self.show)
            return

        # Nếu đã được hiển thị thì không tạo thêm
        if self._is_showing:
            return

        host = self._host()
        if host is None:
            return
        try:
            self._build(host)
            self._is_showing = True
            self._lock_input()
        except TclError as te:
            logger.error("Lỗi Tcl khi hiển thị màn hình chờ: %s", te)
            self._is_showing = False
            self._teardown()

    def hide(self):
        """
        Ẩn màn hình chờ và mở khóa thao tác (idempotent). Gọi được từ mọi luồng.
        """
        if not self._on_ui_thread():
            self._post(self.hide)
            return
        if not self._is_showing:
            return
        self._is_showing = False
        self._teardown()

    def schedule_show(self):
        """Yêu cầu hiển thị ở lượt xử lý giao diện kế tiếp (an toàn từ mọi luồng)."""
        self._post(self.show)

    def schedule_hide(self):
        """Yêu cầu ẩn ở lượt xử lý giao diện kế tiếp (an toàn từ mọi luồng)."""
        self._post(self.hide)

    # ------------------------ Context manager API -------------------------
    # Chỉ sử dụng trong các tác vụ ngắn, không làm đóng băng UI
    def __enter__(self):
        """
        Ví dụ sử dụng như sau:
        ```python
        popup = ModalLoadingPopup(parent)
        with popup:
            # công việc ngắn: cập nhật UI / gọi hàm nhanh
            do_quick_task()
        ```
        Hàm with sẽ tự động gọi hàm exit khi kết thúc
        """
        self.show()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.hide()
        return False  # không nuốt exception bên trong with

    # ---------------------------- Internals -------------------------------

    def _on_ui_thread(self) -> bool:
        """Luồng đang gọi có phải luồng giao diện hay không."""
        if self._dispatcher is not None:
            return self._dispatcher.is_ui_thread()
        return threading.current_thread() is threading.main_thread()

    def _post(self, func) -> None:
        """Chuyển lời gọi về luồng giao diện."""
        if self._dispatcher is not None:
            self._dispatcher.post(func)
            return
        try:
            self.parent.after(0, func)
        except (TclError, RuntimeError) as error:
            logger.error("Không thể chuyển lệnh màn hình chờ về luồng giao diện: %s", error)

    def _host(self):
        """Cửa sổ (toplevel) chứa parent; None nếu parent đã bị hủy."""
        try:
            if not self.parent.winfo_exists():
                return None
            return self.parent.winfo_toplevel()
        except TclError:
            return None

    def _build(self, host) -> None:
        """Tạo khung chờ nằm giữa parent và nạp GIF."""
        width, height = self.size
        overlay = customtkinter.CTkFrame(host, width=width, height=height, corner_radius=0,
                                         fg_color=self.fg_color)
        overlay.pack_propagate(False)
        self._overlay = overlay

        label_color = self.fg_color
        self._gif_label = LoadingGifLabel(overlay, resize=self.gif_size, text=self.text,
                                          background_color=label_color)
        self._gif_label.pack(fill="both", expand=True, padx=4, pady=4)

        # Căn giữa theo parent nếu parent đang hiển thị; nếu không thì căn giữa cả cửa sổ
        anchor = host
        try:
            if self.parent is not host and self.parent.winfo_viewable():
                anchor = self.parent
        except TclError:
            anchor = host
        if anchor is host:
            overlay.place(relx=0.5, rely=0.5, anchor="center")
        else:
            overlay.place(in_=anchor, relx=0.5, rely=0.5, anchor="center")
        overlay.lift()

        # Nạp GIF, nếu lỗi thì thay bằng text
        try:
            if not self.gif_path:
                raise FileNotFoundError("Không tìm thấy tệp GIF của màn hình chờ")
            self._gif_label.load(self.gif_path)
        except Exception as e:  # pylint: disable=broad-except
            logger.error("Không thể nạp GIF '%s': %s", self.gif_path, e)
            self._gif_label.configure(text="Đang xử lý...", image=None)

    def _lock_input(self) -> None:
        """Dồn mọi thao tác chuột/bàn phím của ứng dụng vào khung chờ (modal)."""
        if not self.block_main_window or self._overlay is None:
            return
        overlay = self._overlay
        try:
            overlay.update_idletasks()
            if overlay.winfo_viewable():
                self._grab(overlay)
                return
        except TclError:
            pass
        # Chưa hiển thị được (cửa sổ đang ẩn/thu nhỏ): khóa ngay khi khung chờ xuất hiện
        try:
            tkinter.Misc.bind(overlay, "<Map>", self._on_overlay_mapped, "+")
        except TclError:
            pass

    def _on_overlay_mapped(self, _event=None) -> None:
        if self._is_showing and self._overlay is not None:
            try:
                self._grab(self._overlay)
            except TclError:
                pass

    def _grab(self, overlay) -> None:
        if self._previous_focus is None:
            try:
                self._previous_focus = overlay.winfo_toplevel().focus_get()
            except (KeyError, TclError):
                # focus_get có thể lỗi khi tiêu điểm đang ở hộp thoại hệ thống
                self._previous_focus = None
        overlay.grab_set()
        overlay.focus_set()

    def _teardown(self) -> None:
        """Nhả khóa, dừng GIF, hủy khung chờ và trả tiêu điểm về widget trước đó."""
        overlay, self._overlay = self._overlay, None
        label, self._gif_label = self._gif_label, None
        previous_focus, self._previous_focus = self._previous_focus, None

        if overlay is not None:
            try:
                overlay.grab_release()
            except TclError:
                pass
        if label is not None:
            try:
                label.unload()
            except Exception as e:  # pylint: disable=broad-except
                logger.debug("Lỗi unload GIF (bỏ qua): %s", e)
        if overlay is not None:
            try:
                overlay.destroy()
            except TclError:
                pass
        if previous_focus is not None:
            try:
                if previous_focus.winfo_exists():
                    previous_focus.focus_set()
            except TclError:
                pass
