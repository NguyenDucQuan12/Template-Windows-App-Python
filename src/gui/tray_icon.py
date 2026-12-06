"""
Biểu tượng ở khay hệ thống (system tray) của ứng dụng.

pystray chạy vòng lặp riêng trong một luồng nền. Mọi lựa chọn trên menu chỉ được chuyển về
luồng giao diện qua hàm `post` (UiDispatcher.post) - luồng tray không bao giờ chạm vào Tk.
"""
import logging
import threading
import warnings
from typing import Any, Callable, Optional

import pystray  # pip install pystray
from PIL import Image
from pystray import MenuItem

logger = logging.getLogger(__name__)


class TrayIcon:
    """Quản lý vòng đời biểu tượng khay: gọi start() nhiều lần vẫn chỉ có một icon/luồng."""

    def __init__(self, *, name: str, title: str, icon_path: str,
                 post: Callable[..., Any],
                 on_restore: Callable[[], None],
                 on_hide: Callable[[], None],
                 on_quit: Callable[[], None],
                 on_failed: Callable[[], None]) -> None:
        self._name = name
        self._title = title
        self._icon_path = icon_path
        self._post = post
        self._on_restore = on_restore
        self._on_hide = on_hide
        self._on_quit = on_quit
        self._on_failed = on_failed

        self._lock = threading.Lock()
        self._ready = threading.Event()
        self._stopping = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._icon = None

    @property
    def ready(self) -> bool:
        """Biểu tượng đã hiển thị ở khay hệ thống (có thể dùng để mở lại cửa sổ)."""
        return self._ready.is_set()

    def start(self) -> None:
        """Tạo biểu tượng khay nếu chưa có."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stopping.clear()
        try:
            with warnings.catch_warnings():
                # Tệp .ico có khung hình khai báo sai kích thước làm PIL in cảnh báo vào system_out.log
                # ở mỗi lần tạo biểu tượng; ảnh vẫn dùng được nên bỏ qua cảnh báo này.
                warnings.simplefilter("ignore", UserWarning)
                with Image.open(self._icon_path) as source:
                    icon_image = source.copy()

            icon = pystray.Icon(
                self._name, icon_image, self._title,
                menu=pystray.Menu(
                    MenuItem("Khôi phục", lambda _icon, _item: self._post(self._on_restore),
                             default=True),
                    MenuItem("Ẩn", lambda _icon, _item: self._post(self._on_hide)),
                    MenuItem("Đóng chương trình", lambda _icon, _item: self._post(self._on_quit)),
                ))
            self._icon = icon
            self._thread = threading.Thread(target=self._run, args=(icon,), daemon=True,
                                            name="SystemTray")
            self._thread.start()
        except Exception:  # pylint: disable=broad-except
            logger.exception("Không tạo được tray icon")
            self._icon = None
            self._post(self._on_failed)

    def _run(self, icon) -> None:
        """Vòng lặp của pystray. Dùng tham chiếu icon cố định; chỉ dành cho backend Windows."""
        def setup(ready_icon) -> None:
            with self._lock:
                if not self._stopping.is_set():
                    ready_icon.visible = True
                    self._ready.set()
                    return
            # stop có thể được yêu cầu trước khi run sẵn sàng.
            ready_icon.stop()

        try:
            icon.run(setup=setup)
        except Exception:  # pylint: disable=broad-except
            logger.exception("Tray icon gặp lỗi")
        finally:
            self._ready.clear()
            if not self._stopping.is_set():
                self._post(self._on_failed)

    def notify(self, message: str, title: Optional[str] = None) -> bool:
        """
        Hiện thông báo dạng bong bóng cạnh biểu tượng khay (ví dụ "chương trình vẫn đang chạy nền").
        Gọi được từ mọi luồng. Trả False nếu biểu tượng chưa sẵn sàng hoặc hệ thống không hỗ trợ.
        """
        with self._lock:
            icon = self._icon if self._ready.is_set() else None
        if icon is None or not getattr(icon, "HAS_NOTIFICATION", False):
            return False
        try:
            icon.notify(message, title or self._title)
            return True
        except Exception:  # pylint: disable=broad-except
            logger.debug("Không hiện được thông báo ở khay hệ thống", exc_info=True)
            return False

    def stop(self, timeout: float = 2.0) -> None:
        """Gỡ biểu tượng khỏi khay và chờ luồng tray kết thúc (tối đa `timeout` giây)."""
        self._stopping.set()
        with self._lock:
            icon = self._icon
            ready = self._ready.is_set()
        if icon is not None and ready:
            try:
                icon.stop()
            except Exception:  # pylint: disable=broad-except
                logger.exception("Không dừng được tray icon")

        # Nếu chưa ready, setup() sẽ thấy cờ dừng và tự dừng.
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=timeout)
            if thread.is_alive():
                logger.warning("Tray thread chưa kết thúc trong %s giây", timeout)
        self._ready.clear()
        self._icon = None
