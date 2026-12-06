"""
Label hiển thị ảnh GIF động với customtkinter (dùng cho màn hình chờ).

- Khung hình được giải mã MỘT lần trong luồng nền rồi dùng lại cho mọi label khác (cùng tệp GIF và cùng kích thước hiển thị).
- Khung hình được thu nhỏ về đúng kích thước hiển thị và giảm số khung -> ít bộ nhớ, ít CPU.
- Bộ nhớ đệm tự giải phóng sau một lúc không dùng (ứng dụng nằm dưới khay hệ thống không giữ ảnh).
- Vòng lặp `after` luôn được hủy khi unload/destroy -> không còn lỗi "invalid command name".
"""
import logging
import math
import threading
import time
from tkinter import TclError
from typing import Callable, Dict, List, Optional, Tuple

import customtkinter
from PIL import Image

from core.ui_dispatcher import get_dispatcher

# Ghi lại nhật ký hoạt động
logger = logging.getLogger(__name__)

# Kích thước mặc định khi không truyền `resize`
DEFAULT_GIF_SIZE = (30, 30)
# Số khung hình tối đa giữ trong bộ nhớ; GIF nhiều khung hơn sẽ được lấy cách quãng
MAX_FRAMES = 60
# Khoảng cách tối thiểu giữa hai khung hình (mili giây) ~ tối đa 20 khung/giây
MIN_FRAME_DELAY_MS = 50
# Giữ khung hình gốc lớn hơn kích thước hiển thị tối đa bấy nhiêu lần để nét trên màn hình DPI cao
MAX_SOURCE_SCALE = 1.5
# Sau bấy nhiêu giây không còn label nào dùng thì giải phóng khung hình khỏi bộ nhớ
IDLE_EVICT_SECONDS = 120.0

FrameKey = Tuple[str, int, int]
FrameSet = Tuple[List[Image.Image], int]   # (danh sách khung hình PIL, độ trễ giữa hai khung - ms)


def decode_gif_frames(source, pixel_size: Tuple[int, int]) -> FrameSet:
    """
    Giải mã GIF thành danh sách khung hình PIL đã thu nhỏ về `pixel_size`.
    Hàm thuần PIL nên chạy được trong luồng nền.
    """
    should_close = isinstance(source, str)
    image = Image.open(source) if should_close else source
    try:
        total = max(1, int(getattr(image, "n_frames", 1)))
        base_delay = image.info.get("duration") or 100
        try:
            base_delay = max(10, int(base_delay))
        except (TypeError, ValueError):
            base_delay = 100

        # Lấy cách quãng để vừa không vượt MAX_FRAMES vừa không nhanh hơn MIN_FRAME_DELAY_MS
        step = max(1, math.ceil(total / MAX_FRAMES), math.ceil(MIN_FRAME_DELAY_MS / base_delay))
        width, height = max(1, int(pixel_size[0])), max(1, int(pixel_size[1]))

        frames: List[Image.Image] = []
        for index in range(0, total, step):
            image.seek(index)
            frame = image.convert("RGBA")
            if frame.width > width or frame.height > height:
                frame = frame.resize((width, height), Image.Resampling.LANCZOS)
            frames.append(frame)
        return frames, base_delay * step
    finally:
        if should_close:
            image.close()


class _GifFrameCache:
    """Bộ nhớ đệm khung hình GIF dùng chung cho mọi LoadingGifLabel (an toàn đa luồng)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._frames: Dict[FrameKey, FrameSet] = {}
        self._waiters: Dict[FrameKey, List[Callable[[Optional[FrameSet]], None]]] = {}
        self._users: Dict[FrameKey, int] = {}
        self._idle_since: Dict[FrameKey, float] = {}
        self._evict_timer: Optional[threading.Timer] = None

    def request(self, key: FrameKey, callback: Callable[[Optional[FrameSet]], None]) -> None:
        """
        Lấy khung hình cho `key`. `callback(frame_set)` được gọi NGAY nếu đã có trong bộ nhớ đệm,
        ngược lại được gọi từ luồng nền sau khi giải mã xong (frame_set=None nếu lỗi).
        Mỗi lần request thành công phải đi kèm một lần release().
        """
        with self._lock:
            self._users[key] = self._users.get(key, 0) + 1
            self._idle_since.pop(key, None)
            cached = self._frames.get(key)
            if cached is None:
                waiters = self._waiters.get(key)
                if waiters is not None:
                    waiters.append(callback)   # Đang có luồng giải mã -> chờ chung
                    return
                self._waiters[key] = [callback]
        if cached is not None:
            callback(cached)
            return
        # Nạp sẵn các bộ đọc định dạng ảnh của PIL ngay trên luồng đang gọi (chỉ tốn ở lần đầu):
        # nếu để luồng giải mã nạp, luồng giao diện mở ảnh cùng lúc sẽ phải chờ khóa import của nó.
        Image.preinit()
        threading.Thread(target=self._decode, args=(key,), name="GifDecode", daemon=True).start()

    def _decode(self, key: FrameKey) -> None:
        frame_set: Optional[FrameSet] = None
        try:
            frame_set = decode_gif_frames(key[0], (key[1], key[2]))
        except Exception as exc:  # pylint: disable=broad-except
            logger.error("Không thể giải mã GIF '%s': %s", key[0], exc)
        with self._lock:
            if frame_set is not None:
                self._frames[key] = frame_set
            waiters = self._waiters.pop(key, [])
        for callback in waiters:
            try:
                callback(frame_set)
            except Exception:  # pylint: disable=broad-except
                logger.exception("Lỗi khi trả khung hình GIF")

    def release(self, key: FrameKey) -> None:
        """Báo một label không còn dùng `key`. Hết người dùng thì hẹn giờ giải phóng bộ nhớ."""
        with self._lock:
            remaining = self._users.get(key, 0) - 1
            if remaining > 0:
                self._users[key] = remaining
                return
            self._users.pop(key, None)
            self._idle_since[key] = time.monotonic()
            if self._evict_timer is None:
                self._evict_timer = threading.Timer(IDLE_EVICT_SECONDS + 1.0, self._evict_idle)
                self._evict_timer.daemon = True
                self._evict_timer.start()

    def _evict_idle(self) -> None:
        with self._lock:
            self._evict_timer = None
            now = time.monotonic()
            for key, since in list(self._idle_since.items()):
                if now - since >= IDLE_EVICT_SECONDS:
                    self._idle_since.pop(key, None)
                    self._frames.pop(key, None)
            if self._idle_since:
                # Vẫn còn mục chưa đủ thời gian rảnh -> kiểm tra lại sau
                self._evict_timer = threading.Timer(IDLE_EVICT_SECONDS / 2, self._evict_idle)
                self._evict_timer.daemon = True
                self._evict_timer.start()

    def preload(self, path: Optional[str], pixel_size: Tuple[int, int]) -> None:
        """Giải mã trước trong luồng nền để lần hiển thị đầu tiên không phải chờ."""
        if not path:
            return
        key = (path, int(pixel_size[0]), int(pixel_size[1]))
        self.request(key, lambda _frames, _key=key: self.release(_key))


_FRAME_CACHE = _GifFrameCache()


def _source_pixel_size(widget, size: Tuple[int, int]) -> Tuple[int, int]:
    """Kích thước điểm ảnh cần giữ cho khung hình gốc, theo tỉ lệ co giãn (DPI) của cửa sổ."""
    try:
        scaling = float(customtkinter.ScalingTracker.get_widget_scaling(widget))
    except Exception:  # pylint: disable=broad-except
        scaling = 1.0
    scaling = min(max(scaling, 1.0), MAX_SOURCE_SCALE)
    return max(1, round(size[0] * scaling)), max(1, round(size[1] * scaling))


def preload_gif(widget, path: Optional[str], size: Tuple[int, int]) -> None:
    """Giải mã trước GIF `path` (hiển thị ở kích thước `size`) trong luồng nền."""
    _FRAME_CACHE.preload(path, _source_pixel_size(widget, size))


class LoadingGifLabel(customtkinter.CTkLabel):
    """
    Label hiển thị ảnh gif với customtkinter
    """
    def __init__(self, master=None, background_color="#3cb371", resize=None, text='', **kwargs):
        super().__init__(master, **kwargs)
        self.configure(text=text, fg_color=background_color)
        self.resize = resize or DEFAULT_GIF_SIZE
        self.frames: List[customtkinter.CTkImage] = []
        self.loc = 0
        self.delay = 100
        self._after_id: Optional[str] = None
        self._cache_key: Optional[FrameKey] = None
        self._load_token = 0      # Tăng mỗi lần load/unload để bỏ qua kết quả giải mã cũ
        self._destroyed = False
        try:
            self._dispatcher = get_dispatcher(self)
        except (TclError, AttributeError):
            self._dispatcher = None

    def load(self, im):
        """
        Tải ảnh gif và hiển thị lên label theo vòng lặp.
        `im` là đường dẫn tệp GIF (khuyên dùng, có bộ nhớ đệm) hoặc đối tượng PIL.Image.
        Không chặn giao diện: nếu khung hình chưa sẵn sàng thì GIF tự chạy khi giải mã xong.
        """
        self.unload()
        size = self.resize or DEFAULT_GIF_SIZE
        self.resize = size
        token = self._load_token

        if not isinstance(im, str):
            # Đối tượng ảnh do nơi gọi tự mở: giải mã trực tiếp, không dùng bộ nhớ đệm
            frames, delay = decode_gif_frames(im, _source_pixel_size(self, size))
            self._start(frames, delay)
            return

        key = (im, *_source_pixel_size(self, size))
        self._cache_key = key

        def on_frames(frame_set: Optional[FrameSet]) -> None:
            # Có thể được gọi từ luồng nền -> chuyển về luồng giao diện
            if self._dispatcher is not None:
                self._dispatcher.run(self._on_frames_ready, token, frame_set)
            else:
                self._on_frames_ready(token, frame_set)

        _FRAME_CACHE.request(key, on_frames)

    def _on_frames_ready(self, token: int, frame_set: Optional[FrameSet]) -> None:
        if self._destroyed or token != self._load_token:
            return
        if not frame_set or not frame_set[0]:
            try:
                if not self.cget("text"):
                    self.configure(text="Đang xử lý...")
            except TclError:
                pass
            return
        self._start(frame_set[0], frame_set[1])

    def _start(self, pil_frames: List[Image.Image], delay: int) -> None:
        size = self.resize or DEFAULT_GIF_SIZE
        self.frames = [customtkinter.CTkImage(frame, size=size) for frame in pil_frames]
        self.delay = max(MIN_FRAME_DELAY_MS, int(delay))
        self.loc = 0
        if not self.frames:
            return
        try:
            self.configure(image=self.frames[0])
        except TclError:
            return
        if len(self.frames) > 1:
            self._after_id = self.after(self.delay, self.next_frame)

    def unload(self):
        """
        Dừng hoạt ảnh và giải phóng khung hình của label này.
        Nên gọi trước khi hủy label (destroy() cũng tự gọi).
        """
        self._load_token += 1
        after_id, self._after_id = self._after_id, None
        if after_id is not None:
            try:
                self.after_cancel(after_id)
            except (TclError, ValueError):
                pass
        self.frames = []
        self.loc = 0
        key, self._cache_key = self._cache_key, None
        if key is not None:
            _FRAME_CACHE.release(key)

    def next_frame(self):
        """
        Hiển thị khung hình tiếp theo trong ảnh GIF
        """
        self._after_id = None
        if self._destroyed or not self.frames:
            return
        self.loc = (self.loc + 1) % len(self.frames)
        try:
            self.configure(image=self.frames[self.loc])
            self._after_id = self.after(self.delay, self.next_frame)
        except TclError:
            # Label đã bị hủy giữa chừng
            self.frames = []

    def destroy(self):
        """Hủy label: dừng hoạt ảnh trước để không còn lời gọi `after` treo."""
        if not self._destroyed:
            self._destroyed = True
            self.unload()
        super().destroy()


if __name__ == "__main__":
    # Chạy thử trực tiếp tệp này: python src/utils/loading_gif.py
    from utils.resource import resource_path

    root = customtkinter.CTk()
    lbl = LoadingGifLabel(root, resize=(200, 200))
    lbl.pack(fill='both', expand=True)
    lbl.load(resource_path("assets\\images\\loading\\loading_gif.gif"))
    root.mainloop()
