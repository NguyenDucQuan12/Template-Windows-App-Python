"""
Xử lý co giãn giao diện theo DPI khi cửa sổ di chuyển giữa các màn hình có tỉ lệ phóng khác nhau
(ví dụ màn hình 27 inch 4K đặt 175% và màn hình 24 inch Full HD đặt 100%).

Vấn đề của CustomTkinter 5.2.2
------------------------------
1. Cứ 100 ms CustomTkinter hỏi DPI của màn hình đang chứa cửa sổ. Ngay khi quá nửa cửa sổ sang màn
   hình khác - tức là NGAY GIỮA LÚC NGƯỜI DÙNG ĐANG KÉO - nó đổi kích thước cửa sổ và vẽ lại toàn bộ
   widget. Việc kéo bị khựng, cửa sổ co giãn dưới con trỏ chuột, kéo qua lại ranh giới thì vẽ lại
   liên tục -> hiện tượng "giật khung hình".
   => Ở đây việc vẽ lại được HOÃN tới khi người dùng thả chuột, và chỉ làm đúng một lần.

2. Widget ttk (Treeview, Scrollbar) không thuộc CustomTkinter nên không được co giãn theo màn hình:
   bảng giữ nguyên số điểm ảnh, sang màn hình 100% trông to hơn hẳn phần còn lại.
   => gui/theme.py đăng ký nhận thông báo đổi tỉ lệ và cập nhật lại phông chữ/chiều cao dòng.

3. Widget CustomTkinter ẩn bằng `grid_remove()` sẽ TỰ HIỆN LẠI khi đổi tỉ lệ (thư viện ghi nhớ lệnh
   grid cuối cùng và gọi lại). Vì vậy trong dự án này luôn ẩn widget bằng `grid_forget()` - xem
   hàm hide_grid_widget()/show_grid_widget() bên dưới.

Mô-đun này can thiệp vào lớp nội bộ ScalingTracker của CustomTkinter. Nếu phiên bản thư viện khác
đi và không còn các thành phần cần thiết, việc can thiệp tự bỏ qua và chương trình chạy như mặc định.
"""
import ctypes
import logging
import sys
import time
from collections import deque
from typing import Any, Callable, Deque, Dict, List

import customtkinter as ctk

logger = logging.getLogger(__name__)

# Co giãn các widget đang ẩn ở nền: mỗi lượt làm tối đa bấy nhiêu giây rồi nhường cho giao diện
_DEFERRED_SLICE_SECONDS = 0.006
_DEFERRED_INTERVAL_MS = 12
# Hàng đợi hàm co giãn của các widget đang ẩn, theo từng cửa sổ
_deferred_callbacks: Dict[Any, Deque[Callable]] = {}

_INSTALLED_FLAG = "_smooth_dpi_scaling_installed"
_REQUIRED_ATTRIBUTES = (
    "window_widgets_dict", "window_dpi_scaling_dict", "get_window_dpi_scaling",
    "update_scaling_callbacks_for_window", "update_scaling_callbacks_all", "update_loop_interval",
    "loop_pause_after_new_scaling", "check_dpi_scaling", "widget_scaling", "window_scaling",
    "deactivate_automatic_dpi_awareness",
)

VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
SM_SWAPBUTTON = 23

# Các hàm được gọi sau khi một cửa sổ đã được vẽ lại theo tỉ lệ mới: callback(window, scaling)
_scaling_listeners: List[Callable[[Any, float], None]] = []
# Cửa sổ đang chờ áp dụng tỉ lệ mới (người dùng còn đang kéo) -> thời điểm bắt đầu chờ
_pending_windows: Dict[Any, float] = {}
# Hoãn tối đa bấy nhiêu giây khi người dùng giữ chuột mãi không thả
_MAX_DRAG_DEFER_SECONDS = 8.0


def _left_button_down() -> bool:
    """Nút chuột chính có đang được giữ không (người dùng đang kéo/đổi kích thước cửa sổ)."""
    if not sys.platform.startswith("win"):
        return False
    try:
        user32 = ctypes.windll.user32
        # Người dùng có thể đảo nút chuột trái/phải trong Windows
        key = VK_RBUTTON if user32.GetSystemMetrics(SM_SWAPBUTTON) else VK_LBUTTON
        return bool(user32.GetAsyncKeyState(key) & 0x8000)
    except (AttributeError, OSError):
        return False


def get_scaling(widget) -> float:
    """Tỉ lệ co giãn hiện tại của cửa sổ chứa `widget` (1.0 = 100%, 1.75 = 175%)."""
    try:
        return float(ctk.ScalingTracker.get_widget_scaling(widget))
    except Exception:  # pylint: disable=broad-except
        return 1.0


def add_scaling_listener(callback: Callable[[Any, float], None]) -> None:
    """Đăng ký hàm được gọi sau khi một cửa sổ đổi tỉ lệ: callback(window, scaling)."""
    if callback not in _scaling_listeners:
        _scaling_listeners.append(callback)


def remove_scaling_listener(callback: Callable[[Any, float], None]) -> None:
    """Gỡ hàm đã đăng ký bằng add_scaling_listener()."""
    if callback in _scaling_listeners:
        _scaling_listeners.remove(callback)


def _apply_new_scaling(tracker, window) -> None:
    """Vẽ lại mọi widget của `window` theo tỉ lệ mới, gói trong một lần hiển thị duy nhất."""
    is_windows = sys.platform.startswith("win")
    if is_windows:
        try:
            # Làm mờ cửa sổ trong lúc vẽ lại để người dùng không thấy các trạng thái dở dang
            window.attributes("-alpha", 0.15)
        except Exception:  # pylint: disable=broad-except
            pass
    try:
        if hasattr(window, "block_update_dimensions_event"):
            window.block_update_dimensions_event()
        tracker.update_scaling_callbacks_for_window(window)
        if hasattr(window, "unblock_update_dimensions_event"):
            window.unblock_update_dimensions_event()

        scaling = get_scaling(window)
        for listener in list(_scaling_listeners):
            try:
                listener(window, scaling)
            except Exception:  # pylint: disable=broad-except
                logger.exception("Lỗi trong hàm nhận thông báo đổi tỉ lệ DPI")

        # Tính lại bố cục ngay bây giờ (khi cửa sổ còn mờ) thay vì để nó diễn ra rải rác sau đó
        window.update_idletasks()
    finally:
        if is_windows:
            try:
                window.attributes("-alpha", 1)
            except Exception:  # pylint: disable=broad-except
                pass


def _check_dpi_scaling(cls) -> None:
    """Bản thay thế ScalingTracker.check_dpi_scaling: hoãn vẽ lại tới khi người dùng thả chuột."""
    new_scaling_applied = False
    dragging = _left_button_down()

    for window in list(cls.window_widgets_dict):
        try:
            if not window.winfo_exists() or window.state() == "iconic":
                continue
            current = cls.get_window_dpi_scaling(window)
            if current == cls.window_dpi_scaling_dict.get(window):
                _pending_windows.pop(window, None)
                continue
            if dragging:
                # Đang kéo cửa sổ qua ranh giới hai màn hình: ghi nhận, chưa vẽ lại.
                # Giới hạn thời gian hoãn để không bao giờ kẹt ở tỉ lệ cũ nếu trạng thái nút chuột
                # bị báo sai (điều khiển từ xa, phần mềm giả lập chuột...).
                started = _pending_windows.setdefault(window, time.monotonic())
                if time.monotonic() - started < _MAX_DRAG_DEFER_SECONDS:
                    continue

            _pending_windows.pop(window, None)
            cls.window_dpi_scaling_dict[window] = current
            _apply_new_scaling(cls, window)
            new_scaling_applied = True
        except Exception:  # pylint: disable=broad-except
            logger.exception("Lỗi khi cập nhật tỉ lệ DPI của cửa sổ")

    # Bỏ ghi nhận của những cửa sổ đã bị hủy
    for window in list(_pending_windows):
        if window not in cls.window_widgets_dict:
            _pending_windows.pop(window, None)

    # Hẹn lượt kiểm tra kế tiếp trên một cửa sổ còn tồn tại (giống cách làm của thư viện)
    delay = cls.loop_pause_after_new_scaling if new_scaling_applied else cls.update_loop_interval
    for app in list(cls.window_widgets_dict.keys()):
        try:
            app.after(delay, cls.check_dpi_scaling)
            return
        except Exception:  # pylint: disable=broad-except
            continue
    cls.update_loop_running = False


def _widget_is_gone(callback) -> bool:
    """Hàm co giãn này thuộc về một widget đã bị hủy hay không."""
    owner = getattr(callback, "__self__", None)
    if owner is None or not hasattr(owner, "winfo_exists"):
        return False
    try:
        return not bool(owner.winfo_exists())
    except Exception:  # pylint: disable=broad-except
        return True


def _scaling_values(cls, window):
    """(tỉ lệ widget, tỉ lệ cửa sổ) hiện hành của `window`."""
    if cls.deactivate_automatic_dpi_awareness:
        return cls.widget_scaling, cls.window_scaling
    dpi_scaling = cls.window_dpi_scaling_dict.get(window, 1)
    return dpi_scaling * cls.widget_scaling, dpi_scaling * cls.window_scaling


def _call_scaling_callback(callback, widget_scaling, window_scaling) -> None:
    try:
        callback(widget_scaling, window_scaling)
    except Exception:  # pylint: disable=broad-except
        logger.exception("Lỗi khi co giãn một widget theo tỉ lệ DPI mới")


def _is_hidden_widget(callback, window) -> bool:
    """Hàm co giãn này thuộc một widget hiện KHÔNG nhìn thấy (trang đang ẩn, menu chưa mở...)."""
    owner = getattr(callback, "__self__", None)
    if owner is None or owner is window or not hasattr(owner, "winfo_viewable"):
        return False
    try:
        return not bool(owner.winfo_viewable())
    except Exception:  # pylint: disable=broad-except
        return False


def _run_scaling_callbacks(cls, window) -> None:
    """
    Gọi hàm co giãn của các widget thuộc `window`:
    - Widget ĐANG NHÌN THẤY được co giãn ngay; widget đang ẩn (các trang chưa mở, menu thả xuống...)
      được xếp hàng và xử lý dần ở nền từng lát vài mili giây -> thời gian giao diện bị chặn chỉ
      phụ thuộc vào phần đang hiển thị chứ không phải toàn bộ ứng dụng.
    - Hàm của widget đã bị hủy được gỡ khỏi danh sách (thư viện bỏ sót, xem _fix_dropdown_menu_leak).
    - Một widget lỗi không làm dừng việc co giãn các widget còn lại (bản gốc: lỗi ở một widget làm
      cả giao diện bị co giãn dở dang và vòng theo dõi DPI dừng hẳn).
    """
    callbacks = cls.window_widgets_dict.get(window)
    if not callbacks:
        return
    widget_scaling, window_scaling = _scaling_values(cls, window)

    pending: Deque[Callable] = deque()
    for callback in list(callbacks):
        if _widget_is_gone(callback):
            try:
                callbacks.remove(callback)
            except ValueError:
                pass
            continue
        if _is_hidden_widget(callback, window):
            pending.append(callback)
            continue
        _call_scaling_callback(callback, widget_scaling, window_scaling)

    # Lượt mới thay thế hàng đợi cũ (hàng đợi cũ là tập con của lượt này)
    _deferred_callbacks[window] = pending
    _schedule_deferred(cls, window)


def _schedule_deferred(cls, window) -> None:
    if not _deferred_callbacks.get(window):
        _deferred_callbacks.pop(window, None)
        return
    try:
        window.after(_DEFERRED_INTERVAL_MS, lambda: _process_deferred(cls, window))
    except Exception:  # pylint: disable=broad-except
        _deferred_callbacks.pop(window, None)   # Cửa sổ đã bị hủy


def _process_deferred(cls, window, *, everything: bool = False) -> None:
    """Co giãn tiếp các widget đang ẩn: mỗi lượt chỉ làm trong một lát thời gian ngắn."""
    queue = _deferred_callbacks.get(window)
    if not queue:
        _deferred_callbacks.pop(window, None)
        return
    try:
        if not window.winfo_exists():
            _deferred_callbacks.pop(window, None)
            return
    except Exception:  # pylint: disable=broad-except
        _deferred_callbacks.pop(window, None)
        return

    widget_scaling, window_scaling = _scaling_values(cls, window)
    deadline = time.perf_counter() + _DEFERRED_SLICE_SECONDS
    while queue and (everything or time.perf_counter() < deadline):
        callback = queue.popleft()
        if not _widget_is_gone(callback):
            _call_scaling_callback(callback, widget_scaling, window_scaling)
    if queue:
        _schedule_deferred(cls, window)
    else:
        _deferred_callbacks.pop(window, None)


def flush_pending_scaling(widget) -> None:
    """
    Hoàn tất ngay việc co giãn còn xếp hàng của cửa sổ chứa `widget`.
    Gọi trước khi đưa một trang đang ẩn ra hiển thị để trang không hiện lên với tỉ lệ cũ.
    """
    tracker = getattr(ctk, "ScalingTracker", None)
    if tracker is None or not _deferred_callbacks:
        return
    try:
        window = tracker.get_window_root_of_widget(widget)
    except Exception:  # pylint: disable=broad-except
        return
    if window in _deferred_callbacks:
        _process_deferred(tracker, window, everything=True)


def _update_scaling_callbacks_for_window(cls, window) -> None:
    """Bản thay thế ScalingTracker.update_scaling_callbacks_for_window (chịu lỗi)."""
    _run_scaling_callbacks(cls, window)


def _update_scaling_callbacks_all(cls) -> None:
    """Bản thay thế ScalingTracker.update_scaling_callbacks_all (chịu lỗi)."""
    for window in list(cls.window_widgets_dict):
        _run_scaling_callbacks(cls, window)


def _fix_dropdown_menu_leak() -> None:
    """
    Sửa lỗi rò rỉ của CustomTkinter 5.2.2: DropdownMenu (menu thả xuống của CTkComboBox/CTkOptionMenu)
    khi bị hủy KHÔNG gỡ hàm co giãn của nó khỏi ScalingTracker. Hậu quả:
    - mỗi lần đăng xuất/hủy trang, toàn bộ đối tượng của trang đó bị giữ lại trong bộ nhớ;
    - lần đổi DPI kế tiếp gọi vào widget đã hủy -> TclError.
    """
    try:
        from customtkinter.windows.widgets.core_widget_classes.dropdown_menu import DropdownMenu
        from customtkinter.windows.widgets.scaling import CTkScalingBaseClass
    except ImportError:
        return
    if getattr(DropdownMenu, "_scaling_leak_fixed", False):
        return
    original_destroy = DropdownMenu.destroy

    def destroy(self):
        try:
            original_destroy(self)
        finally:
            try:
                CTkScalingBaseClass.destroy(self)
            except Exception:  # pylint: disable=broad-except
                pass

    DropdownMenu.destroy = destroy
    DropdownMenu._scaling_leak_fixed = True  # pylint: disable=protected-access


def install_smooth_dpi_scaling() -> bool:
    """
    Thay cách CustomTkinter phản ứng khi cửa sổ sang màn hình có DPI khác.
    Gọi một lần TRƯỚC khi tạo cửa sổ đầu tiên. Trả True nếu đã cài (hoặc đã cài từ trước).
    """
    tracker = getattr(ctk, "ScalingTracker", None)
    if tracker is None:
        return False
    if getattr(tracker, _INSTALLED_FLAG, False):
        return True
    if not all(hasattr(tracker, name) for name in _REQUIRED_ATTRIBUTES):
        logger.warning("Phiên bản CustomTkinter không tương thích; giữ cách xử lý DPI mặc định")
        return False
    _fix_dropdown_menu_leak()
    tracker.update_scaling_callbacks_for_window = classmethod(_update_scaling_callbacks_for_window)
    tracker.update_scaling_callbacks_all = classmethod(_update_scaling_callbacks_all)
    tracker.check_dpi_scaling = classmethod(_check_dpi_scaling)
    setattr(tracker, _INSTALLED_FLAG, True)
    return True


# -----------------------------------------------------------------------------
# Ẩn/hiện widget đặt bằng grid mà không bị CustomTkinter tự hiện lại khi đổi DPI
# -----------------------------------------------------------------------------

def hide_grid_widget(widget) -> None:
    """
    Ẩn widget đang đặt bằng grid và ghi nhớ vị trí để show_grid_widget() đặt lại.
    Dùng thay cho `widget.grid_remove()` (xem giải thích ở đầu tệp).
    """
    try:
        if widget.winfo_manager() != "grid":
            return
        info = widget.grid_info()
    except Exception:  # pylint: disable=broad-except
        return
    # Vị trí trong lưới lấy từ trạng thái thực tế của widget
    options = {key: info[key] for key in ("row", "column", "rowspan", "columnspan", "sticky")
               if key in info}
    remembered = getattr(widget, "_last_geometry_manager_call", None)
    if isinstance(remembered, dict) and isinstance(remembered.get("kwargs"), dict):
        # Widget CustomTkinter: khoảng đệm phải lấy giá trị GỐC (chưa nhân tỉ lệ) mà nơi gọi đã truyền,
        # vì grid() của thư viện sẽ tự nhân tỉ lệ thêm một lần nữa.
        padding_source = remembered["kwargs"]
    else:
        padding_source = info
    for key in ("padx", "pady", "ipadx", "ipady"):
        if key in padding_source:
            options[key] = padding_source[key]
    setattr(widget, "_hidden_grid_options", options)
    widget.grid_forget()


def show_grid_widget(widget) -> None:
    """Hiện lại widget đã ẩn bằng hide_grid_widget() ở đúng vị trí cũ."""
    options = getattr(widget, "_hidden_grid_options", None)
    if options is None:
        return
    try:
        if widget.winfo_manager() == "":
            widget.grid(**options)
    except Exception:  # pylint: disable=broad-except
        logger.exception("Không hiện lại được widget")
