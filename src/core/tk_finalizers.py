"""
Dọn dẹp đối tượng Tk đúng luồng, kể cả khi bộ thu gom rác (GC) của Python chạy ở luồng nền.

Vấn đề
------
`tkinter.Variable`, `tkinter.Image`, `tkinter.font.Font` và `PIL.ImageTk.PhotoImage` có `__del__`
gọi lệnh Tcl để xóa biến/ảnh/phông tương ứng. Python chạy `__del__` ở BẤT KỲ luồng nào làm rơi
tham chiếu cuối cùng hoặc kích hoạt GC - rất thường là luồng nền đang truy vấn CSDL, giải mã ảnh.
Khi đó tkinter phải chuyển lệnh Tcl về luồng giao diện và CHỜ luồng giao diện xử lý xong:

- Nếu đúng lúc ấy luồng giao diện đang chờ một khóa mà luồng nền kia đang giữ (khóa import,
  khóa của logging, ...) thì hai luồng chờ nhau mãi mãi -> ứng dụng treo cứng, không có thông báo.
- Nếu vòng lặp sự kiện chưa chạy thì mỗi đối tượng chờ 1 giây rồi báo
  "RuntimeError: main thread is not in main loop".

Lỗi phụ thuộc thời điểm GC chạy nên rất khó tái hiện, nhất là sau khi đăng xuất (toàn bộ widget
của các trang trở thành rác cùng lúc).

Cách xử lý
----------
Bọc các `__del__` đó lại. Ở luồng giao diện: chạy như cũ. Ở luồng khác: KHÔNG gọi Tcl mà giữ đối
tượng lại trong một hàng đợi (thao tác không dùng khóa nên an toàn ngay cả khi đang ở giữa GC);
luồng giao diện dọn chúng ở nhịp kiểm tra kế tiếp của `UiDispatcher`.

`UiDispatcher` tự cài đặt và tự dọn; mã của trang không cần gọi gì ở đây.
"""
from __future__ import annotations

import collections
import threading
from tkinter import TclError
from typing import Callable, Deque, Optional, Tuple

# (hàm __del__ gốc, đối tượng đang chờ dọn). deque.append/popleft là thao tác nguyên tử, không khóa.
_pending: Deque[Tuple[Callable[[object], None], object]] = collections.deque()
_ui_thread_id: Optional[int] = None
_WRAPPED_MARK = "_app_thread_safe_finalizer"


def install_thread_safe_tk_finalizers() -> None:
    """
    Bọc `__del__` của các lớp đối tượng Tk. Phải gọi trên luồng giao diện (luồng tạo cửa sổ gốc);
    gọi lại nhiều lần không sao.
    """
    global _ui_thread_id  # pylint: disable=global-statement
    if _ui_thread_id is not None:
        return
    _ui_thread_id = threading.get_ident()

    import tkinter           # pylint: disable=import-outside-toplevel
    import tkinter.font      # pylint: disable=import-outside-toplevel

    classes = [tkinter.Variable, tkinter.Image, tkinter.font.Font]
    try:
        from PIL import ImageTk   # pylint: disable=import-outside-toplevel
    except ImportError:
        pass
    else:
        classes.extend(cls for cls in (getattr(ImageTk, "PhotoImage", None),
                                       getattr(ImageTk, "BitmapImage", None)) if cls is not None)
    for cls in classes:
        _wrap_finalizer(cls)


def _wrap_finalizer(cls: type) -> None:
    original = cls.__dict__.get("__del__")
    if original is None or getattr(original, _WRAPPED_MARK, False):
        return

    # Các giá trị cần dùng được gắn vào tham số mặc định: `__del__` có thể chạy khi trình thông dịch
    # đang tắt, lúc biến toàn cục của mô-đun đã bị xóa.
    def __del__(self, _original=original, _get_ident=threading.get_ident,
                _defer=_pending.append, _ignored=(TclError, RuntimeError)):
        if _get_ident() == _ui_thread_id:
            try:
                _original(self)
            except _ignored:
                pass   # Cửa sổ gốc đã bị hủy: phía Tcl không còn gì để dọn
        else:
            # Sai luồng: giữ đối tượng lại, luồng giao diện sẽ chạy __del__ gốc.
            # (Python chỉ gọi __del__ một lần cho mỗi đối tượng nên không bị lặp.)
            _defer((_original, self))

    setattr(__del__, _WRAPPED_MARK, True)
    __del__.__qualname__ = f"{cls.__qualname__}.__del__"
    cls.__del__ = __del__


def has_deferred_finalizers() -> bool:
    """Có đối tượng Tk nào đang chờ luồng giao diện dọn không."""
    return bool(_pending)


def run_deferred_finalizers(limit: int = 500) -> int:
    """
    Dọn các đối tượng Tk đã bị hủy ở luồng khác (tối đa `limit` đối tượng mỗi lần gọi).
    Chỉ có tác dụng trên luồng giao diện; trả về số đối tượng đã dọn.
    """
    if threading.get_ident() != _ui_thread_id:
        return 0
    count = 0
    while count < limit:
        try:
            original, obj = _pending.popleft()
        except IndexError:
            break
        count += 1
        try:
            original(obj)
        except Exception:  # pylint: disable=broad-except
            pass   # Ví dụ TclError khi cửa sổ gốc đã bị hủy
        # Bỏ tham chiếu ngay tại đây để đối tượng được giải phóng trên luồng giao diện
        del original, obj
    return count
