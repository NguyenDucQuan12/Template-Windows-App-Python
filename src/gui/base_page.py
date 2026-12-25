"""
BasePage: lớp cơ sở cho mọi trang / khung giao diện của ứng dụng.

Gom về một chỗ những việc trang nào cũng phải làm đúng:
- Chạy tác vụ nặng trong luồng nền và nhận kết quả trên luồng giao diện (`run_async`).
- Cập nhật giao diện từ luồng nền một cách an toàn (`ui`).
- Màn hình chờ có đếm lượt, không bao giờ bị kẹt (`show_loading` / `hide_loading`).
- Hẹn giờ có theo dõi, tự hủy khi trang bị hủy (`later`, `debounce`).
- Dọn dẹp một lần khi đăng xuất/đóng chương trình (`cleanup`).

Ví dụ một trang mới:

    class ReportPage(BasePage):
        def __init__(self, parent, database_service, app_context=None):
            super().__init__(parent, database_service, app_context=app_context)
            self.button = ctk.CTkButton(self, text="Tải dữ liệu", command=self.load)
            self.button.pack()

        def load(self):
            self.button.configure(state="disabled")
            self.run_async(
                self.db.get_information_all_user,          # chạy trong luồng nền
                on_success=self.show_rows,                 # chạy trên luồng giao diện
                on_done=lambda: self.button.configure(state="normal"),
                loading=True,                              # tự hiện/ẩn màn hình chờ
            )

Trang kế thừa trực tiếp customtkinter.CTkFrame với `__init__(self, parent, database_service)`
vẫn dùng được trong thanh điều hướng; BasePage chỉ giúp viết ít mã hơn và ít lỗi hơn.
"""
import logging
from tkinter import TclError, messagebox
from typing import Any, Callable, Dict, List, Optional, Set

import customtkinter as ctk

from core.background import TaskHandle
from core.ui_dispatcher import get_dispatcher
from gui.theme import apply_ttk_theme
from utils.modal_loading import ModalLoadingPopup

logger = logging.getLogger(__name__)


class BasePage(ctk.CTkFrame):
    """Khung giao diện có sẵn công cụ chạy nền, cập nhật an toàn và dọn dẹp."""

    def __init__(self, parent, database_service=None, *, app_context=None, **frame_kwargs):
        super().__init__(parent, **frame_kwargs)
        self.parent = parent
        self.db = database_service          # services.database_service.MyDatabase dùng chung
        self.context = app_context          # core.context.AppContext (có thể None khi chạy thử riêng)
        self.ui_dispatcher = get_dispatcher(self)
        # Bảng (Treeview) của mọi trang dùng chung một giao diện, kể cả khi chạy thử riêng từng trang
        # (hàm chỉ cấu hình một lần cho mỗi cửa sổ gốc)
        apply_ttk_theme(self._root())

        self._page_alive = True
        self._cleaned_up = False
        self._after_ids: Set[str] = set()
        self._debounce_ids: Dict[str, str] = {}
        self._task_handles: List[TaskHandle] = []
        self._loading_popup: Optional[ModalLoadingPopup] = None
        self._loading_depth = 0

    # ------------------------------------------------------------ trạng thái
    @property
    def is_alive(self) -> bool:
        """Trang còn dùng được (chưa cleanup/destroy)."""
        return self._page_alive

    # ----------------------------------------------------- vòng đời của trang
    def on_show(self) -> None:
        """Được gọi mỗi khi trang được đưa ra hiển thị. Lớp con ghi đè nếu cần."""

    def on_hide(self) -> None:
        """Được gọi khi người dùng chuyển sang trang khác. Lớp con ghi đè nếu cần."""

    def cleanup(self) -> None:
        """
        Dừng mọi hẹn giờ/tác vụ nền của trang. Gọi được nhiều lần.
        Lớp con ghi đè thì phải gọi `super().cleanup()`.
        """
        if self._cleaned_up:
            return
        self._cleaned_up = True
        self._page_alive = False

        for after_id in list(self._after_ids):
            try:
                self.after_cancel(after_id)
            except (TclError, ValueError):
                pass
        self._after_ids.clear()
        self._debounce_ids.clear()

        for handle in self._task_handles:
            handle.cancel()
        self._task_handles.clear()

        self._loading_depth = 0
        if self._loading_popup is not None:
            self._loading_popup.hide()

    def destroy(self):
        """Hủy trang: dọn dẹp trước để không còn callback nào chạm vào widget đã hủy."""
        try:
            self.cleanup()
        except Exception:  # pylint: disable=broad-except
            logger.exception("Lỗi khi dọn dẹp trang %s", type(self).__name__)
        super().destroy()

    # ------------------------------------------------- luồng nền <-> giao diện
    def ui(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        """
        Chạy `func` trên luồng giao diện. Gọi được từ mọi luồng.
        Lời gọi bị bỏ qua nếu trang đã bị hủy trước khi tới lượt.
        """
        def guarded() -> None:
            if self._page_alive:
                func(*args, **kwargs)

        self.ui_dispatcher.run(guarded)

    def run_async(self, func: Callable[..., Any], *args: Any,
                  on_success: Optional[Callable[[Any], None]] = None,
                  on_error: Optional[Callable[[BaseException], None]] = None,
                  on_done: Optional[Callable[[], None]] = None,
                  loading: bool = False, name: Optional[str] = None, log_errors: bool = True) -> TaskHandle:
        """
        Chạy `func(*args)` trong luồng nền; các callback chạy trên luồng giao diện.

        - on_success(result) / on_error(exc) / on_done(): xem core.background.TaskRunner.submit.
        - loading=True: tự hiện màn hình chờ và ẩn khi xong (kể cả khi lỗi). Màn hình chờ được ẩn
          TRƯỚC khi gọi callback, nên callback có thể mở hộp thoại thông báo ngay.
        - Không truyền on_error: lỗi được báo cho người dùng bằng hộp thoại mặc định.
        - log_errors=False: không tự ghi nhật ký kèm traceback (nơi gọi tự ghi trong on_error). Dùng khi lỗi là
          chuyện dự kiến được và lặp lại, ví dụ tự kết nối lại tới một máy chủ đang tắt.
        Mọi callback bị bỏ qua nếu trang đã bị hủy.
        """
        state = {"loading": bool(loading)}
        if loading:
            self.show_loading()

        def end_loading() -> None:
            if state["loading"]:
                state["loading"] = False
                self.hide_loading()

        def succeeded(result: Any) -> None:
            end_loading()
            if on_success is not None:
                on_success(result)

        def failed(error: BaseException) -> None:
            end_loading()
            (on_error or self._report_task_error)(error)

        def finished() -> None:
            end_loading()
            if on_done is not None:
                on_done()

        try:
            handle = self.ui_dispatcher.tasks.submit(
                func, *args,
                on_success=succeeded,
                on_error=failed,
                on_done=finished,
                guard=lambda: self._page_alive,
                name=name or getattr(func, "__name__", None),
                log_errors=log_errors,
            )
        except BaseException:
            end_loading()
            raise
        self._task_handles = [item for item in self._task_handles if not item.done]
        self._task_handles.append(handle)
        return handle

    def _report_task_error(self, error: BaseException) -> None:
        """Xử lý lỗi mặc định của tác vụ nền (đã được ghi log ở luồng nền)."""
        self.show_error("Lỗi", f"Thao tác thất bại:\n{error}")

    # ----------------------------------------------------------- hẹn giờ
    def later(self, delay_ms: int, func: Callable[..., Any], *args: Any) -> Optional[str]:
        """Như `after()` nhưng tự hủy khi trang bị hủy. Trả về mã hẹn giờ (None nếu trang đã hủy)."""
        if not self._page_alive:
            return None
        holder: Dict[str, str] = {}

        def run() -> None:
            self._after_ids.discard(holder.get("id", ""))
            if self._page_alive:
                func(*args)

        holder["id"] = self.after(delay_ms, run)
        self._after_ids.add(holder["id"])
        return holder["id"]

    def cancel_later(self, after_id: Optional[str]) -> None:
        """Hủy hẹn giờ đã tạo bằng `later()`."""
        if not after_id:
            return
        self._after_ids.discard(after_id)
        try:
            self.after_cancel(after_id)
        except (TclError, ValueError):
            pass

    def debounce(self, key: str, delay_ms: int, func: Callable[..., Any], *args: Any) -> None:
        """
        Chỉ chạy `func` sau khi không còn lời gọi nào cùng `key` trong `delay_ms`.
        Dùng cho các sự kiện dồn dập như <Configure> khi kéo giãn cửa sổ.
        """
        self.cancel_later(self._debounce_ids.pop(key, None))

        def run() -> None:
            self._debounce_ids.pop(key, None)
            func(*args)

        after_id = self.later(delay_ms, run)
        if after_id is not None:
            self._debounce_ids[key] = after_id

    def cancel_debounce(self, key: str) -> None:
        """Hủy lời gọi đang chờ của `debounce(key, ...)` (nếu có)."""
        self.cancel_later(self._debounce_ids.pop(key, None))

    # ------------------------------------------------------- màn hình chờ
    def loading_anchor(self):
        """Widget mà màn hình chờ sẽ nằm giữa. Mặc định là cả cửa sổ."""
        return self.winfo_toplevel()

    def show_loading(self) -> None:
        """Hiện màn hình chờ. Có đếm lượt: gọi bao nhiêu lần show thì cần bấy nhiêu lần hide."""
        if not self._page_alive:
            return
        self._loading_depth += 1
        if self._loading_depth == 1:
            if self._loading_popup is None:
                self._loading_popup = ModalLoadingPopup(self.loading_anchor())
            self._loading_popup.show()

    def hide_loading(self, force: bool = False) -> None:
        """Ẩn màn hình chờ khi lượt cuối cùng kết thúc (force=True: ẩn ngay)."""
        self._loading_depth = 0 if force else max(0, self._loading_depth - 1)
        if self._loading_depth == 0 and self._loading_popup is not None:
            self._loading_popup.hide()

    # -------------------------------------------------------- hộp thoại
    def _dialog_parent(self):
        try:
            return self.winfo_toplevel()
        except TclError:
            return None

    def show_info(self, title: str, message: str) -> None:
        """Hộp thoại thông báo (bỏ qua nếu trang đã hủy)."""
        if self._page_alive:
            messagebox.showinfo(title, message, parent=self._dialog_parent())

    def show_warning(self, title: str, message: str) -> None:
        """Hộp thoại cảnh báo (bỏ qua nếu trang đã hủy)."""
        if self._page_alive:
            messagebox.showwarning(title, message, parent=self._dialog_parent())

    def show_error(self, title: str, message: str) -> None:
        """Hộp thoại báo lỗi (bỏ qua nếu trang đã hủy)."""
        if self._page_alive:
            messagebox.showerror(title, message, parent=self._dialog_parent())

    def ask_ok_cancel(self, title: str, message: str) -> bool:
        """Hỏi OK/Cancel. Trả False nếu trang đã hủy."""
        if not self._page_alive:
            return False
        return bool(messagebox.askokcancel(title, message, parent=self._dialog_parent()))

    def ask_yes_no(self, title: str, message: str) -> bool:
        """Hỏi Yes/No. Trả False nếu trang đã hủy."""
        if not self._page_alive:
            return False
        return bool(messagebox.askyesno(title, message, parent=self._dialog_parent()))
